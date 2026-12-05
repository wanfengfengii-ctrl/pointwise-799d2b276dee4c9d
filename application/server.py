import argparse

from application.receipts import find_receipt
from application.store import initialize_teaching_store, teaching_transaction
from application.strokes import apply_any
from application.wet import apply_wet_coat, read_receipt_with_slip, wet_status
from application.workbench import build_workbench_view, render_workbench
from design.glazes import list_glazes, register_glaze
from design.panels import read_revision, register_revision
from design.release import read_release, release_sheet
from review.eligibility import finish_session, review_status
from review.lookup import lookup_book, render_book
from session.opening import open_session
from session.roster import read_session, read_session_state, register_session
from workshop_data import Problem, identifier, positive_integer
from workshop_http import WorkshopHandler, bind_server, detail, form, form_integer, form_integer_list, link


class TeachingRequestHandler(WorkshopHandler):
    station_title = '南桥陶艺工坊 · 试涂讲评台'

    def home(self):
        guidance = ('<section><h2>单色试片</h2><p>先冻结试格并登记场次。'
                    '到备料台装填领刷后，用拿到的领刷号开放试涂。</p>'
                    f'<p>{link(self.server.peer, "打开备料清洗台")} · {link("/glazes", "查看釉种")}</p></section>')
        preparation = (
            form('登记或更新釉种名称', '/glazes', (('glaze', '釉种号', ''), ('label', '显示名称', '')))
            + form('登记新稿修订', '/revision', (('panel', '底稿号', 'Tile-A'), ('revision', '新修订号', 'D2'),
                                              ('title', '稿名', ''), ('cells', '稿格，以逗号分隔', '1,2,3'),
                                              ('eligible', '可试格，以逗号分隔', '1,2,3')))
            + form('查修订', '/revision', (('revision', '修订号', 'D1'),), method='get')
            + form('冻结作业', '/release', (('revision', '修订号', 'D1'), ('glaze', '釉种号', 'red'),
                                           ('targets', '目标格，以逗号分隔', '1,2')))
            + form('登记场次', '/session', (('session', '场次号', 'S1'), ('desk', '桌位', '南窗一桌')))
            + form('开放试涂', '/open', (('session', '场次号', 'S1'), ('release', '作业号', ''),
                                        ('issue', '领刷号', ''), ('wet_cell', '可选湿印格', '')))
        )
        lookups = (form('打开试涂页', '/workbench', (('session', '场次号', 'S1'),), method='get')
                   + form('核对讲评', '/review', (('session', '场次号', 'S1'),), method='get')
                   + form('查领讲评册', '/book', (('book', '原册号', ''),), method='get'))
        return 200, {'workstation': 'teaching'}, guidance + preparation + lookups

    def dispatch(self, method, route, fields):
        if method == 'GET':
            return self.read_action(route, fields)
        return self.write_action(route, fields)

    def read_action(self, route, fields):
        path = self.server.db_path
        if route == '/':
            return self.home()
        if route == '/review':
            result = review_status(path, fields.get('session'), self.server.peer)
            if result['state'] == 'closed':
                return 200, result, render_book(result)
            body = detail('现场讲评', result)
            body += form('关闭并签册', '/finish', (('notes', '讲评说明', ''),), hidden={'session': result['session']})
            return 200, result, body
        with teaching_transaction(path, write=False) as db:
            if route == '/glazes':
                result = {'glazes': list_glazes(db)}
            elif route == '/revision':
                result = read_revision(db, identifier(fields.get('revision'), 'revision'))
            elif route == '/release':
                result = read_release(db, positive_integer(form_integer(fields.get('release')), 'release'))
            elif route == '/session':
                result = read_session(db, identifier(fields.get('session'), 'session'))
            elif route == '/session-state':
                result = read_session_state(db, identifier(fields.get('session'), 'session'))
            elif route == '/workbench':
                result = build_workbench_view(db, identifier(fields.get('session'), 'session'))
                return 200, result, render_workbench(result)
            elif route == '/wet-station':
                result = wet_status(db, identifier(fields.get('session'), 'session'))
                if result is None:
                    raise Problem(404, 'wet_missing', '本场没有选定湿印格')
                return 200, result, detail('本场湿印工地', result)
            elif route == '/receipt':
                result = read_receipt_with_slip(db, identifier(fields.get('session'), 'session'),
                                                 identifier(fields.get('operation'), 'operation'))
                if result is None:
                    raise Problem(404, 'receipt_missing', '该场次没有此操作号的原执')
                return 200, result, self.receipt_page(result)
            elif route == '/book':
                result = lookup_book(db, form_integer(fields.get('book')))
                return 200, result, render_book(result)
            else:
                raise Problem(404, 'route_missing', '没有此试涂讲评台入口')
        if result is None:
            raise Problem(404, 'record_missing', '没有此记录')
        return 200, result, detail('试涂台记录', result)

    def write_action(self, route, fields):
        path = self.server.db_path
        session = fields.get('session')
        if route == '/open':
            result = open_session(path, self.server.peer, session,
                                  self.input_integer(fields.get('release')), self.input_integer(fields.get('issue')),
                                  self.input_integer(fields.get('wet_cell')))
            jump = link('/workbench', '进入本场试涂', session=session)
            return 200, result, detail('场次已开放', result, (jump,))
        if route == '/apply':
            result = apply_any(path, session, self.input_integer(fields.get('cell')),
                               fields.get('brush'), fields.get('operation'))
            return 200, result, self.receipt_page(result)
        if route == '/finish':
            result = finish_session(path, session, fields.get('notes', ''), self.server.peer)
            next_links = (link('/book', '按原册号查领', book=result['book']), link(self.server.peer, '到备料台归还清洗'))
            return 201, result, detail('已签存讲评册', {'book': result['book']}, next_links) + render_book(result)
        if route == '/press-check':
            from review.eligibility import store_press_check
            result = store_press_check(path, fields)
            return 200, result, detail('已记录实压核对', result)
        if route not in ('/glazes', '/revision', '/release', '/session'):
            raise Problem(404, 'route_missing', '没有此试涂讲评台入口')
        with teaching_transaction(path) as db:
            if route == '/glazes':
                result = register_glaze(db, fields.get('glaze'), fields.get('label'))
            elif route == '/revision':
                result = register_revision(db, fields.get('panel'), fields.get('revision'), fields.get('title'),
                                           self.input_list(fields.get('cells')), self.input_list(fields.get('eligible')))
            elif route == '/release':
                result = release_sheet(db, fields.get('revision'), fields.get('glaze'), self.input_list(fields.get('targets')))
            else:
                result = register_session(db, session, fields.get('desk'))
        return 201, result, detail('教学准备已登记', result)

    def input_integer(self, value):
        return form_integer(value) if self.headers.get_content_type() == 'application/x-www-form-urlencoded' else value

    def input_list(self, value):
        return form_integer_list(value) if self.headers.get_content_type() == 'application/x-www-form-urlencoded' else value

    @staticmethod
    def receipt_page(receipt):
        session = receipt['session']
        links = (link('/workbench', '回试涂页', session=session), link('/review', '核对讲评', session=session),
                 link('/receipt', '按原号查执', session=session, operation=receipt['operation']))
        if receipt.get('slip'):
            links = links + (link('/wet-station', '查看本场湿印工地', session=session),)
        return detail('实涂原执', receipt, links)


def build_teaching_server(path, port=8765, bench_url='http://127.0.0.1:8766', *, handler=TeachingRequestHandler):
    initialize_teaching_store(path)
    return bind_server(handler, path, port, bench_url)


def main(argv=None):
    parser = argparse.ArgumentParser(description='启动环回试涂讲评台')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--bench-url', default='http://127.0.0.1:8766')
    options = parser.parse_args(argv)
    with build_teaching_server(options.db, options.port, options.bench_url) as server:
        print(f'试涂讲评台 http://127.0.0.1:{server.server_port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
