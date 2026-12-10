"""WPG PMS（工时日报）登录脚本：用 OA 账号登录，经单点切换拿到 PMS 会话。"""
import argparse
import base64
import html
import http.cookiejar
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

OA = 'https://oa.v3.shwpg.com'
PMS = 'https://pms.shwpg.com'
# 放在用户 .cache 目录：该路径在命令沙箱的可写范围内，登录不需要额外审批
CONFIG_PATH = os.path.join(os.path.expanduser('~'), '.cache', 'wpg-pms.json')
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
      'Chrome/130.0 Safari/537.36')
REDIRECT_CODES = (301, 302, 303, 307, 308)
# 工时日报表单：模板选项来自表单布局，工时类型来自数据源，均可能被后台调整
FORM_ID = '1138700082132402179'
TEMPLATE_FIELD_ID = '1183245696194617344'
WORKTYPE_DS_ID = '1138702066264686600'


class AuthError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """不自动跟随跳转，由 sso 逐跳跟踪。"""

    def redirect_request(self, *args, **kwargs):
        return None


def load_file_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding='utf-8') as f:
            return json.load(f)
    return {}


def save_config(user, passwd):
    cfg = {'user': user, 'pass': passwd}
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    return cfg


# 纯 Python AES-128-CBC，避免依赖第三方 cryptography，同事解压即可运行
def _aes_sbox():
    sbox = [0] * 256
    p = q = 1
    while True:
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = (q ^ ((q << 1) | (q >> 7)) ^ ((q << 2) | (q >> 6))
             ^ ((q << 3) | (q >> 5)) ^ ((q << 4) | (q >> 4))) & 0xFF
        sbox[p] = x ^ 0x63
        if p == 1:
            break
    sbox[0] = 0x63
    return sbox


_SBOX = _aes_sbox()


def _xtime(a):
    return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else (a << 1)


def _gmul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r


def _expand_key(key):
    w = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    rcon = 1
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = [_SBOX[b] for b in t[1:] + t[:1]]
            t[0] ^= rcon
            rcon = _xtime(rcon)
        w.append([w[i - 4][j] ^ t[j] for j in range(4)])
    return [sum(w[r * 4:r * 4 + 4], []) for r in range(11)]


def _encrypt_block(block, rk):
    s = [b ^ k for b, k in zip(block, rk[0])]
    for rnd in range(1, 11):
        s = [_SBOX[b] for b in s]
        t = [0] * 16
        for c in range(4):
            for r in range(4):
                t[c * 4 + r] = s[((c + r) % 4) * 4 + r]
        if rnd != 10:
            for c in range(4):
                a0, a1, a2, a3 = t[c * 4:c * 4 + 4]
                t[c * 4] = _gmul(a0, 2) ^ _gmul(a1, 3) ^ a2 ^ a3
                t[c * 4 + 1] = a0 ^ _gmul(a1, 2) ^ _gmul(a2, 3) ^ a3
                t[c * 4 + 2] = a0 ^ a1 ^ _gmul(a2, 2) ^ _gmul(a3, 3)
                t[c * 4 + 3] = _gmul(a0, 3) ^ a1 ^ a2 ^ _gmul(a3, 2)
        s = [b ^ k for b, k in zip(t, rk[rnd])]
    return bytes(s)


def _aes_cbc_encrypt(key, iv, data):
    assert len(data) % 16 == 0, 'data 需按 16 字节对齐'
    rk = _expand_key(key)
    out, prev = b'', iv
    for i in range(0, len(data), 16):
        prev = _encrypt_block([x ^ y for x, y in zip(data[i:i + 16], prev)], rk)
        out += prev
    return out


def encrypt_password(passwd, session_id):
    # 与 OA 登录页 security.js 一致：AES-128-CBC + PKCS7，key/iv 取 sessionId（大写、不足 32 位补齐）的前后 16 位
    key = (session_id.upper() + 'abcdefghijklmnopqrstuvwxyz1234567890')[:32].encode()
    raw = passwd.encode('utf-8')
    pad = 16 - len(raw) % 16
    encrypted = _aes_cbc_encrypt(key[:16], key[16:], raw + bytes([pad]) * pad)
    return '\u4435\u5320\u4d35' + base64.b64encode(encrypted).decode()


