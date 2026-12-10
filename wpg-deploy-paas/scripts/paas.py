#!/usr/bin/env python3
"""WPG PaaS 一句话发版：查流水线 → 打包镜像 → 等待 → 部署 → 校验。

用法：python paas.py {status|login|plans|pipelines|build|build-status|images|deploy|deploy-status|release} ...
"""

import argparse
import base64
import html
import json
import os
import sys
import time
import urllib.error
import urllib.request

DEFAULT_BASE = 'http://10.10.102.68:8877'
CONFIG_PATH = os.path.join(os.path.expanduser('~'), '.wpg-paas.json')
API = '/main/devops-center-api'


# ---------- 配置与请求 ----------

def load_cfg():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding='utf-8') as f:
            return json.load(f)
    return {}


def save_cfg(**kw):
    cfg = load_cfg()
    cfg.update(kw)
    with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    return cfg


def base_url():
    return (
        os.environ.get('WPG_PAAS_BASE')
        or load_cfg().get('base')
        or DEFAULT_BASE
    ).rstrip('/')


def request(method, path, payload=None, token=None, prefix=API, timeout=60):
    data = json.dumps(payload).encode('utf-8') if payload is not None else None
    headers = {'Accept': 'application/json', 'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = urllib.request.Request(base_url() + prefix + path, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode('utf-8')
    return json.loads(body) if body else {}


def api(method, path, payload=None):
    token = os.environ.get('WPG_PAAS_TOKEN') or load_cfg().get('token')
    if not token:
        token = login()
    for attempt in range(3):
        try:
            return request(method, path, payload, token)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                token = login()
                continue
            sys.exit(f'HTTP {e.code}: {e.read().decode("utf-8", "replace")}')
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            if attempt == 2:
                print(f'NETWORK_ERROR {method} {path} {e}', flush=True)
                sys.exit(1)
            time.sleep(2)


def as_rows(resp):
    data = resp.get('resultData') if isinstance(resp, dict) else resp
    if data is None:
        return []
    if isinstance(data, list):
        return data
    for key in ('list', 'records', 'rows'):
        if isinstance(data.get(key), list):
            return data[key]
    return []


# ---------- 登录 ----------

def _der_read(data, pos):
    """读取一个 DER TLV，返回 (tag, value, 下一位置)。"""
    tag = data[pos]
    n = data[pos + 1]
    pos += 2
    if n & 0x80:
        cnt = n & 0x7F
        n = int.from_bytes(data[pos:pos + cnt], 'big')
        pos += cnt
    return tag, data[pos:pos + n], pos + n


def _rsa_public_key(der):
    """从 SubjectPublicKeyInfo DER 中取出 (n, e)。"""
    _, spki, _ = _der_read(der, 0)
    _, _, pos = _der_read(spki, 0)          # AlgorithmIdentifier
    _, bits, _ = _der_read(spki, pos)       # BIT STRING
    _, rsa, _ = _der_read(bits[1:], 0)      # 跳过 unused bits 标志
    _, n_bytes, pos = _der_read(rsa, 0)
    _, e_bytes, _ = _der_read(rsa, pos)
    return int.from_bytes(n_bytes, 'big'), int.from_bytes(e_bytes, 'big')


def rsa_encrypt(text, der_b64):
    """PKCS#1 v1.5 加密，纯标准库实现，不依赖第三方包。"""
    n, e = _rsa_public_key(base64.b64decode(der_b64))
    k = (n.bit_length() + 7) // 8
    msg = text.encode('utf-8')
    if len(msg) > k - 11:
        sys.exit('RSA 加密失败：明文过长')
    ps = bytearray()
    while len(ps) < k - 3 - len(msg):
        ps += bytes(b for b in os.urandom(16) if b)  # 填充字节不能为 0
    em = b'\x00\x02' + bytes(ps[:k - 3 - len(msg)]) + b'\x00' + msg
    return base64.b64encode(pow(int.from_bytes(em, 'big'), e, n).to_bytes(k, 'big')).decode()


def do_login(user, passwd):
    pub = request('POST', '/ldap/publicKey', {})['resultData']
    body = {'username': rsa_encrypt(user, pub), 'password': rsa_encrypt(passwd, pub)}
    resp = request('POST', '/ldap/login', body)
    token = resp.get('resultData')
    if not token:
        raise RuntimeError(resp.get('resultMsg') or '登录失败，请检查账号密码')
    save_cfg(token=token, user=user)
    return token


LOGIN_PAGE = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>WPG · PaaS</title><style>
body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#f5f5f7;color:#1d1d1f;
font-family:system-ui,"Microsoft YaHei",sans-serif}}
.card{{width:min(400px,92vw);padding:44px 40px;border-radius:18px;background:#fff;border:1px solid #e0e0e0}}
h1{{margin:0 0 8px;font-size:30px}}p.sub{{margin:0 0 28px;color:#7a7a7a;font-size:14px}}
label{{display:block;margin:0 0 8px;font-size:14px;font-weight:600}}
.field{{margin-bottom:18px}}input{{width:100%;box-sizing:border-box;height:44px;padding:0 16px;
border-radius:11px;border:1px solid #e0e0e0;font-size:16px;outline:none}}
input:focus{{border-color:#0066cc;outline:2px solid #0066cc}}button{{width:100%;height:46px;border:0;
border-radius:999px;background:#0066cc;color:#fff;font-size:16px;cursor:pointer}}
button:hover{{background:#0071e3}}.err{{margin:0 0 18px;padding:12px 14px;border-radius:11px;
background:#fff5f5;border:1px solid #f5c2c2;color:#d70015;font-size:14px}}
.foot{{margin:22px 0 0;text-align:center;font-size:12px;color:#7a7a7a}}
</style></head><body><main class="card"><h1>登录 PaaS</h1>
<p class="sub">{base} · 凭据仅保存在本机</p>{err}
<form method="post"><div class="field"><label for="u">账号</label>
<input id="u" name="user" autocomplete="username" placeholder="请输入账号" autofocus></div>
<div class="field"><label for="p">密码</label>
<input id="p" name="pass" type="password" autocomplete="current-password" placeholder="请输入密码"></div>
<button type="submit">登录</button></form>
<p class="foot">wpg-deploy-paas · 本地回环</p></main></body></html>'''

SUCCESS_PAGE = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>已登录</title><style>body{{margin:0;min-height:100vh;display:grid;place-items:center;
background:#f5f5f7;font-family:system-ui,"Microsoft YaHei",sans-serif;text-align:center}}
.card{{padding:44px 40px;border-radius:18px;background:#fff;border:1px solid #e0e0e0}}
h1{{margin:0 0 10px;font-size:28px}}p{{margin:0;color:#7a7a7a}}</style></head><body>
<main class="card"><h1>登录成功</h1><p>可以关闭这个窗口，回到 Trae 继续发版。</p></main>
<script>setTimeout(function(){{window.close()}},1500)</script></body></html>'''


def open_login_window(url):
    import shutil
    import subprocess
    import webbrowser
    candidates = [
        shutil.which('msedge'),
        r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
        r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
        shutil.which('chrome'),
        r'C:\Program Files\Google\Chrome\Application\chrome.exe',
        r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
        os.path.expandvars(r'%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe'),
    ]
    for exe in candidates:
        if exe and os.path.exists(exe):
            try:
                subprocess.Popen([exe, f'--app={url}', '--window-size=480,760'])
                return True
            except OSError:
                continue
    return webbrowser.open(url)


def login():
    """本地网页登录：浏览器里填账号密码，成功后 token 存 ~/.wpg-paas.json。"""
    import http.server
    import secrets
    import urllib.parse

    base = base_url()
    nonce = secrets.token_urlsafe(16)
    state = {'token': None}

    class Handler(http.server.BaseHTTPRequestHandler):
        def _send(self, code, text):
            body = text.encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path != '/' + nonce:
                self._send(404, 'not found')
                return
            self._send(200, LOGIN_PAGE.format(base=html.escape(base), err=''))

        def do_POST(self):
            if self.path != '/' + nonce:
                self._send(404, 'not found')
                return
            length = int(self.headers.get('Content-Length') or 0)
            form = urllib.parse.parse_qs(self.rfile.read(length).decode('utf-8'))
            user = (form.get('user') or [''])[0].strip()
            passwd = (form.get('pass') or [''])[0]
            if not (user and passwd):
                self._send(200, LOGIN_PAGE.format(base=html.escape(base), err='<p class="err">请输入账号和密码</p>'))
                return
            try:
                state['token'] = do_login(user, passwd)
            except Exception as e:  # 登录失败把原因显示在页面上
                self._send(200, LOGIN_PAGE.format(
                    base=html.escape(base),
                    err=f'<p class="err">{html.escape(str(e)[:200])}</p>',
                ))
                return
            self._send(200, SUCCESS_PAGE)
            print(f'登录成功：{user}', flush=True)

        def log_message(self, *_args):
            pass

    server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
    server.timeout = 30
    url = f'http://127.0.0.1:{server.server_port}/{nonce}'
    print(f'请在浏览器完成登录：{url}', flush=True)
    if not open_login_window(url):
        print('未能自动打开浏览器，请手动访问上面的地址')
    deadline = time.time() + 300
    while not state['token'] and time.time() < deadline:
        server.handle_request()
    server.server_close()
    if not state['token']:
        sys.exit('登录超时或已取消')
    print(f'token 已保存到 {CONFIG_PATH}（仅本机）')
    return state['token']


# ---------- 解析：环境 / 流水线 / 应用 ----------

def all_plans():
    resp = api('POST', '/Plan/list', {'currentPage': 1, 'pageSize': 1000, 'planName': ''})
    return as_rows(resp)


def all_pipelines():
    resp = api('POST', '/Pipeline/list', {
        'pipelineName': '', 'pipelineType': 'CI', 'currentPage': 1, 'pageSize': 500, 'total': 0,
    })
    return as_rows(resp)


def search_pipelines(name):
    """服务端按流水线名和应用名（gitName）各搜一次并合并：全量列表有分页上限（500），
    只拉全量或只按名称搜，都会漏掉“名称不含项目名”的流水线。"""
    base = {'pipelineType': 'CI', 'currentPage': 1, 'pageSize': 200, 'total': 0}
    rows = as_rows(api('POST', '/Pipeline/list', {**base, 'pipelineName': name}))
    rows += as_rows(api('POST', '/Pipeline/list', {**base, 'gitName': name}))
    seen = set()
    return [p for p in rows if not (p.get('id') in seen or seen.add(p.get('id')))]


def env_keyword(env):
    return {'test': '测试环境', 'dev': '开发环境'}.get(env or '', env or '')


# 流水线命名约定：名称含 test/测试 的是测试环境流水线，含 dev/开发 的是开发环境流水线
PIPELINE_ENV_KEYWORDS = {'test': ('测试', 'test'), 'dev': ('开发', 'dev')}


def find_one(items, keyword, fields, label):
    kw = (keyword or '').strip().lower()
    if not kw:
        sys.exit(f'缺少{label}关键词')
    exact = [x for x in items if any(str(x.get(f) or '').lower() == kw for f in fields)]
    if len(exact) == 1:
        return exact[0]
    hit = [x for x in items if any(kw in str(x.get(f) or '').lower() for f in fields)]
    if len(hit) == 1:
        return hit[0]
    if not hit:
        sys.exit(f'未找到{label}：{keyword}')
    print(f'AMBIGUOUS {label} "{keyword}"，候选：')
    for i, x in enumerate(hit, 1):
        print(f'  {i}. ' + ' | '.join(str(x.get(f) or '') for f in fields) + f' | id={x.get("id")}')
    print('请用 AskUserQuestion 让用户确认是哪一个，再用完整名称/id 重跑。')
    sys.exit(3)


def resolve_plan(keyword):
    return find_one(all_plans(), keyword, ['id', 'name', 'tag'], '环境/项目')


def resolve_pipeline(keyword, env=None):
    pipes = search_pipelines(keyword) or all_pipelines()
    env_keys = PIPELINE_ENV_KEYWORDS.get(env or '')
    if env_keys:
        pipes = [
            p for p in pipes
            if any(k in (p.get('pipelineName') or '').lower() for k in env_keys)
        ] or pipes
    return find_one(pipes, keyword, ['id', 'pipelineName', 'gitName'], '流水线')


def resolve_plan_for_app(git_name, keyword):
    """优先用应用已存在的部署记录反推环境，避免多个同名环境时选错。"""
    resp = api('POST', '/PlanRelateApp/list', {
        'currentPage': 1, 'pageSize': 200, 'gitName': git_name,
    })
    rows = as_rows(resp)
    kw = (keyword or '').lower()
    if kw:
        rows = [r for r in rows if kw in f'{r.get("planName")}{r.get("planId")}'.lower()]
    if len(rows) == 1:
        return resolve_plan(rows[0].get('planId'))
    if len(rows) > 1:
        print(f'AMBIGUOUS 环境（{git_name} 存在于多个环境），候选：')
        for i, r in enumerate(rows, 1):
            print(f'  {i}. {r.get("planName")} | planId={r.get("planId")}')
        print('请用 AskUserQuestion 让用户确认，再用 --plan 完整名称重跑。')
        sys.exit(3)
    return resolve_plan(keyword)


def plan_apps(plan_id):
    resp = api('GET', f'/PlanRelateApp/queryByPlanId?planId={plan_id}')
    data = resp.get('resultData') or {}
    return data.get('planRelateAppList') or []


def resolve_app(plan, git_name):
    apps = plan_apps(plan['id'])
    hit = [a for a in apps if (a.get('gitName') or '').lower() == git_name.lower()]
    if not hit:
        hit = [a for a in apps if git_name.lower() in (a.get('gitName') or '').lower()]
    if len(hit) == 1:
        return hit[0]
    if not hit:
        sys.exit(f'环境「{plan["name"]}」里没有应用：{git_name}')
    print(f'AMBIGUOUS 应用 "{git_name}"，候选：')
    for i, a in enumerate(hit, 1):
        print(f'  {i}. {a.get("gitName")} | appModelName={a.get("appModelName") or "-"} | id={a.get("id")}')
    sys.exit(3)


def image_tags(app_name):
    resp = api('GET', '/thirdParty/harBor/queryTagList?'
               + urllib.parse.urlencode({'projectName': app_name, 'repositoryName': app_name}))
    data = resp.get('resultData')
    return data if isinstance(data, list) else []


# ---------- 构建 ----------

def latest_result(pipeline):
    resp = api('POST', '/PipelineResult/list', {
        'pipelineName': pipeline['pipelineName'], 'pipelineType': 'CI',
        'currentPage': 1, 'pageSize': 1,
    })
    rows = as_rows(resp)
    return rows[0] if rows else None


def job_stages(result_id):
    resp = api('POST', '/JobResult/list', {'pipelineResultId': result_id})
    return as_rows(resp)


def stage_summary(result_id, with_duration=False):
    parts = []
    for job in job_stages(result_id):
        detail = job.get('jobResult')
        if isinstance(detail, str):
            try:
                detail = json.loads(detail)
            except ValueError:
                detail = {}
        dur = (detail or {}).get('duration')
        parts.append(f'{job.get("stageName")}={job.get("status")}' + (f'({dur:.0f}s)' if with_duration and dur else ''))
    return ' '.join(parts)


def wait_build(pipeline, timeout):
    """轮询构建；只在阶段状态变化时输出一行，最终成功/失败各输出一行。"""
    started = time.time()
    last = None
    while time.time() - started < timeout:
        r = latest_result(pipeline)
        if r:
            status = r.get('status')
            branch, commit8 = r.get('branch'), str(r.get('commitId'))[:8]
            stages = stage_summary(r.get('id'))
            if (status, stages) != last:
                print(f'{int(time.time() - started):>4}s {status} {branch} {commit8}  {stages}', flush=True)
                last = (status, stages)
            if status == 'success':
                print(f'BUILD_SUCCESS {branch}-{commit8}  {stage_summary(r.get("id"), True)}', flush=True)
                return r
            if status in ('failed', 'canceled', 'cancel'):
                print(f'BUILD_FAILED {branch} {commit8} status={status}  {stage_summary(r.get("id"), True)}\n'
                      f'查看：{base_url()}/wpg_paas/#/assemblyLine', flush=True)
                sys.exit(1)
        time.sleep(10)
    print(f'BUILD_TIMEOUT {pipeline.get("pipelineName")} 超过 {timeout}s 仍未结束', flush=True)
    sys.exit(1)


# ---------- 部署 ----------

def deploy(plan, app_name, image):
    rec = dict(resolve_app(plan, app_name))
    cfg = json.loads(rec.get('configJson') or '{}')
    stage_key = next((k for k in cfg if k.startswith('RUN_DEPLOY_')), None)
    if not stage_key:
        sys.exit(f'{app_name} 没有部署配置（configJson 为空）')
    cfg[stage_key]['imageTag'] = image
    body = dict(rec)
    body['configJson'] = json.dumps(cfg, ensure_ascii=False)
    body['imageEvn'] = cfg[stage_key].get('imageEvn', 0)
    body['appModelName'] = rec.get('appModelName') or ''
    resp = api('POST', '/PlanRelateApp/deploy', body)
    if not resp.get('success'):
        print(f'DEPLOY_FAILED {app_name} {image} 触发失败：{resp}', flush=True)
        sys.exit(1)
    print(f'DEPLOY_TRIGGERED {app_name} {image} ({plan["name"]})', flush=True)
    return rec.get('updateTime') or 0


def wait_deploy(plan, app_name, since, timeout):
    """轮询部署；只在状态变化时输出一行，最终成功/失败各输出一行。"""
    started = time.time()
    last = None
    while time.time() - started < timeout:
        rec = resolve_app(plan, app_name)
        status = rec.get('status')
        image = ''
        try:
            image = next(iter(json.loads(rec.get('configJson') or '{}').values())).get('imageTag', '')
        except Exception:
            pass
        if status != last:
            print(f'{int(time.time() - started):>4}s {status} {image}', flush=True)
            last = status
        if status == 'success' and (rec.get('updateTime') or 0) > since:
            print(f'DEPLOY_SUCCESS {app_name} {image} {plan["name"]} 更新于 {fmt_time(rec.get("updateTime"))}', flush=True)
            return rec
        if status in ('failed', 'destroy'):
            print(f'DEPLOY_FAILED {app_name} {image} status={status}', flush=True)
            sys.exit(1)
        time.sleep(10)
    print(f'DEPLOY_TIMEOUT {app_name} 超过 {timeout}s 仍未成功', flush=True)
    sys.exit(1)


def fmt_time(ms):
    if not ms:
        return '-'
    return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(ms / 1000))


# ---------- 子命令 ----------

def cmd_status(_args):
    if not (os.environ.get('WPG_PAAS_TOKEN') or load_cfg().get('token')):
        print('NOT_LOGGED_IN 未保存 token，运行 login')
        return
    try:
        plans = all_plans()
    except SystemExit:
        print('NOT_LOGGED_IN token 已失效，运行 login')
        return
    cfg = load_cfg()
    print(f'LOGGED_IN {cfg.get("user") or "-"} · {base_url()} · 可见环境 {len(plans)} 个')


def cmd_login(_args):
    login()


def cmd_selftest(_args):
    """用内置小素数密钥验证 DER 解析与 PKCS#1 v1.5 往返，不需要联网。"""
    import math

    def der(tag, val):
        n = len(val)
        if n < 128:
            return bytes([tag, n]) + val
        b = n.to_bytes((n.bit_length() + 7) // 8, 'big')
        return bytes([tag, 0x80 | len(b)]) + b + val

    def der_int(v):
        b = v.to_bytes((v.bit_length() + 7) // 8 or 1, 'big')
        return der(0x02, b'\x00' + b if b[0] & 0x80 else b)

    p, q = (1 << 127) - 1, (1 << 89) - 1  # 两个梅森素数
    n, e = p * q, 65537
    d = pow(e, -1, (p - 1) * (q - 1) // math.gcd(p - 1, q - 1))
    oid = bytes.fromhex('2a864886f70d010101')
    spki = der(0x30, der(0x30, der(0x06, oid) + der(0x05, b''))
               + der(0x03, b'\x00' + der(0x30, der_int(n) + der_int(e))))
    ct = base64.b64decode(rsa_encrypt('wpg', base64.b64encode(spki).decode()))
    em = pow(int.from_bytes(ct, 'big'), d, n).to_bytes(len(ct), 'big')
    assert em.startswith(b'\x00\x02') and em.endswith(b'\x00wpg'), 'RSA 自检失败'
    print('SELFTEST_OK')


def cmd_plans(args):
    plans = all_plans()
    kw = (args.keyword or '').lower()
    rows = [p for p in plans if not kw or kw in f'{p.get("name")}{p.get("tag")}'.lower()]
    print(f'TOTAL {len(rows)}')
    for p in rows:
        print(f'{p.get("id")}\t{p.get("name")}\t{p.get("tag") or "-"}\t应用{p.get("appNum")}个')


def cmd_pipelines(args):
    kw = (args.keyword or '').lower()
    pipes = (search_pipelines(args.keyword) if args.keyword else []) or all_pipelines()
    rows = [p for p in pipes if not kw or kw in f'{p.get("pipelineName")}{p.get("gitName")}'.lower()]
    print(f'TOTAL {len(rows)}')
    for p in rows:
        print(f'{p.get("id")}\t{p.get("pipelineName")}\t{p.get("gitName")}\t分支{p.get("branchRule")}')


def cmd_build(args):
    pipe = resolve_pipeline(args.pipeline)
    resp = api('GET', f'/Pipeline/manualTriggerPipeline?pipelineId={pipe["id"]}')
    if not resp.get('success'):
        print(f'TRIGGER_FAILED {pipe["pipelineName"]} {resp}', flush=True)
        sys.exit(1)
    print(f'BUILD_TRIGGERED {pipe["pipelineName"]} ({pipe["gitName"]} @ {pipe["branchRule"]})', flush=True)
    if args.wait:
        wait_build(pipe, args.timeout)


def cmd_build_status(args):
    pipe = resolve_pipeline(args.pipeline)
    if args.wait:
        wait_build(pipe, args.timeout)
        return
    r = latest_result(pipe)
    if not r:
        sys.exit('没有构建记录')
    print(f'{r.get("status")}\t{r.get("branch")}\t{str(r.get("commitId"))[:8]}\t{fmt_time(r.get("createTime"))}')
    stages = stage_summary(r.get('id'), True)
    if stages:
        print(stages)


def cmd_images(args):
    plan = resolve_plan_for_app(args.app, args.plan or env_keyword(args.env))
    app = resolve_app(plan, args.app)
    tags = image_tags(app['gitName'])
    print(f'TOTAL {len(tags)}')
    for t in tags:
        print(f'{t.get("name")}\t{t.get("dateTime")}')


def cmd_deploy(args):
    plan = resolve_plan_for_app(args.app, args.plan or env_keyword(args.env))
    since = deploy(plan, args.app, args.image)
    if args.wait:
        wait_deploy(plan, args.app, since, args.timeout)


def cmd_deploy_status(args):
    plan = resolve_plan_for_app(args.app, args.plan or env_keyword(args.env))
    rec = resolve_app(plan, args.app)
    image = ''
    try:
        image = next(iter(json.loads(rec.get('configJson') or '{}').values())).get('imageTag', '')
    except Exception:
        pass
    print(f'{rec.get("status")}\t{image}\t{fmt_time(rec.get("updateTime"))}')


def cmd_release(args):
    """一句话发版：项目名即 gitName，环境关键词决定 plan。"""
    plan = resolve_plan_for_app(args.project, args.plan or env_keyword(args.env))
    pipe = resolve_pipeline(args.pipeline or args.project, args.env if not args.pipeline else None)
    print(f'环境：{plan["name"]}（{plan.get("tag") or plan["id"]}）')
    print(f'流水线：{pipe["pipelineName"]}（{pipe["gitName"]} @ {pipe["branchRule"]}）')

    before = time.time()
    resp = api('GET', f'/Pipeline/manualTriggerPipeline?pipelineId={pipe["id"]}')
    if not resp.get('success'):
        print(f'TRIGGER_FAILED {pipe["pipelineName"]} {resp}', flush=True)
        sys.exit(1)
    print('BUILD_TRIGGERED 等待打包…', flush=True)

    r = wait_build(pipe, args.timeout)
    commit8 = str(r.get('commitId'))[:8]
    branch = r.get('branch') or pipe.get('branchRule')
    image = f'{branch}-{commit8}'

    tags = image_tags(pipe['gitName'])
    if image not in [t.get('name') for t in tags]:
        newer = [t for t in tags
                 if t.get('name') and (parse_date(t.get('dateTime')) or 0) >= before]
        if newer:
            image = newer[0]['name']
        elif tags:
            image = tags[0]['name']
    print(f'镜像：{image}')

    since = deploy(plan, pipe['gitName'], image)
    wait_deploy(plan, pipe['gitName'], since, args.deploy_timeout)


def parse_date(text):
    if not text:
        return None
    for fmt in ('%Y/%m/%d %H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M'):
        try:
            return time.mktime(time.strptime(text, fmt))
        except ValueError:
            continue
    return None


def main():
    p = argparse.ArgumentParser(description='WPG PaaS 一句话发版')
    sub = p.add_subparsers(dest='cmd', required=True)

    sub.add_parser('status').set_defaults(func=cmd_status)
    sub.add_parser('login').set_defaults(func=cmd_login)
    sub.add_parser('selftest', help='验证纯标准库 RSA 实现，无需联网').set_defaults(func=cmd_selftest)

    sp = sub.add_parser('plans', help='列出环境/项目')
    sp.add_argument('--keyword', default='')
    sp.set_defaults(func=cmd_plans)

    sp = sub.add_parser('pipelines', help='列出 CI 流水线')
    sp.add_argument('--keyword', default='')
    sp.set_defaults(func=cmd_pipelines)

    sp = sub.add_parser('build', help='触发打包')
    sp.add_argument('--pipeline', required=True, help='流水线名称/id/gitName 关键词')
    sp.add_argument('--wait', action='store_true')
    sp.add_argument('--timeout', type=int, default=3600)
    sp.set_defaults(func=cmd_build)

    sp = sub.add_parser('build-status', help='查构建状态')
    sp.add_argument('--pipeline', required=True)
    sp.add_argument('--wait', action='store_true')
    sp.add_argument('--timeout', type=int, default=3600)
    sp.set_defaults(func=cmd_build_status)

    sp = sub.add_parser('images', help='查镜像 tag')
    sp.add_argument('--app', required=True, help='应用 gitName')
    sp.add_argument('--plan')
    sp.add_argument('--env', choices=['test', 'dev'])
    sp.set_defaults(func=cmd_images)

    sp = sub.add_parser('deploy', help='触发部署')
    sp.add_argument('--app', required=True, help='应用 gitName')
    sp.add_argument('--image', required=True, help='镜像 tag')
    sp.add_argument('--plan')
    sp.add_argument('--env', choices=['test', 'dev'])
    sp.add_argument('--wait', action='store_true')
    sp.add_argument('--timeout', type=int, default=900)
    sp.set_defaults(func=cmd_deploy)

    sp = sub.add_parser('deploy-status', help='查部署状态')
    sp.add_argument('--app', required=True)
    sp.add_argument('--plan')
    sp.add_argument('--env', choices=['test', 'dev'])
    sp.set_defaults(func=cmd_deploy_status)

    sp = sub.add_parser('release', help='一句话发版：打包→等待→部署→校验')
    sp.add_argument('--project', required=True, help='应用 gitName，如 wpg-wise-dispatch-front')
    sp.add_argument('--pipeline', help='流水线名称/id，省略则按 project 匹配')
    sp.add_argument('--plan', help='环境/项目名称或 tag')
    sp.add_argument('--env', choices=['test', 'dev'])
    sp.add_argument('--timeout', type=int, default=3600)
    sp.add_argument('--deploy-timeout', type=int, default=900)
    sp.set_defaults(func=cmd_release)

    args = p.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
