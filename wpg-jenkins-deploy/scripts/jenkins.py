#!/usr/bin/env python3
"""WPG 内部 Jenkins 打包发版：列流水线 → 触发构建 → 等待结果。

用法：python jenkins.py {status|login|jobs|params|run|last|log|selftest} ...
"""

import argparse
import base64
import html
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE = 'http://10.10.15.132:28080'
DEFAULT_ROOT = '/view/GIS/job/dispatch-front'
GIS_ROOT = '/view/GIS'
CONFIG_PATH = os.path.join(os.path.expanduser('~'), '.wpg-jenkins.json')


# ---------- 配置 ----------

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
        os.environ.get('WPG_JENKINS_BASE') or load_cfg().get('base') or DEFAULT_BASE
    ).rstrip('/')


def auth():
    a = os.environ.get('WPG_JENKINS_AUTH') or load_cfg().get('auth')
    return a or login()


# ---------- HTTP ----------

def http(method, path, body=None, ctype=None, auth_str=None, timeout=60, extra=None):
    url = path if path.startswith('http') else base_url() + path
    headers = {'Accept': 'application/json', 'User-Agent': 'wpg-jenkins-skill'}
    if extra:
        headers.update(extra)
    if auth_str:
        headers['Authorization'] = 'Basic ' + auth_str
    if ctype:
        headers['Content-Type'] = ctype
    data = body if method in ('POST', 'PUT') else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode('utf-8', 'replace'), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8', 'replace'), e.headers


def api_json(path, method='GET', body=None, ctype=None):
    a = auth()
    for _ in range(2):
        st, text, _ = http(method, path, body=body, ctype=ctype, auth_str=a)
        if st in (401, 403):
            a = login()
            continue
        if st >= 400:
            sys.exit(f'HTTP {st} {path}\n{text[:300]}')
        return json.loads(text) if text.strip() else {}
    sys.exit(f'HTTP 403 {path}：账号无权限')


def crumb_headers():
    """CSRF 开启时触发构建需要 crumb；crumb 绑定会话，需带上同一 JSESSIONID。"""
    st, text, hdrs = http('GET', '/crumbIssuer/api/json', auth_str=auth())
    if st != 200:
        return {}
    try:
        d = json.loads(text)
        out = {d['crumbRequestField']: d['crumb']}
    except (ValueError, KeyError):
        return {}
    cookie = hdrs.get('Set-Cookie')
    if cookie:
        out['Cookie'] = cookie.split(';')[0]
    return out


# ---------- 登录（本地弹窗，凭据只存本机） ----------

