#!/usr/bin/env python3
"""WPG Jira 工单 CLI（仅标准库）。用法：python jira.py {login|status|meta|projects|search|stats|get|create|...} ..."""

import argparse
import base64
import getpass
import html
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import Counter
from datetime import date

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(os.path.expanduser('~'), '.wpg-jira.json')
USER_DEFAULTS_PATH = os.path.join(os.path.expanduser('~'), '.wpg-jira-defaults.json')
DEFAULT_BASE = 'http://jira.cloud4water.com'

CONFIG = None


def load_file_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding='utf-8') as f:
            return json.load(f)
    return {}


def save_config(base, user, passwd):
    cfg = {'base': base, 'user': user, 'pass': passwd}
    with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    return cfg


LOGIN_PAGE = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>WPG · Jira</title><style>
:root{{--canvas:#f5f5f7;--card:#fff;--ink:#1d1d1f;--muted:#7a7a7a;--hairline:#e0e0e0;
--primary:#0066cc;--primary-hover:#0071e3;--error:#d70015}}
*{{box-sizing:border-box}}html,body{{height:100%}}
body{{margin:0;display:grid;place-items:center;padding:24px;background:var(--canvas);color:var(--ink);
font-family:"SF Pro Text",system-ui,-apple-system,"Segoe UI Variable","Segoe UI","Microsoft YaHei",sans-serif;
-webkit-font-smoothing:antialiased}}
.card{{width:min(400px,100%);padding:48px 40px 36px;border-radius:18px;
background:var(--card);border:1px solid var(--hairline);animation:fadeup .5s cubic-bezier(.25,.1,.25,1) both}}
@keyframes fadeup{{from{{opacity:0;transform:translateY(12px)}}to{{opacity:1;transform:none}}}}
.stagger>*{{animation:fadeup .5s cubic-bezier(.25,.1,.25,1) both}}
.stagger>*:nth-child(1){{animation-delay:.04s}}
.stagger>*:nth-child(2){{animation-delay:.08s}}
.stagger>*:nth-child(3){{animation-delay:.12s}}
.stagger>*:nth-child(4){{animation-delay:.16s}}
.stagger>*:nth-child(5){{animation-delay:.2s}}
.mark{{width:44px;height:44px;margin:0 0 20px;border-radius:11px;background:var(--ink);color:#fff;
display:flex;align-items:center;justify-content:center;
font-family:"SF Pro Display",system-ui,-apple-system,sans-serif;
font-size:20px;font-weight:600;letter-spacing:-.02em}}
h1{{margin:0 0 8px;font-family:"SF Pro Display",system-ui,-apple-system,sans-serif;
font-size:34px;font-weight:600;line-height:1.1;letter-spacing:-.374px}}
.sub{{margin:0 0 32px;font-size:14px;line-height:1.43;letter-spacing:-.224px;color:var(--muted)}}
label{{display:block;margin:0 0 8px;font-size:14px;font-weight:600;line-height:1.29;letter-spacing:-.224px}}
.field{{margin-bottom:20px}}
input{{width:100%;height:44px;padding:0 16px;border-radius:11px;border:1px solid var(--hairline);
background:#fff;font-family:inherit;font-size:17px;letter-spacing:-.374px;color:var(--ink);
outline:none;transition:border-color .15s,outline-color .15s}}
input::placeholder{{color:#b0b0b5}}
input:focus{{border-color:var(--primary-hover);outline:2px solid var(--primary-hover);outline-offset:1px}}
button{{width:100%;height:46px;margin-top:4px;border:0;border-radius:9999px;cursor:pointer;
background:var(--primary);color:#fff;font-family:inherit;font-size:17px;letter-spacing:-.374px;
transition:background .15s,transform .1s}}
button:hover{{background:var(--primary-hover)}}
button:active{{transform:scale(.98)}}
button:focus-visible{{outline:2px solid var(--primary-hover);outline-offset:3px}}
.err{{margin:0 0 20px;padding:12px 14px;border-radius:11px;background:#fff5f5;border:1px solid #f5c2c2;
color:var(--error);font-size:14px;line-height:1.43;letter-spacing:-.224px}}
.foot{{margin:24px 0 0;text-align:center;font-size:12px;line-height:1.3;letter-spacing:-.12px;color:var(--muted)}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important;transition:none!important}}}}
</style></head><body>
<main class="card">
<div class="stagger">
<div class="mark">W</div>
<h1>登录 Jira</h1>
<p class="sub">{base} · 凭据仅保存在本机</p>
</div>
{err}
<form method="post" class="stagger">
<div class="field"><label for="u">账号</label>
<input id="u" name="user" autocomplete="username" placeholder="请输入账号" autofocus></div>
<div class="field"><label for="p">密码</label>
<input id="p" name="pass" type="password" autocomplete="current-password" placeholder="请输入密码"></div>
<button type="submit">登录</button>
</form>
<p class="foot">wpg-create-jira · 本地回环</p>
</main></body></html>'''

SUCCESS_PAGE = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>已登录</title><style>
:root{{--canvas:#f5f5f7;--card:#fff;--ink:#1d1d1f;--muted:#7a7a7a;--hairline:#e0e0e0;--primary:#0066cc}}
body{{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:var(--canvas);color:var(--ink);
font-family:"SF Pro Text",system-ui,-apple-system,"Segoe UI Variable","Segoe UI","Microsoft YaHei",sans-serif;
-webkit-font-smoothing:antialiased}}
.card{{width:min(380px,100%);padding:48px 40px 40px;border-radius:18px;text-align:center;
background:var(--card);border:1px solid var(--hairline);animation:fadeup .5s cubic-bezier(.25,.1,.25,1) both}}
@keyframes fadeup{{from{{opacity:0;transform:translateY(12px)}}to{{opacity:1;transform:none}}}}
.circle{{width:64px;height:64px;margin:0 auto 24px;border-radius:50%;background:var(--primary);
display:flex;align-items:center;justify-content:center;
animation:pop .45s .1s cubic-bezier(.25,.1,.25,1) both}}
@keyframes pop{{from{{transform:scale(.7);opacity:0}}to{{transform:scale(1);opacity:1}}}}
.tick{{width:30px;height:30px;fill:none;stroke:#fff;stroke-width:3.5;stroke-linecap:round;stroke-linejoin:round;
stroke-dasharray:40;stroke-dashoffset:40;animation:draw .4s .3s ease-out forwards}}
@keyframes draw{{to{{stroke-dashoffset:0}}}}
h1{{margin:0 0 10px;font-family:"SF Pro Display",system-ui,-apple-system,sans-serif;
font-size:34px;font-weight:600;line-height:1.1;letter-spacing:-.374px}}
p{{margin:0;font-size:17px;line-height:1.47;letter-spacing:-.374px;color:var(--muted)}}
b{{color:var(--ink);font-weight:600}}
.cd{{margin-top:20px;font-size:14px;line-height:1.43;letter-spacing:-.224px}}
#cd{{color:var(--primary);font-weight:600}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important;transition:none!important}}}}
</style></head><body><main class="card">
<div class="circle"><svg class="tick" viewBox="0 0 24 24"><path d="M5 13l4 4L19 7"/></svg></div>
<h1>登录成功</h1>
<p><b>{name}</b></p>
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


def web_login(base):
    """浏览器登录：本地起页面，用户在浏览器里填账号密码，验证通过后保存。"""
    import http.server
    import secrets
    import time
    import webbrowser

    nonce = secrets.token_urlsafe(12)
    state = {'ok': False}

    def render(err='', user=''):
        return LOGIN_PAGE.format(base=html.escape(base), err=err, user=html.escape(user))

    class Handler(http.server.BaseHTTPRequestHandler):
        def _send(self, code, page):
            body = page.encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except ConnectionError:
                pass  # 浏览器提前关页，忽略即可

        def do_GET(self):
            if self.path.rstrip('/') == '/' + nonce:
                self._send(200, render())
            else:
                self._send(404, '<h1>404</h1>')

        def do_POST(self):
            if self.path.rstrip('/') != '/' + nonce:
                self._send(404, '<h1>404</h1>')
                return
            size = int(self.headers.get('Content-Length') or 0)
            form = urllib.parse.parse_qs(self.rfile.read(size).decode('utf-8', 'replace'))
            user = form.get('user', [''])[0].strip()
            passwd = form.get('pass', [''])[0]
            if not (user and passwd):
                self._send(200, render('<p class="err">请输入账号和密码</p>', user))
                return
            try:
                me = send(base, user, passwd, 'GET', '/rest/api/2/myself')
            except urllib.error.HTTPError as e:
                self._send(200, render(f'<p class="err">登录失败 HTTP {e.code}，请检查账号密码</p>', user))
                return
            except Exception as e:
                self._send(200, render(f'<p class="err">连接失败：{html.escape(str(e))}</p>', user))
                return
            save_config(base, user, passwd)
            state['ok'] = True
            self._send(200, SUCCESS_PAGE.format(name=html.escape(me.get('displayName') or user)))
            print(f'登录成功：{me.get("displayName") or user}')
            print(f'凭据已保存到 {CONFIG_PATH}（仅本机）')

        def log_message(self, *_args):
            pass

    server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
    server.timeout = 30
    url = f'http://127.0.0.1:{server.server_port}/{nonce}'
    print(f'请在浏览器完成登录：{url}', flush=True)
    if not open_login_window(url):
        print('未能自动打开浏览器，请手动访问上面的地址')
    deadline = time.time() + 300
    while not state['ok'] and time.time() < deadline:
        server.handle_request()
    server.server_close()
    if not state['ok']:
        sys.exit('登录超时或已取消')
    return load_file_config()


def open_login_window(url):
    """用 Chromium 的 --app 模式打开登录页：独立窗口无地址栏，成功后 window.close() 才能生效。"""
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


def login(base, mode=None):
    """登录：默认浏览器登录页；mode='tty' 时终端输入。"""
    if mode != 'tty':
        return web_login(base)
    print(f'登录 {base}')
    try:
        user = input('账号: ').strip()
        passwd = getpass.getpass('密码: ')
    except (EOFError, KeyboardInterrupt):
        sys.exit('未输入凭据，已取消')
    if not (user and passwd):
        sys.exit('账号或密码为空，已取消')
    try:
        me = send(base, user, passwd, 'GET', '/rest/api/2/myself')
    except urllib.error.HTTPError as e:
        sys.exit(f'登录失败 HTTP {e.code}，请检查账号密码')
    save_config(base, user, passwd)
    print(f'登录成功：{me.get("displayName") or user}')
    print(f'凭据已保存到 {CONFIG_PATH}（仅本机）')
    return load_file_config()


def config():
    global CONFIG
    if CONFIG is not None:
        return CONFIG
    file_cfg = load_file_config()
    base = (os.environ.get('WPG_JIRA_BASE') or file_cfg.get('base') or DEFAULT_BASE).rstrip('/')
    user = os.environ.get('WPG_JIRA_USER') or file_cfg.get('user')
    passwd = os.environ.get('WPG_JIRA_PASS') or file_cfg.get('pass')
    cfg = {'base': base, 'user': user, 'pass': passwd}
    if not (user and passwd):
        cfg = login(base)
    CONFIG = cfg
    return cfg


def send(base, user, passwd, method, path, payload=None):
    data = json.dumps(payload).encode('utf-8') if payload is not None else None
    req = urllib.request.Request(
        base + path,
        data=data,
        method=method,
        headers={'Accept': 'application/json', 'Content-Type': 'application/json'},
    )
    req.add_header('Authorization', auth_header(user, passwd))
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode('utf-8')
        return json.loads(body) if body else {}


def auth_header(user, passwd):
    return 'Basic ' + base64.b64encode(f'{user}:{passwd}'.encode()).decode()


def upload(key, paths):
    cfg = config()
    boundary = '----wpg' + uuid.uuid4().hex
    body = bytearray()
    for path in paths:
        if not os.path.isfile(path):
            sys.exit(f'文件不存在：{path}')
        filename = os.path.basename(path)
        with open(path, 'rb') as f:
            content = f.read()
        body += f'--{boundary}\r\n'.encode()
        body += f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode('utf-8')
        body += b'Content-Type: application/octet-stream\r\n\r\n'
        body += content + b'\r\n'
    body += f'--{boundary}--\r\n'.encode()
    req = urllib.request.Request(
        f"{cfg['base']}/rest/api/2/issue/{key}/attachments",
        data=bytes(body),
        method='POST',
        headers={
            'X-Atlassian-Token': 'no-check',
            'Content-Type': f'multipart/form-data; boundary={boundary}',
            'Accept': 'application/json',
            'Authorization': auth_header(cfg['user'], cfg['pass']),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode('utf-8') or '[]')
    except urllib.error.HTTPError as e:
        sys.exit(f"上传失败 HTTP {e.code}: {e.read().decode('utf-8', 'replace')}")


def api(method, path, payload=None):
    cfg = config()
    try:
        return send(cfg['base'], cfg['user'], cfg['pass'], method, path, payload)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            sys.exit(f'凭据已失效，请重新登录：python "{os.path.abspath(__file__)}" login')
        sys.exit(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')}")


def issue_types(project):
    query = urllib.parse.urlencode(
        {'projectKeys': project, 'expand': 'projects.issuetypes.fields'}
    )
    data = api('GET', '/rest/api/2/issue/createmeta?' + query)
    projects = data.get('projects') or []
    if not projects:
        sys.exit(f'项目不可用或无权限：{project}')
    return projects[0]['issuetypes']


def pick_type(project, name):
    types = issue_types(project)
    if not name:
        return types
    for t in types:
        if name in (t['name'], t['id']):
            return t
    sys.exit(f"未知问题类型 {name}，可选：{', '.join(t['name'] for t in types)}")


def option_label(v):
    return v.get('value') or v.get('name') or v.get('key') or ''


def resolve_option(field, raw):
    options = field.get('allowedValues') or []
    for v in options:
        if raw in (option_label(v), str(v.get('id')), v.get('key')):
            return {'id': v['id']}
    labels = ', '.join(f'{option_label(v)}({v["id"]})' for v in options[:30])
    sys.exit(f"字段「{field['name']}」不支持值 {raw}。可选：{labels}")


def coerce(field, raw):
    schema = field.get('schema') or {}
    custom = schema.get('custom') or ''
    if isinstance(raw, (int, float)):
        return raw
    raw = str(raw).strip()
    if custom.endswith(':datepicker') or custom.endswith(':datetime'):
        return date.today().isoformat() if raw.lower() == 'today' else raw
    if raw.startswith('{') or raw.startswith('['):
        try:
            return json.loads(raw)
        except ValueError:
            pass
    if schema.get('type') == 'number' or custom.endswith(':float'):
        try:
            return float(raw)
        except ValueError:
            sys.exit(f"字段「{field['name']}」需要数字，收到 {raw}")
    if schema.get('type') == 'array':
        return [resolve_option(field, s.strip()) for s in raw.split(',') if s.strip()]
    if field.get('allowedValues'):
        return resolve_option(field, raw)
    return raw


def load_defaults(project):
    if not os.path.exists(USER_DEFAULTS_PATH):
        return {}
    with open(USER_DEFAULTS_PATH, encoding='utf-8') as f:
        return (json.load(f).get(project) or {})


def cmd_meta(args):
    types = pick_type(args.project, args.type)
    for t in types if isinstance(types, list) else [types]:
        print(f"\n[{t['name']}] id={t['id']}")
        for key, field in t['fields'].items():
            if not field.get('required'):
                continue
            schema = field.get('schema') or {}
            kind = schema.get('custom', '').split(':')[-1] or schema.get('type')
            line = f"  - {field.get('name')} ({key}) {kind}"
            options = field.get('allowedValues') or []
            if options:
                preview = ', '.join(f'{option_label(v)}={v["id"]}' for v in options[:40])
                more = ' ...' if len(options) > 40 else ''
                line += f"\n      可选: {preview}{more}"
            print(line)


def ask_field(field):
    """交互式补齐必填字段：有可选值列编号，否则直接输入；多选用逗号分隔编号。"""
    name = field.get('name') or field['key']
    options = field.get('allowedValues') or []
    try:
        if options:
            print(f'\n请选择【{name}】:')
            for i, v in enumerate(options, 1):
                print(f'  {i}. {option_label(v)}')
            raw = input('输入序号或值: ').strip()
            parts = [p.strip() for p in raw.split(',') if p.strip()]
            if parts and all(p.isdigit() for p in parts):
                picked = [options[int(p) - 1] for p in parts if 1 <= int(p) <= len(options)]
                if picked:
                    return ','.join(option_label(v) for v in picked)
            if not raw:
                sys.exit(f'字段【{name}】不能为空，已取消')
            return raw
        raw = input(f'请输入【{name}】: ').strip()
    except (EOFError, KeyboardInterrupt):
        sys.exit(f'已取消，缺少必填字段【{name}】')
    if not raw:
        sys.exit(f'字段【{name}】不能为空，已取消')
    return raw


def cmd_create(args):
    fields_spec = {}
    for item in args.field or []:
        if '=' not in item:
            sys.exit(f'--field 格式应为 字段名=值，收到：{item}')
        name, value = item.split('=', 1)
        fields_spec[name.strip()] = value.strip()

    defaults = load_defaults(args.project) if args.use_defaults else {}
    type_name = args.type or defaults.get('issuetype') or '任务'
    itype = pick_type(args.project, type_name)
    all_fields = itype['fields']  # fieldId -> field
    by_label = {f.get('name'): key for key, f in all_fields.items()}

    def field_key(name_or_id):
        return name_or_id if name_or_id in all_fields else by_label.get(name_or_id)

    fields = {'project': {'key': args.project}, 'issuetype': {'id': itype['id']}}
    if args.summary:
        fields['summary'] = args.summary
    fields['description'] = args.desc or args.summary
    if args.assignee:
        fields['assignee'] = {'name': args.assignee}

    # 先套项目默认值（仅必填字段），再套显式 --field 覆盖
    for name, raw in defaults.get('fields', {}).items():
        key = field_key(name)
        if key and all_fields[key].get('required') and key not in fields:
            fields[key] = coerce(all_fields[key], raw)
    for name, raw in fields_spec.items():
        key = field_key(name)
        if not key:
            sys.exit(f"项目 {args.project} 的问题类型 {itype['name']} 没有字段「{name}」")
        fields[key] = coerce(all_fields[key], raw)

    # reporter 默认当前登录人，不强制
    missing = [
        key for key, f in all_fields.items() if f.get('required') and key not in fields and key != 'reporter'
    ]
    if missing:
        if sys.stdin.isatty():
            for key in list(missing):
                raw = ask_field(all_fields[key])
                fields[key] = coerce(all_fields[key], raw)
                missing.remove(key)
        else:
            names = ', '.join(all_fields[key].get('name') or key for key in missing)
            sys.exit(f"缺少必填字段：{names}。用 --field \"字段名=值\" 补充")

    payload = {'fields': fields}
    if args.dry_run:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    resp = api('POST', '/rest/api/2/issue', payload)
    base = config()['base']
    print(f"CREATED {resp['key']} {base}/browse/{resp['key']}")


def cmd_get(args):
    path = '/rest/api/2/issue/' + args.key
    if args.fields:
        path += '?' + urllib.parse.urlencode({'fields': args.fields})
    data = api('GET', path)
    print(json.dumps(data.get('fields', data), ensure_ascii=False, indent=2))


def cmd_comment(args):
    data = api('POST', f'/rest/api/2/issue/{args.key}/comment', {'body': args.body})
    print(f"COMMENTED {args.key} {data.get('id')}")


def cmd_del_comment(args):
    api('DELETE', f'/rest/api/2/issue/{args.key}/comment/{args.id}')
    print(f"DELETED {args.key} comment {args.id}")


def cmd_edit_comment(args):
    cur = api('GET', f'/rest/api/2/issue/{args.key}/comment/{args.id}')
    body = args.body if args.body is not None else (args.prepend or '') + (cur.get('body') or '')
    api('PUT', f'/rest/api/2/issue/{args.key}/comment/{args.id}', {'body': body})
    print(f"UPDATED {args.key} comment {args.id}: {body}")


def cmd_attach(args):
    for item in upload(args.key, args.files):
        print(f"ATTACHED {args.key} {item.get('filename')} {item.get('content')}")


def cmd_projects(args):
    for p in api('GET', '/rest/api/2/project'):
        print(f"{p['key']}\t{p['name']}")


def cmd_search(args):
    jql = args.jql
    if not jql:
        if not args.project:
            sys.exit('需要 --jql，或 --project（可加 --type）')
        jql = f'project = {args.project}'
        if args.type:
            jql += f' AND issuetype = "{args.type}"'
        jql += ' ORDER BY key ASC'
    path = '/rest/api/2/search?' + urllib.parse.urlencode({
        'jql': jql,
        'maxResults': args.max,
        'fields': 'summary,status,assignee,duedate',
    })
    data = api('GET', path)
    print(f"TOTAL {data.get('total')}")
    for it in data.get('issues', []):
        f = it['fields']
        status = (f.get('status') or {}).get('name') or '-'
        assignee = (f.get('assignee') or {}).get('displayName') or '-'
        print(f"{it['key']}\t{status}\t{assignee}\t{f.get('summary')}")


def cmd_stats(args):
    year = args.year or date.today().year
    jql = f'assignee = {args.assignee or "currentUser()"}'
    if args.type:
        jql += f' AND issuetype = "{args.type}"'
    jql += f' AND statusCategory = Done AND resolutiondate >= "{year}-01-01" AND resolutiondate < "{year + 1}-01-01"'
    counts, total = Counter(), 0
    start = 0
    while True:
        path = '/rest/api/2/search?' + urllib.parse.urlencode({
            'jql': jql, 'startAt': start, 'maxResults': 100, 'fields': 'project'})
        data = api('GET', path)
        for it in data.get('issues', []):
            p = it['fields']['project']
            counts[f"{p['key']}\t{p['name']}"] += 1
        start += len(data.get('issues') or [])
        if not data.get('issues') or start >= data.get('total', 0):
            break
    print(f"YEAR {year} TOTAL {start}")
    for name, n in counts.most_common():
        print(f"{name}\t{n}")


def cmd_status(args):
    cfg = load_file_config()
    base = (os.environ.get('WPG_JIRA_BASE') or cfg.get('base') or DEFAULT_BASE).rstrip('/')
    user = os.environ.get('WPG_JIRA_USER') or cfg.get('user')
    passwd = os.environ.get('WPG_JIRA_PASS') or cfg.get('pass')
    if not (user and passwd):
        print('NOT_LOGGED_IN')
        return
    try:
        me = send(base, user, passwd, 'GET', '/rest/api/2/myself')
    except urllib.error.HTTPError as e:
        print(f'NOT_LOGGED_IN 凭据无效 HTTP {e.code}')
        return
    except Exception as e:
        print(f'NOT_LOGGED_IN 连接失败 {e}')
        return
    print('LOGGED_IN ' + (me.get('displayName') or user))


def cmd_login(args):
    global CONFIG
    base = (os.environ.get('WPG_JIRA_BASE') or load_file_config().get('base') or DEFAULT_BASE).rstrip('/')
    mode = 'tty' if args.tty else None
    CONFIG = login(base, mode)


def main():
    parser = argparse.ArgumentParser(description='WPG Jira 工单 CLI')
    sub = parser.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('login', help='登录并保存本机凭据（浏览器登录）')
    p.add_argument('--tty', action='store_true', help='强制终端输入登录（默认浏览器登录）')
    p.set_defaults(func=cmd_login)

    p = sub.add_parser('status', help='检查是否已登录')
    p.set_defaults(func=cmd_status)

    p = sub.add_parser('meta', help='查看问题类型必填字段与可选值')
    p.add_argument('project')
    p.add_argument('--type', help='问题类型名称或 id；省略则列出全部类型')
    p.set_defaults(func=cmd_meta)

    p = sub.add_parser('create', help='创建工单')
    p.add_argument('--project', required=True)
    p.add_argument('--type', help='问题类型；省略则按「任务」创建')
    p.add_argument('--summary', required=True)
    p.add_argument('--desc')
    p.add_argument('--assignee', help='Jira username')
    p.add_argument('--field', action='append', help='字段名=值，可重复')
    p.add_argument('--use-defaults', action='store_true', help='使用当前用户 ~/.wpg-jira-defaults.json 中该项目的默认值（需先征得用户同意）')
    p.add_argument('--dry-run', action='store_true')
    p.set_defaults(func=cmd_create)

    p = sub.add_parser('comment', help='给工单添加注释')
    p.add_argument('key')
    p.add_argument('--body', required=True)
    p.set_defaults(func=cmd_comment)

    p = sub.add_parser('del-comment', help='删除工单注释')
    p.add_argument('key')
    p.add_argument('--id', required=True, help='注释 id')
    p.set_defaults(func=cmd_del_comment)

    p = sub.add_parser('edit-comment', help='编辑注释（默认在原文前追加 --prepend）')
    p.add_argument('key')
    p.add_argument('--id', required=True, help='注释 id')
    p.add_argument('--prepend', help='追加到原文前面的文字')
    p.add_argument('--body', help='整体替换的新内容')
    p.set_defaults(func=cmd_edit_comment)

    p = sub.add_parser('attach', help='给已有工单上传附件')
    p.add_argument('key')
    p.add_argument('files', nargs='+')
    p.set_defaults(func=cmd_attach)

    p = sub.add_parser('get', help='读取工单字段')
    p.add_argument('key')
    p.add_argument('--fields', help='逗号分隔，如 summary,assignee,status')
    p.set_defaults(func=cmd_get)

    p = sub.add_parser('projects', help='列出可见项目及 key')
    p.set_defaults(func=cmd_projects)

    p = sub.add_parser('search', help='按 JQL 或项目/类型查询工单')
    p.add_argument('--jql', help='完整 JQL，如 "project = DDRJYY AND issuetype = 故事"')
    p.add_argument('--project', help='项目 key，省略 --jql 时使用')
    p.add_argument('--type', help='问题类型，如 故事、任务、子任务')
    p.add_argument('--max', type=int, default=50, help='最多返回条数，默认 50')
    p.set_defaults(func=cmd_search)

    p = sub.add_parser('stats', help='统计某人当年已完成的工单数，按项目分组')
    p.add_argument('--year', type=int, help='年份，默认今年')
    p.add_argument('--assignee', help='Jira username，默认当前登录人')
    p.add_argument('--type', help='只看某问题类型，如 任务、故事、子任务')
    p.set_defaults(func=cmd_stats)

    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
