import json
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request

from application.server import TeachingRequestHandler, build_teaching_server
from bench.server import BenchRequestHandler, build_bench_server
from workshop_data import read_sample
from workshop_http import open_local, path_with_query


def origin(server):
    return f'http://127.0.0.1:{server.server_port}'


def stop_server(server, thread):
    server.shutdown()
    thread.join()


@contextmanager
def running_workshop(directory, *, teaching_handler=TeachingRequestHandler, bench_handler=BenchRequestHandler):
    root = Path(directory)
    with ExitStack() as stack:
        teaching = stack.enter_context(build_teaching_server(root / 'teaching.sqlite3', 0, handler=teaching_handler))
        bench = stack.enter_context(build_bench_server(root / 'bench.sqlite3', 0, origin(teaching), handler=bench_handler))
        teaching.peer = origin(bench)
        for station in (teaching, bench):
            thread = Thread(target=station.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
            thread.start()
            stack.callback(stop_server, station, thread)
        yield origin(teaching), origin(bench)


def request(base, route, *, query=None, fields=None, page=False, form_body=False):
    endpoint = base + path_with_query(route if page else '/api' + route, **(query or {}))
    headers = {}
    body = None
    if fields is not None:
        if form_body or page:
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
            body = urlencode(fields).encode('ascii')
        else:
            headers['Content-Type'] = 'application/json'
            body = json.dumps(fields).encode('utf-8')
    try:
        response = open_local(Request(endpoint, data=body, headers=headers), timeout=12)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read().decode('utf-8')
        return response.status, raw if page else json.loads(raw)


def expect(response, status):
    actual, payload = response
    if actual != status:
        raise AssertionError(f'HTTP {actual}，预期 {status}，结果 {payload!r}')
    return payload


def main():
    sample = read_sample()
    job = sample['class']
    session, glaze = job['session'], job['glaze']
    brush, revision = sample['brush']['brush'], sample['panel']['revision']
    with TemporaryDirectory(prefix='pottery-demo-') as directory:
        with running_workshop(directory) as (teaching, bench):
            release_form = {'revision': revision, 'glaze': glaze, 'targets': ','.join(map(str, job['targets']))}
            release = expect(request(teaching, '/release', fields=release_form, form_body=True), 201)
            expect(request(teaching, '/session', fields={'session': session, 'desk': job['desk']}, page=True), 201)
            issue = expect(request(bench, '/load', fields={'session': session, 'glaze': glaze, 'brush': brush},
                                   form_body=True), 201)
            expect(request(teaching, '/open', fields={'session': session, 'release': release['release'], 'issue': issue['issue']},
                           page=True), 200)
            workbench = expect(request(teaching, '/workbench', query={'session': session}, page=True), 200)
            if '目标格 1, 2' not in workbench or '红釉' not in workbench:
                raise AssertionError(workbench)
            for operation, cell in (('A2', 2), ('A1', 1)):
                expect(request(teaching, '/apply', fields={'session': session, 'cell': cell,
                                                         'brush': brush, 'operation': operation}, page=True), 200)
            receipt = expect(request(teaching, '/receipt', query={'session': session, 'operation': 'A2'}), 200)
            if (receipt['sequence'], receipt['cell']) != (1, 2):
                raise AssertionError(receipt)
            review = expect(request(teaching, '/review', query={'session': session}), 200)
            book = expect(request(teaching, '/finish', fields={'session': session, 'notes': job['notes']}, form_body=True), 201)
            expect(request(bench, '/clean', fields={'session': session, 'brush': brush}, page=True), 201)
        with running_workshop(directory) as (teaching, bench):
            recovered = expect(request(teaching, '/book', query={'book': book['book']}), 200)
            returned_brush = expect(request(bench, '/brush', query={'brush': brush}), 200)
        expected = {'targets': [1, 2], 'covered': [1, 2], 'missing': [], 'coverage': 2, 'stroke_cells': [2, 1]}
        actual = {'targets': review['release']['targets'], 'covered': review['covered'], 'missing': review['missing'],
                  'coverage': review['coverage'], 'stroke_cells': [stroke['cell'] for stroke in review['strokes']]}
        downstream_expected = {'same_book': True, 'operations': ['A2', 'A1'], 'brush_state': 'clean'}
        downstream_actual = {'same_book': recovered == book, 'operations': [stroke['operation'] for stroke in recovered['strokes']],
                             'brush_state': returned_brush['state']}
        if actual != expected or downstream_actual != downstream_expected:
            raise AssertionError((actual, downstream_actual))
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'V8', 'input': {'revision': revision, 'selected': job['targets'], 'strokes': [['A2', 2], ['A1', 1]]},
            'expected': expected, 'actual': actual, 'downstream_expected': downstream_expected,
            'downstream_actual': downstream_actual,
            'code_paths': ['design/targets.py', 'application/strokes.py', 'application/order.py',
                           'review/coverage.py', 'review/eligibility.py', 'review/book.py', 'bench/cleanup.py'],
            'oracle': '手算原稿顺序下覆盖格是 1、2，各一格。台上先涂 2 后涂 1，所以册内 A2 在 A1 前。'
        }, ensure_ascii=False))


if __name__ == '__main__':
    main()