def sso(user, passwd):
    """走 OA 登录 -> PMS 单点切换链路，返回带 ETEAMSID 的 opener。"""
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()), NoRedirect())

    def get(url, data=None):
        req = urllib.request.Request(url, data=data, headers={'User-Agent': UA})
        try:
            resp = opener.open(req, timeout=30)
            return resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as e:
            if e.code in REDIRECT_CODES:
                return e.code, e.headers, b''
            raise

    # OA 登录
    get(OA + '/login.jsp')
    session_js = get(OA + '/resource/js/session.jsp')[2].decode('utf-8')
    session_id = re.search(r'return\s+"([^"]+)"', session_js).group(1)
    form = urllib.parse.urlencode({
        'j_username': user,
        'j_password': encrypt_password(passwd, session_id),
        'j_redirectto': '',
    }).encode()
    status, headers, _ = get(OA + '/j_acegi_security_check', form)
    location = headers.get('Location') or ''
    if status != 302 or 'login' in location:
        raise AuthError('OA 账号或密码错误')

    # OA -> PMS 单点切换：三跳 302，最后一跳下发 ETEAMSID
    url = OA + '/wpg/portal/transform_pmspportal.jsp'
    for _ in range(3):
        status, headers, _ = get(url)
        url = headers.get('Location')
        if status != 302 or not url:
            raise AuthError(f'单点切换失败 HTTP {status}')
    return opener


def api(opener, method, path, payload=None):
    """调用 PMS 接口（path 以 /api 或 /papi 开头），返回 JSON。"""
    req = urllib.request.Request(PMS + path, data=payload, method=method,
                                 headers={'User-Agent': UA, 'Content-Type': 'application/json'})
    try:
        with opener.open(req, timeout=30) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        raise AuthError(f'PMS 接口失败 HTTP {e.code} {path}') from None


def session():
    """读取已保存凭据并完成登录，返回 (账号, opener)。"""
    cfg = load_file_config()
    if not (cfg.get('user') and cfg.get('pass')):
        raise AuthError('未配置凭据，请先执行 login')
    opener = sso(cfg['user'], cfg['pass'])
    info = api(opener, 'POST', '/papi/app/baseserver/info/getInfo', b'{}').get('data') or {}
    if info.get('isInvalidEteamsid') is not False:
        raise AuthError('PMS 会话无效')
    return cfg['user'], opener


def cmd_status(_args):
    try:
        print('LOGGED_IN ' + session()[0])
    except AuthError as e:
        print(f'NOT_LOGGED_IN {e}')


def cmd_login(_args):
    return web_login()


def find_options(node, field_id):
    """在表单布局 JSON 中定位指定字段的 options[].name。"""
    if isinstance(node, dict):
        if field_id in (node.get('fieldId'), node.get('id')) and node.get('options'):
            return [o.get('name') for o in node['options'] if o.get('name')]
        for v in node.values():
            hit = find_options(v, field_id)
            if hit:
                return hit
    elif isinstance(node, list):
        for v in node:
            hit = find_options(v, field_id)
            if hit:
                return hit
    return None


def cmd_templates(_args):
    """动态拉取日报模板与工时类型，避免写死（后台可能调整）。"""
    _, opener = session()
    layout = api(opener, 'POST',
                 f'/api/workflow/core/form/core/getFormLayout?formId={FORM_ID}',
                 json.dumps({'formId': FORM_ID, 'module': 'workflow',
                             'terminalType': 'PC'}).encode())
    tpl = find_options(layout, TEMPLATE_FIELD_ID) or []
    ds = api(opener, 'POST',
             f'/api/form/datasources/queryDataDetailsByDetails/{WORKTYPE_DS_ID}',
             json.dumps({'detailsLevel': '1', 'templateId': WORKTYPE_DS_ID}).encode())
    work = [x.get('name') for x in (ds.get('templateDetailsList') or []) if x.get('name')]
    print('日报模板: ' + ' | '.join(tpl))
    print('工时类型: ' + ' | '.join(work))