LOGIN_PAGE = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>WPG · Jenkins</title><style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f5f5f7;color:#1d1d1f;
font-family:system-ui,"Microsoft YaHei",sans-serif}
.card{width:min(400px,92vw);padding:44px 40px;border-radius:18px;background:#fff;border:1px solid #e0e0e0}
h1{margin:0 0 8px;font-size:30px}p.sub{margin:0 0 28px;color:#7a7a7a;font-size:14px}
label{display:block;margin:0 0 8px;font-size:14px;font-weight:600}
.field{margin-bottom:18px}input{width:100%;box-sizing:border-box;height:44px;padding:0 16px;
border-radius:11px;border:1px solid #e0e0e0;font-size:16px;outline:none}
input:focus{border-color:#0066cc;outline:2px solid #0066cc}button{width:100%;height:46px;border:0;
border-radius:999px;background:#0066cc;color:#fff;font-size:16px;cursor:pointer}
button:hover{background:#0071e3}.err{margin:0 0 18px;padding:12px 14px;border-radius:11px;
background:#fff5f5;border:1px solid #f5c2c2;color:#d70015;font-size:14px}
.foot{margin:22px 0 0;text-align:center;font-size:12px;color:#7a7a7a}
</style></head><body><main class="card"><h1>登录 Jenkins</h1>
<p class="sub">__BASE__ · 凭据仅保存在本机</p>__ERR__
<form method="post"><div class="field"><label for="u">账号</label>
<input id="u" name="user" autocomplete="username" placeholder="请输入账号" autofocus></div>
<div class="field"><label for="p">密码 / API Token</label>
<input id="p" name="pass" type="password" autocomplete="current-password" placeholder="请输入密码或 API Token"></div>
<button type="submit">登录</button></form>
<p class="foot">wpg-jenkins-deploy · 本地回环</p></main></body></html>'''

SUCCESS_PAGE = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>已登录</title><style>body{margin:0;min-height:100vh;display:grid;place-items:center;
background:#f5f5f7;font-family:system-ui,"Microsoft YaHei",sans-serif;text-align:center}
.card{padding:44px 40px;border-radius:18px;background:#fff;border:1px solid #e0e0e0}
h1{margin:0 0 10px;font-size:28px}p{margin:0;color:#7a7a7a}</style></head><body>
<main class="card"><h1>登录成功</h1><p>可以关闭这个窗口，回到 Trae 继续发版。</p></main>
<script>setTimeout(function(){window.close()},1500)</script></body></html>'''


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


def verify_login(user, passwd):
    """用 Basic Auth 访问 /api/json 验证凭据。"""
    a = base64.b64encode(f'{user}:{passwd}'.encode('utf-8')).decode()
    st, text, _ = http('GET', '/api/json?tree=jobs[name]', auth_str=a, timeout=20)
    if st != 200:
        raise RuntimeError(f'登录失败（HTTP {st}），请检查账号密码')
    return a


def login():
    import http.server

    cfg = load_cfg()
    base = base_url()
    nonce = secrets.token_urlsafe(16)
    state = {'auth': None}

    def login_page(err=''):
        # 不用 str.format，避免 CSS 花括号转义
        return LOGIN_PAGE.replace('__BASE__', html.escape(base_url())).replace('__ERR__', err)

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
            self._send(200, login_page())

        def do_POST(self):
            if self.path != '/' + nonce:
                self._send(404, 'not found')
                return
            length = int(self.headers.get('Content-Length') or 0)
            form = urllib.parse.parse_qs(self.rfile.read(length).decode('utf-8'))
            user = (form.get('user') or [''])[0].strip()
            passwd = (form.get('pass') or [''])[0]
            if not (user and passwd):
                self._send(200, login_page('<p class="err">请输入账号和密码</p>'))
                return
            try:
                state['auth'] = verify_login(user, passwd)
            except Exception as e:  # 登录失败把原因显示在页面上
                self._send(200, login_page(
                    f'<p class="err">{html.escape(str(e)[:200])}</p>',
                ))
                return
            save_cfg(base=base, auth=state['auth'], user=user)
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
    while not state['auth'] and time.time() < deadline:
        server.handle_request()
    server.server_close()
    if not state['auth']:
        sys.exit('登录超时或已取消')
    print(f'凭据已保存到 {CONFIG_PATH}（仅本机）')
    return state['auth']


# ---------- 流水线 ----------

def path_of(url):
    return urllib.parse.urlsplit(url).path


def list_jobs(root, keyword=None):
    """递归列出目录下的 job（含子目录）。"""
    found, seen = [], set()
    stack = [root]
    while stack:
        p = stack.pop()
        if p in seen:
            continue
        seen.add(p)
        try:
            data = api_json(p.rstrip('/') + '/api/json?tree=jobs[name,url,_class,color,'
                                               'lastBuild[number,result,building,timestamp]]')
        except SystemExit:
            continue
        for job in data.get('jobs') or []:
            jp = path_of(job.get('url', ''))
            if not jp:
                continue
            if 'Folder' in (job.get('_class') or ''):
                stack.append(jp)
            else:
                lb = job.get('lastBuild') or {}
                found.append({
                    'name': job.get('name'),
                    'path': jp,
                    'color': job.get('color'),
                    'number': lb.get('number'),
                    'result': 'BUILDING' if lb.get('building') else lb.get('result'),
                    'time': lb.get('timestamp'),
                })
    if keyword:
        kw = keyword.lower()
        found = [j for j in found if kw in j['name'].lower() or kw in j['path'].lower()]
    return sorted(found, key=lambda j: j['path'])


def match_jobs(jobs, name):
    """返回 (精确命中, 模糊命中)。"""
    exact = [j for j in jobs if j['path'].rstrip('/') == name.rstrip('/')]
    if not exact:
        exact = [j for j in jobs if j['name'] == name]
    hits = [j for j in jobs if name.lower() in j['name'].lower() or name.lower() in j['path'].lower()]
    return exact, hits


def global_search(query):
    """全实例搜索流水线（不受分组限制）。"""
    d = api_json('/search/suggest?query=' + urllib.parse.quote(query))
    out = []
    for s in d.get('suggestions') or []:
        url = s.get('url')
        if not url:
            continue
        out.append({
            'name': s.get('name'),
            'path': path_of(url),
            'basename': url.rstrip('/').split('/')[-1],
        })
    return out


def list_views():
    d = api_json('/api/json?tree=views[name,url]')
    return [{'name': v['name'], 'path': path_of(v['url'])} for v in d.get('views') or []]


def resolve_job(name):
    """本部门 → GIS 其他分组 → 全实例搜索。"""
    jobs = list_jobs(DEFAULT_ROOT)
    exact, hits = match_jobs(jobs, name)
    if len(exact) == 1:
        return exact[0]['path']
    if len(hits) == 1:
        return hits[0]['path']
    if not exact and not hits:
        for g in list_groups():
            if g['path'].rstrip('/') == DEFAULT_ROOT.rstrip('/'):
                continue
            gexact, ghits = match_jobs(list_jobs(g['path']), name)
            exact += gexact
            hits += ghits
            if len(exact) == 1:
                return exact[0]['path']
            if len(exact) > 1:
                break
    if len(exact) == 1:
        return exact[0]['path']
    if len(hits) == 1:
        return hits[0]['path']
    if not exact and not hits:
        suggestions = global_search(name)
        found = [s for s in suggestions if s['basename'] == name]
        if len(found) == 1:
            return found[0]['path']
        exact, hits = found, suggestions
    print('CANDIDATES')
    for j in exact or hits or jobs:
        print(f"{j['name']}\t{j['path']}")
    sys.exit(3)


def list_groups():
    """GIS 视图下的分组（Folder）。"""
    d = api_json(GIS_ROOT + '/api/json?tree=jobs[name,url,_class]')
    return [{'name': j['name'], 'path': path_of(j['url'])}
            for j in d.get('jobs') or [] if 'Folder' in (j.get('_class') or '')]


def job_info(jobpath):
    return api_json(jobpath.rstrip('/') + '/api/json?tree='
                    'nextBuildNumber,lastBuild[number,result,building,url],'
                    'property[parameterDefinitions[name,type,description,defaultParameterValue[value]]]')


def job_params(info):
    defs = []
    for prop in info.get('property') or []:
        for p in prop.get('parameterDefinitions') or []:
            defs.append({
                'name': p.get('name'),
                'type': p.get('type'),
                'desc': p.get('description') or '',
                'default': (p.get('defaultParameterValue') or {}).get('value'),
            })
    return defs


# ---------- 命令 ----------

def cmd_status():
    cfg = load_cfg()
    if not cfg.get('auth') and not os.environ.get('WPG_JENKINS_AUTH'):
        print(f'NOT_LOGGED_IN {base_url()}')
        return
    st, _, _ = http('GET', '/api/json', auth_str=auth(), timeout=20)
    if st == 200:
        print(f"LOGGED_IN {cfg.get('user', '?')} {base_url()}")
    else:
        print(f'NOT_LOGGED_IN {base_url()}')


def cmd_jobs(keyword, group=None):
    root = DEFAULT_ROOT
    if group:
        matches = [g for g in list_groups() if g['name'] == group or group.lower() in g['name'].lower()]
        if len(matches) != 1:
            print('GROUPS')
            for g in list_groups():
                print(f"{g['name']}\t{g['path']}")
            sys.exit(3)
        root = matches[0]['path']
    jobs = list_jobs(root, keyword)
    print(f'TOTAL {len(jobs)}')
    print('NAME\tLAST_BUILD\tRESULT\tTIME\tPATH')
    for j in jobs:
        ts = j.get('time')
        when = time.strftime('%Y-%m-%d %H:%M', time.localtime(ts / 1000)) if ts else '-'
        print(f"{j['name']}\t#{j.get('number') or '-'}\t{j.get('result') or '-'}\t{when}\t{j['path']}")


def cmd_groups():
    groups = list_groups()
    print(f'TOTAL {len(groups)}')
    for g in groups:
        print(f"{g['name']}\t{g['path']}")


def cmd_views():
    views = list_views()
    print(f'TOTAL {len(views)}')
    for v in views:
        print(f"{v['name']}\t{v['path']}")


def job_last(jobpath):
    try:
        d = api_json(jobpath.rstrip('/') + '/api/json?tree=lastBuild[number,result,building,timestamp]')
    except SystemExit:
        return {}
    return d.get('lastBuild') or {}


def cmd_find(keyword):
    found = global_search(keyword)
    print(f'TOTAL {len(found)}')
    print('NAME\tLAST_BUILD\tRESULT\tPATH')
    for j in found[:20]:
        lb = job_last(j['path'])
        result = 'BUILDING' if lb.get('building') else (lb.get('result') or '-')
        print(f"{j['name']}\t#{lb.get('number') or '-'}\t{result}\t{j['path']}")
    for j in found[20:]:
        print(f"{j['name']}\t-\t-\t{j['path']}")


def cmd_params(jobname):
    jp = resolve_job(jobname)
    info = job_info(jp)
    defs = job_params(info)
    print(f"JOB {jp}")
    print(f"NEXT_BUILD {info.get('nextBuildNumber')}")
    lb = info.get('lastBuild') or {}
    print(f"LAST_BUILD #{lb.get('number')} {lb.get('result') or ('BUILDING' if lb.get('building') else '-')} {lb.get('url', '')}")
    for p in defs:
        print(f"PARAM {p['name']}\t{p['type']}\tdefault={p['default']}\t{p['desc'][:120]}")
    # 按实际参数算出必须由用户提供哪些，不靠猜
    needs = []
    for p in defs:
        if 'branch' in p['name'].lower():
            needs.append(f"BRANCH\t{p['name']}\t{p['desc'][:60]}")
        elif is_version_param(p['name']):
            needs.append(f"VERSION\t{p['name']}\t{p['desc'][:60]}")
        elif p['default'] in (None, ''):
            needs.append(f"REQUIRED\t{p['name']}\t{p['desc'][:60]}")
    if not needs:
        print('NEEDS_INPUT none')
    else:
        print('NEEDS_INPUT')
        for n in needs:
            print(n)


def queue_build_number(queue_url, timeout):
    qid = queue_url.rstrip('/').split('/')[-1]
    deadline = time.time() + timeout
    while time.time() < deadline:
        d = api_json(f'/queue/item/{qid}/api/json?tree=executable[number],cancelled,why')
        if d.get('cancelled'):
            sys.exit(f"BUILD_CANCELLED {d.get('why') or ''}")
        ex = d.get('executable') or {}
        if ex.get('number'):
            return ex['number']
        time.sleep(3)
    sys.exit('QUEUE_TIMEOUT 排队超时')


def console_tail(jobpath, number, lines=40):
    st, text, _ = http('GET', f'{jobpath.rstrip("/")}/{number}/consoleText', auth_str=auth())
    if st != 200:
        return ''
    return '\n'.join(text.splitlines()[-lines:])


def is_version_param(name):
    """版本号类参数必须由用户明确给出，不用页面默认值。"""
    n = name.lower()
    return 'version' in n or 'tag' in n


def cmd_run(jobname, values, branch, timeout):
    jp = resolve_job(jobname)
    info = job_info(jp)
    defs = job_params(info)

    if branch:
        target = next((p for p in defs if 'branch' in p['name'].lower()), None)
        if not target:
            sys.exit('NO_BRANCH_PARAM 该流水线没有分支参数，请用 --param 指定参数')
        if 'GitParameter' in (target['type'] or ''):
            candidates = branch_values(jp, target['name'])
            if branch not in candidates:
                branch = 'origin/' + branch if f'origin/{branch}' in candidates else branch
            if branch not in candidates:
                print(f'BRANCH_NOT_FOUND {branch}')
                print('CANDIDATES')
                for v in candidates:
                    print(v)
                sys.exit(3)
        values[target['name']] = branch
    elif any('branch' in p['name'].lower() for p in defs):
        print('BRANCH_REQUIRED 请先确认要发哪个分支，再用 --branch 传入')
        sys.exit(3)

    params = {}
    missing = []
    for p in defs:
        if p['name'] in values:
            params[p['name']] = values[p['name']]
        elif is_version_param(p['name']):
            missing.append(p)
        elif p['default'] not in (None, ''):
            params[p['name']] = p['default']
        else:
            missing.append(p)
    if missing:
        print('MISSING_PARAMS')
        for p in missing:
            print(f"{p['name']}\t{p['type']}\t{p['desc'][:120]}")
        sys.exit(3)

    body = urllib.parse.urlencode(params).encode()
    headers_crumb = crumb_headers()
    st, text, hdrs = http('POST', jp.rstrip('/') + '/buildWithParameters',
                          body=body, ctype='application/x-www-form-urlencoded',
                          auth_str=auth(), extra=headers_crumb)
    if st not in (200, 201, 302):
        sys.exit(f'TRIGGER_FAILED HTTP {st}\n{text[:300]}')
    queue_url = hdrs.get('Location')
    if not queue_url:
        sys.exit('TRIGGER_FAILED 未拿到 Queue Location')
    print(f'QUEUED {queue_url}', flush=True)

    number = queue_build_number(queue_url, min(timeout, 300))
    print(f'STARTED #{number} {base_url()}{jp.rstrip("/")}/{number}/', flush=True)

    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        d = api_json(f'{jp.rstrip("/")}/{number}/api/json?tree=building,result,duration,url')
        state = 'BUILDING' if d.get('building') else (d.get('result') or 'UNKNOWN')
        if state != last:
            print(f'BUILD_STATE {state}', flush=True)
            last = state
        if not d.get('building'):
            if state == 'SUCCESS':
                print(f"BUILD_SUCCESS #{number} {jp.rstrip('/').split('/')[-1]} {round((d.get('duration') or 0) / 1000)}s {d.get('url')}")
                return
            print(f"BUILD_FAILED #{number} {state} {d.get('url')}")
            print('--- console tail ---')
            print(console_tail(jp, number))
            sys.exit(1)
        time.sleep(5)
    sys.exit(f'BUILD_TIMEOUT #{number} 超过 {timeout}s 仍在构建')


def branch_values(jp, param):
    path = (f"{jp.rstrip('/')}/descriptorByName/"
            'net.uaznia.lukanus.hudson.plugins.gitparameter.GitParameterDefinition/'
            f"fillValueItems?param={param}")
    d = api_json(path)
    return [v.get('value') for v in d.get('values') or []]


def cmd_branches(jobname):
    """列出 GitParameter 的可选分支。"""
    jp = resolve_job(jobname)
    defs = [p for p in job_params(job_info(jp)) if 'branch' in p['name'].lower()]
    if not defs:
        sys.exit('NO_BRANCH_PARAM 该流水线没有分支参数')
    values = branch_values(jp, defs[0]['name'])
    print(f'TOTAL {len(values)}')
    for v in values:
        print(v)


def cmd_stop(jobname, number):
    jp = resolve_job(jobname)
    if not number:
        number = (job_info(jp).get('lastBuild') or {}).get('number')
    if not number:
        sys.exit('没有构建记录')
    st, text, _ = http('POST', f'{jp.rstrip("/")}/{number}/stop', body=b'',
                       ctype='application/x-www-form-urlencoded', auth_str=auth(),
                       extra=crumb_headers())
    if st not in (200, 201, 302):
        sys.exit(f'STOP_FAILED HTTP {st}\n{text[:300]}')
    print(f'STOPPED #{number} {jp.rstrip("/").split("/")[-1]}')


def cmd_last(jobname):
    jp = resolve_job(jobname)
    d = job_info(jp).get('lastBuild') or {}
    print(f"JOB {jp}")
    print(f"LAST_BUILD #{d.get('number')} {d.get('result') or ('BUILDING' if d.get('building') else '-')} {d.get('url', '')}")


def cmd_log(jobname, number, tail):
    jp = resolve_job(jobname)
    if not number:
        lb = job_info(jp).get('lastBuild') or {}
        number = lb.get('number')
    if not number:
        sys.exit('没有构建记录')
    print(console_tail(jp, number, tail))


# ---------- 自检 ----------

def selftest():
    assert path_of('http://h:28080/view/GIS/job/dispatch-front/job/a/') == '/view/GIS/job/dispatch-front/job/a/'
    info = {'property': [{'parameterDefinitions': [
        {'name': 'BRANCH', 'type': 'PT_BRANCH', 'description': '分支',
         'defaultParameterValue': {'value': None}},
        {'name': 'VERSION', 'type': 'PT_TEXT', 'description': '版本号',
         'defaultParameterValue': {'value': '1.0.0'}},
    ]}]}
    defs = job_params(info)
    assert [p['name'] for p in defs] == ['BRANCH', 'VERSION']
    assert defs[1]['default'] == '1.0.0'
    targets = [p['name'] for p in defs if 'branch' in p['name'].lower()]
    assert targets == ['BRANCH']
    assert is_version_param('APP_VERSION') and is_version_param('IMAGE_TAG')
    assert not is_version_param('ENV')
    print('SELFTEST_OK')


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('status')
    sub.add_parser('login')
    sub.add_parser('selftest')
    p = sub.add_parser('jobs')
    p.add_argument('--keyword', default=None)
    p.add_argument('--group', default=None, help='分组名，默认 dispatch-front')
    sub.add_parser('groups')
    sub.add_parser('views')
    p = sub.add_parser('find')
    p.add_argument('--keyword', required=True)
    p = sub.add_parser('params')
    p.add_argument('--job', required=True)
    p = sub.add_parser('run')
    p.add_argument('--job', required=True)
    p.add_argument('--branch', default=None)
    p.add_argument('--param', action='append', default=[])
    p.add_argument('--timeout', type=int, default=3600)
    p = sub.add_parser('last')
    p.add_argument('--job', required=True)
    p = sub.add_parser('stop')
    p.add_argument('--job', required=True)
    p.add_argument('--number', type=int, default=None)
    p = sub.add_parser('branches')
    p.add_argument('--job', required=True)
    p = sub.add_parser('log')
    p.add_argument('--job', required=True)
    p.add_argument('--number', type=int, default=None)
    p.add_argument('--tail', type=int, default=60)
    args = ap.parse_args()

    if args.cmd == 'status':
        cmd_status()
    elif args.cmd == 'login':
        login()
    elif args.cmd == 'selftest':
        selftest()
    elif args.cmd == 'jobs':
        cmd_jobs(args.keyword, args.group)
    elif args.cmd == 'groups':
        cmd_groups()
    elif args.cmd == 'views':
        cmd_views()
    elif args.cmd == 'find':
        cmd_find(args.keyword)
    elif args.cmd == 'params':
        cmd_params(args.job)
    elif args.cmd == 'run':
        values = {}
        for kv in args.param:
            k, _, v = kv.partition('=')
            if not k:
                sys.exit(f'参数格式错误：{kv}（应为 KEY=VALUE）')
            values[k] = v
        cmd_run(args.job, values, args.branch, args.timeout)
    elif args.cmd == 'last':
        cmd_last(args.job)
    elif args.cmd == 'stop':
        cmd_stop(args.job, args.number)
    elif args.cmd == 'branches':
        cmd_branches(args.job)
    elif args.cmd == 'log':
        cmd_log(args.job, args.number, args.tail)


if __name__ == '__main__':
    main()
