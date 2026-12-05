from html import escape

from design.release import read_release
from session.roster import require_session
from application.wet import wet_status
from workshop_http import detail, form, link


STATE_LABELS = {'pending': '待备料', 'open': '开放试涂', 'closed': '已关闭'}


def build_workbench_view(db, session):
    station = require_session(db, session)
    release = read_release(db, station['release']) if station['release'] is not None else None
    wet = wet_status(db, session) if station['wet_cell'] is not None else None
    return {'session': station, 'release': release, 'wet': wet}


def render_workbench(view):
    station, release, wet = view['session'], view['release'], view['wet']
    session = station['session']
    heading = (f'<section><h2>试涂场 {escape(session)}</h2>'
               f'<p>{escape(station["desk"])} · {STATE_LABELS[station["state"]]}</p>')
    if release is None:
        return heading + '<p>完成装填、领刷及开场后可查看任务。</p></section>'
    grid = ', '.join(str(cell) for cell in release['targets'])
    brush = station['brush']
    summary = (f'<p>修订 {escape(release["revision"])} · 目标格 {grid}</p>'
               f'<p>{escape(release["glaze_label"])} · 刷具 {escape(brush)}</p>')
    if wet is not None:
        summary += (f'<p>湿印格 {wet["wet_cell"]} · 底涂请用原实涂入口办理，取同一份随片依据</p>'
                    f'<p>{link("/wet-station", "查看本场湿印工地", session=session)}</p>')
    summary += f'<p>{link("/review", "打开本场讲评", session=session)}</p></section>'
    actions = ''
    if station['state'] == 'open':
        default_cell = wet['wet_cell'] if wet is not None else release['targets'][0]
        actions = form('确认实涂或复领原执', '/apply',
                       (('cell', '试格', default_cell), ('brush', '刷具', brush), ('operation', '操作号', '')),
                       hidden={'session': session})
    actions += form('按原号查执', '/receipt', (('operation', '操作号', ''),),
                    hidden={'session': session}, method='get')
    return heading + summary + actions


def render_wet_station(status):
    body = detail('本场湿印工地', status)
    body += ('<section><h2>随片依据</h2><p>底涂后用原实涂入口的办理结果或按原号查执，'
             '复制 slip 字符串到备料台查看现场资格。</p></section>')
    return body
