import json
import re
import sqlite3
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from workshop_data import Problem


STYLE = '''
:root { color-scheme: light; font-family: system-ui, sans-serif; color: #2f2520; background: #f8f2e9; }
body { margin: 2rem auto; max-width: 56rem; padding: 0 1rem; }
main { display: grid; gap: 1rem; }
section, form, pre { background: #fffdf9; border: 1px solid #dccbbc; border-radius: .55rem; padding: 1rem; }
form { display: grid; gap: .65rem; margin: .5rem 0; }
label { display: grid; gap: .25rem; }
input, button { font: inherit; padding: .45rem; }
button { width: fit-content; background: #7b3828; color: white; border: 0; border-radius: .25rem; }
a { color: #723323; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; }
li { margin-bottom: .3rem; }
'''


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def local_origin(value):
    parsed = urlsplit(value)
    port = parsed.port
    if (parsed.scheme != 'http' or port is None or not 0 < port < 65536
            or parsed.netloc != f'127.0.0.1:{port}' or parsed.path not in ('', '/')
            or parsed.query or parsed.fragment):
        raise ValueError('工作台地址须为 http://127.0.0.1:端口')
    return f'http://127.0.0.1:{port}'


def open_local(request, *, timeout=5):
    return build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=timeout)


def peer_read(origin, route, **parameters):
    endpoint = local_origin(origin) + '/api' + route + '?' + urlencode(parameters)
    try:
        with open_local(Request(endpoint, headers={'Accept': 'application/json'})) as response:
            value = json.load(response)
            if isinstance(value, dict):
                return value
    except HTTPError as error:
        with error:
            if error.code == 404:
                return None
    except (URLError, OSError, ValueError):
        pass
    raise Problem(503, 'peer_unavailable', '另一工作台暂不可查证，请稍后重试')


def bind_server(handler, path, port, peer):
    peer = local_origin(peer)
    server = ThreadingHTTPServer(('127.0.0.1', port), handler)
    server.db_path = path
    server.peer = peer
    return server


def path_with_query(path, **fields):
    return path + ('?' + urlencode(fields) if fields else '')


def link(path, title, **fields):
    return f'<a href="{escape(path_with_query(path, **fields), quote=True)}">{escape(title)}</a>'


def form(title, action, fields=(), *, hidden=None, method='post'):
    inputs = []
    for name, value in (hidden or {}).items():
        inputs.append(f'<input type="hidden" name="{escape(name)}" value="{escape(str(value))}">')
    for name, caption, value in fields:
        inputs.append(f'<label>{escape(caption)}<input name="{escape(name)}" value="{escape(str(value))}"></label>')
    return (f'<form method="{method}" action="{escape(action)}">'
            + ''.join(inputs) + f'<button type="submit">{escape(title)}</button></form>')


def detail(title, data, links=()):
    body = escape(json.dumps(data, ensure_ascii=False, indent=2))
    navigation = ' · '.join(links)
    return f'<section><h2>{escape(title)}</h2><pre>{body}</pre><p>{navigation}</p></section>'


def form_integer(value):
    if isinstance(value, str) and re.fullmatch(r'[+-]?[0-9]{1,19}', value.strip()):
        return int(value)
    return value


def form_integer_list(value):
    if not isinstance(value, str):
        return value
    if not value.strip():
        return []
    return [form_integer(piece) for piece in value.split(',')]


def pairs(text):
    values = parse_qs(text, keep_blank_values=True, max_num_fields=32, errors='strict')
    if any(len(items) != 1 for items in values.values()):
        raise Problem(400, 'duplicate_field', '同一表单字段只能提交一次')
    return {key: items[0] for key, items in values.items()}


class WorkshopHandler(BaseHTTPRequestHandler):
    station_title = '南桥陶艺工坊'

    def log_message(self, format, *args):
        pass

    def do_GET(self):
        self.serve_action('GET')

    def do_POST(self):
        self.serve_action('POST')

    def serve_action(self, method):
        self.is_api = self.path.startswith('/api/')
        try:
            location = urlsplit(self.path)
            route = location.path[4:] if self.is_api else location.path
            fields = self.read_body() if method == 'POST' else pairs(location.query)
            status, result, body = self.dispatch(method, route, fields)
        except Problem as error:
            status, result, body = error.status, error.payload, None
        except sqlite3.Error:
            status, result, body = 500, {'error': 'storage_failure', 'message': '工作台未能完成本次数据库办理'}, None
        except (UnicodeError, ValueError):
            status, result, body = 400, {'error': 'invalid_request', 'message': '请求内容格式有误'}, None
        self.reply(status, result, body)

    def read_body(self):
        raw_length = self.headers.get('Content-Length')
        if raw_length is None or not re.fullmatch(r'[0-9]{1,9}', raw_length):
            raise Problem(400, 'invalid_length', '请求须提供有效的内容长度')
        length = int(raw_length)
        if length > 65536:
            raise Problem(413, 'large_request', '本次表单超过最大长度')
        content_type = self.headers.get_content_type()
        if content_type not in ('application/json', 'application/x-www-form-urlencoded'):
            raise Problem(415, 'unsupported_content', '请提交 JSON 或普通网页表单')
        raw = self.rfile.read(length).decode('utf-8')
        if content_type == 'application/x-www-form-urlencoded':
            return pairs(raw)
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise Problem(400, 'invalid_json', '请提交 JSON 对象')
        return value

    def reply(self, status, result, body):
        if self.is_api:
            payload = json.dumps(result, ensure_ascii=False).encode('utf-8')
            content_type = 'application/json; charset=utf-8'
        else:
            title = escape(self.station_title)
            if body is None:
                body = detail(f'办理结果 · {status}', result)
            payload = (f'<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
                       f'<meta name="viewport" content="width=device-width, initial-scale=1">'
                       f'<title>{title}</title><style>{STYLE}</style><body>'
                       f'<header><h1>{title}</h1><p>{link("/", "工作台首页")}</p></header>'
                       f'<main>{body}</main></body></html>').encode('utf-8')
            content_type = 'text/html; charset=utf-8'
        try:
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
