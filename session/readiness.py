from workshop_data import Problem
from workshop_http import peer_read


def fetch_current_issue(bench_url, issue):
    return peer_read(bench_url, '/issue', issue=issue)


def check_readiness(session, release, issue, current):
    if current is None or current.get('issue') != issue or current.get('session') != session:
        raise Problem(409, 'issue_mismatch', '领刷号须有效且属于本场')
    if current.get('glaze') != release['glaze']:
        raise Problem(409, 'glaze_mismatch', '实际装填釉种与冻结作业不符')
    return {'issue': current['issue'], 'fill': current['fill'], 'brush': current['brush']}
