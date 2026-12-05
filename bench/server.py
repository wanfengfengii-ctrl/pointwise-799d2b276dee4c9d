import argparse

from bench.brushes import read_brush
from bench.cleanup import read_cleaning_record, return_and_clean
from bench.issue import read_current_issue
from bench.loading import load_and_issue, read_fill
from bench.store import bench_transaction, initialize_bench_store
from bench.wet import inspect as inspect_wet, press as press_wet, read_press, read_presses
from workshop_data import Problem, identifier, positive_integer
from workshop_http import WorkshopHandler, bind_server, detail, form, form_integer, link
import wetprint_clock


class BenchRequestHandler(WorkshopHandler):
    station_title = '南桥陶艺工坊 · 备料清洗台'

    def home(self):
        body = (
            '<section><h2>单色备料和归还</h2><p>按场务给出的场次号领刷。'
            '讲评册签存后，凭原场次号归还并清洗。湿印依据可在此查看现场资格并实压。</p>'
            f'<p>{link(self.server.peer, "打开试涂讲评台")}</p></section>'
            + form('装填并领刷', '/load', (('brush', '刷具号', 'P'), ('session', '场次号', 'S1'), ('glaze', '实际装填釉种号', 'red')))
            + form('确认归还清洗', '/clean', (('brush', '刷具号', 'P'), ('session', '已关闭场次号', 'S1')))
            + form('查看湿印现场资格', '/wet-press', (('slip', '随片依据', ''),), method='get')
            + form('确认实压', '/wet-press', (('slip', '随片依据', ''), ('operation', '实压操作号', 'W1')))
            + form('按原号查实压原执', '/wet-press-receipt', (('session', '场次号', 'S1'), ('operation', '实压操作号', '')), method='get')
            + form('查湿印实压列表', '/wet-press-list', (('session', '场次号', 'S1'),), method='get')
            + form('查刷具', '/brush', (('brush', '刷具号', 'P'),), method='get')
            + form('查当前领用', '/issue', (('issue', '领刷号', ''),), method='get')
            + form('查清洗记录', '/cleaning', (('cleaning', '清洗号', ''),), method='get')
        )
        return 200, {'workstation': 'bench', 'actions': ['load', 'clean', 'brush', 'issue', 'fill', 'cleaning',
                                                        'wet-press', 'wet-press-receipt']}, body

    def dispatch(self, method, route, fields):
        db_path = self.server.db_path
        if method == 'GET' and route == '/':
            return self.home()
        if route == '/clock':
            return self.read_clock()
        if method == 'POST' and route == '/load':
            result = load_and_issue(db_path, fields.get('brush'), fields.get('session'), fields.get('glaze'))
            handoff = link(self.server.peer + '/', '带领刷号去试涂讲评台开场')
            return 201, result, detail('装填与领用已记录', result, (handoff,))
        if method == 'POST' and route == '/clean':
            result = return_and_clean(db_path, self.server.peer, fields.get('brush'), fields.get('session'))
            return 201, result, detail('已归还清洗', result, (link('/brush', '查询清洁刷具', brush=result['brush']),))
        if route == '/wet-press':
            if method == 'GET':
                result = inspect_wet(db_path, fields.get('slip'))
                return 200, result, self.wet_page(result)
            result = press_wet(db_path, fields.get('slip'), fields.get('operation'), self.server.peer)
            return 201, result, self.wet_receipt_page(result)
        if method == 'GET' and route == '/wet-press-receipt':
            result = read_press(db_path, fields.get('session'), fields.get('operation'))
            return 200, result, self.wet_receipt_page(result)
        if method == 'GET' and route == '/wet-press-list':
            result = read_presses(db_path, identifier(fields.get('session'), 'session'))
            return 200, result, detail('本场湿印实压原执', result)
        readers = {'/brush': ('brush', read_brush), '/issue': ('issue', read_current_issue),
                   '/fill': ('fill', read_fill), '/cleaning': ('cleaning', read_cleaning_record)}
        if method == 'GET' and route in readers:
            key, read = readers[route]
            raw = fields.get(key)
            value = identifier(raw, key) if key == 'brush' else positive_integer(form_integer(raw), key)
            with bench_transaction(db_path, write=False) as db:
                result = read(db, value)
            if result is None:
                raise Problem(404, f'{key}_missing', '没有此记录或领用已归还')
            return 200, result, detail('备料台记录', result)
        raise Problem(404, 'route_missing', '没有此备料台入口')

    def read_clock(self):
        result = {'devices': list(sorted(wetprint_clock.read_devices('bench').values(),
                                         key=lambda item: item['device']))}
        return 200, result, detail('本台现场仪器读数', result)

    @staticmethod
    def wet_page(result):
        state_labels = {'eligible': '可办', 'pending': '待证', 'out_of_window': '超窗', 'pressed': '已压'}
        label = state_labels.get(result['state'], result['state'])
        body = detail(f'湿印现场资格：{label}', result)
        if result['state'] in ('eligible', 'pending'):
            body += form('确认实压', '/wet-press', (('slip', '随片依据', result.get('slip', '')), ('operation', '实压操作号', 'W1')))
        return body

    @staticmethod
    def wet_receipt_page(result):
        return detail('湿印实压原执', result, (link('/wet-press-receipt', '按原号查实压原执',
                                                   session=result['session'], operation=result['operation']),))



def build_bench_server(path, port=8766, teaching_url='http://127.0.0.1:8765', *, handler=BenchRequestHandler):
    initialize_bench_store(path)
    return bind_server(handler, path, port, teaching_url)


def main(argv=None):
    parser = argparse.ArgumentParser(description='启动环回备料清洗台')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8766)
    parser.add_argument('--teaching-url', default='http://127.0.0.1:8765')
    options = parser.parse_args(argv)
    with build_bench_server(options.db, options.port, options.teaching_url) as server:
        print(f'备料清洗台 http://127.0.0.1:{server.server_port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