LOGIN_PAGE = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light">
<title>WPG · PMS 工时</title><style>
:root{{--bg:#f2f4f6;--card:#fff;--ink:#111827;--sub:#4b5565;--muted:#6b7487;
--line:rgba(17,24,39,.08);--accent:#0f766e;--accent-hover:#0d655e;--accent-soft:rgba(15,118,110,.12);
--error:#b91c1c}}
*{{box-sizing:border-box}}
html,body{{height:100%}}
body{{margin:0;display:grid;place-items:center;padding:24px;background:var(--bg);color:var(--ink);
font-family:"Microsoft YaHei UI","Microsoft YaHei","PingFang SC","Hiragino Sans GB",system-ui,sans-serif;
-webkit-font-smoothing:antialiased}}
.card{{width:min(380px,100%);padding:28px 28px 24px;border-radius:16px;background:var(--card);
border:1px solid var(--line);box-shadow:0 8px 24px rgba(0,0,0,.06);
animation:rise .38s cubic-bezier(.22,1,.36,1) both}}
@keyframes rise{{from{{opacity:0;transform:translateY(8px)}}to{{opacity:1;transform:none}}}}
@media (prefers-reduced-motion:reduce){{.card{{animation:none}}}}
.brand{{display:flex;align-items:center;justify-content:space-between;margin:0 0 24px}}
.wordmark{{font-size:15px;font-weight:600}}
.tag{{display:inline-flex;align-items:center;gap:6px;height:22px;padding:0 8px;border-radius:6px;
background:#f4f4f5;color:var(--muted);font-size:11px;
font-family:ui-monospace,"Cascadia Mono",Consolas,monospace}}
.tag::before{{content:"";width:5px;height:5px;border-radius:50%;background:var(--accent)}}
.route{{display:flex;align-items:center;margin:0 0 20px}}
.route .node{{font-size:11px;color:var(--muted);font-family:ui-monospace,"Cascadia Mono",Consolas,monospace}}
.route .link{{flex:1;height:1px;margin:0 8px;border-top:1px dashed rgba(17,24,39,.16)}}
h1{{margin:0 0 6px;font-size:22px;font-weight:500;line-height:1.3}}
.sub{{margin:0 0 24px;font-size:13px;line-height:1.5;color:var(--sub)}}
.field{{margin-bottom:16px}}
label{{display:block;margin:0 0 6px;font-size:13px;font-weight:500}}
input{{width:100%;height:40px;padding:0 12px;border-radius:10px;border:1px solid var(--line);
background:#fff;font-family:inherit;font-size:15px;color:var(--ink);outline:none;
transition:border-color .16s ease,box-shadow .16s ease}}
input:focus{{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}}
button{{width:100%;height:42px;margin-top:8px;border:0;border-radius:10px;cursor:pointer;
background:var(--accent);color:#fff;font-family:inherit;font-size:15px;
transition:background-color .16s ease,transform .12s ease}}
button:hover{{background:var(--accent-hover)}}
button:active{{transform:scale(.98)}}
button:focus-visible{{outline:2px solid var(--accent);outline-offset:2px}}
.err{{margin:0 0 16px;padding:10px 12px;border-radius:8px;background:#fef2f2;
border:1px solid rgba(220,38,38,.25);color:var(--error);font-size:13px;line-height:1.45}}
.foot{{margin:20px 0 0;padding-top:16px;border-top:1px solid var(--line);text-align:center;
font-size:12px;line-height:1.5;color:var(--muted)}}
</style></head><body>
<main class="card">
<div class="brand"><span class="wordmark">WPG PMS</span><span class="tag">本机</span></div>
<div class="route" aria-label="登录路径：本机、OA、PMS"><span class="node">本机</span><span class="link"></span><span class="node">OA</span><span class="link"></span><span class="node">PMS</span></div>
<h1>登录 PMS 工时</h1>
<p class="sub">用 OA 工号登录，凭据只保存在本机</p>
{err}
<form method="post">
<div class="field"><label for="u">工号</label>
<input id="u" name="user" autocomplete="username" autofocus></div>
<div class="field"><label for="p">密码</label>
<input id="p" name="pass" type="password" autocomplete="current-password"></div>
<button type="submit">登录</button>
</form>
<p class="foot">凭据仅保存在本机缓存</p>
</main></body></html>'''

SUCCESS_PAGE = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="color-scheme" content="light">
<title>已登录</title><style>
body{{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:#f2f4f6;color:#111827;
font-family:"Microsoft YaHei UI","Microsoft YaHei","PingFang SC","Hiragino Sans GB",system-ui,sans-serif;
-webkit-font-smoothing:antialiased}}
.card{{width:min(380px,100%);padding:32px 28px;border-radius:16px;text-align:center;background:#fff;
border:1px solid rgba(17,24,39,.08);box-shadow:0 8px 24px rgba(0,0,0,.06);
animation:rise .38s cubic-bezier(.22,1,.36,1) both}}
@keyframes rise{{from{{opacity:0;transform:translateY(8px)}}to{{opacity:1;transform:none}}}}
@media (prefers-reduced-motion:reduce){{.card{{animation:none}}}}
.mark{{width:44px;height:44px;margin:0 auto 20px;border-radius:50%;background:rgba(15,118,110,.1);
display:flex;align-items:center;justify-content:center}}
.mark svg{{width:22px;height:22px;stroke:#0f766e;fill:none;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}}
h1{{margin:0 0 6px;font-size:20px;font-weight:500;line-height:1.3}}
.name{{margin:0 0 4px;font-size:14px;color:#111827}}
.cd{{margin:0;font-size:13px;line-height:1.5;color:#6b7487}}
</style></head><body><main class="card">
<div class="mark"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12.5 9.5 18 20 7"/></svg></div>
<h1>已登录</h1>
<p class="name">{name}</p>
<p class="cd"><span id="cd">3</span> 秒后自动关闭 · 可回到 Trae 继续</p>
</main>
<script>
var n = 3, el = document.getElementById('cd');
var t = setInterval(function () {{
  n--; el.textContent = n;
  if (n <= 0) {{
    clearInterval(t); window.close();
    document.querySelector('.cd').textContent = '已登录，可手动关闭此页面并回到 Trae';
  }}
}}, 1000);
</script></body></html>'''


def open_login_window(url):
    """用 Chromium 的 --app + 独立用户目录打开登录页，登录成功后由本进程直接关掉这个窗口。"""
    import shutil
    import subprocess
    import webbrowser
    profile = os.path.join(os.path.expanduser('~'), '.cache', 'wpg-pms-browser')
    os.makedirs(profile, exist_ok=True)
    candidates = [
        shutil.which('msedge'),
        r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
        r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
        shutil.which('chrome'),
        r'C:\Program Files\Google\Chrome\Application\chrome.exe',
        os.path.expandvars(r'%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe'),
    ]
    for exe in candidates:
        if exe and os.path.exists(exe):
            try:
                return subprocess.Popen([exe, f'--app={url}', '--window-size=480,760',
                                         f'--user-data-dir={profile}'])
            except OSError:
                continue
    webbrowser.open(url)
    return None


def close_login_window(proc):
    # 浏览器会拦截网页里的 window.close()，所以成功后直接结束我们启动的这个浏览器进程
    if proc is not None and proc.poll() is None:
        proc.kill()


def web_login():
    """弹出本地登录页，用户填写 OA 账号密码，验证通过后保存凭据。"""
    import http.server
    import secrets
    import time

    nonce = secrets.token_urlsafe(12)
    state = {'ok': False}

    class Handler(http.server.BaseHTTPRequestHandler):
        def _send(self, page):
            body = page.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except ConnectionError:
                pass  # 浏览器提前关页，忽略即可

        def do_GET(self):
            if self.path.rstrip('/') == '/' + nonce:
                self._send(LOGIN_PAGE.format(err=''))
            else:
                self._send('<h1>404</h1>')

        def do_POST(self):
            if self.path.rstrip('/') != '/' + nonce:
                self._send('<h1>404</h1>')
                return
            size = int(self.headers.get('Content-Length') or 0)
            form = urllib.parse.parse_qs(self.rfile.read(size).decode('utf-8', 'replace'))
            user = form.get('user', [''])[0].strip()
            passwd = form.get('pass', [''])[0]
            error = None
            if not (user and passwd):
                error = '请输入账号和密码'
            else:
                try:
                    sso(user, passwd)
                except AuthError as e:
                    error = str(e)
                except Exception as e:
                    error = f'连接失败：{e}'
            if error:
                self._send(LOGIN_PAGE.format(err=f'<p class="err">{html.escape(error)}</p>'))
                return
            try:
                save_config(user, passwd)
            except OSError as e:
                self._send(LOGIN_PAGE.format(
                    err=f'<p class="err">账号密码正确，但凭据写入失败：{html.escape(str(e))}。'
                        f'请以非沙箱模式重新执行 login。</p>'))
                return
            state['ok'] = True
            self._send(SUCCESS_PAGE.format(name=html.escape(user)))

        def log_message(self, *_args):
            pass

    server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
    server.timeout = 30
    url = f'http://127.0.0.1:{server.server_port}/{nonce}'
    print(f'请在浏览器完成登录：{url}', flush=True)
    proc = open_login_window(url)
    if proc is None:
        print('未能自动打开浏览器，请手动访问上面的地址')
    deadline = time.time() + 300
    while not state['ok'] and time.time() < deadline:
        server.handle_request()
    server.server_close()
    close_login_window(proc)
    if not state['ok']:
        sys.exit('登录超时或已取消')
    print('LOGGED_IN ' + session()[0])
    print(f'凭据已保存到 {CONFIG_PATH}（仅本机）')


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description='WPG PMS 工时登录')
    ap.add_argument('command', choices=['login', 'status', 'templates'], nargs='?',
                    default='status')
    args = ap.parse_args()
    {'login': cmd_login, 'status': cmd_status, 'templates': cmd_templates}[args.command](args)


if __name__ == '__main__':
    main()
