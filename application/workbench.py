from html import escape

from design.release import read_release
from session.roster import require_session
from workshop_http import form, link


STATE_LABELS = {'pending': '待备料', 'open': '开放试涂', 'closed': '已关闭'}


def build_workbench_view(db, session):
    station = require_session(db, session)
    release = read_release(db, station['release']) if station['release'] is not None else None
    return {'session': station, 'release': release}


def render_workbench(view):
    station, release = view['session'], view['release']
    session = station['session']
    heading = (f'<section><h2>试涂场 {escape(session)}</h2>'
               f'<p>{escape(station["desk"])} · {STATE_LABELS[station["state"]]}</p>')
    if release is None:
        return heading + '<p>完成装填、领刷及开场后可查看任务。</p></section>'
    grid = ', '.join(str(cell) for cell in release['targets'])
    brush = station['brush']
    summary = (f'<p>修订 {escape(release["revision"])} · 目标格 {grid}</p>'
               f'<p>{escape(release["glaze_label"])} · 刷具 {escape(brush)}</p>'
               f'<p>{link("/review", "打开本场讲评", session=session)}</p></section>')
    actions = ''
    if station['state'] == 'open':
        actions = form('确认实涂或复领原执', '/apply',
                       (('cell', '试格', release['targets'][0]), ('brush', '刷具', brush), ('operation', '操作号', '')),
                       hidden={'session': session})
    actions += form('按原号查执', '/receipt', (('operation', '操作号', ''),),
                    hidden={'session': session}, method='get')
    return heading + summary + actions
