from application.store import teaching_transaction
from design.release import read_release
from session.readiness import check_readiness, fetch_current_issue
from session.roster import require_session
from workshop_data import Problem, identifier, positive_integer


def open_session(path, bench_url, session, release, issue):
    session = identifier(session, 'session')
    release = positive_integer(release, 'release')
    issue = positive_integer(issue, 'issue')
    with teaching_transaction(path, write=False) as db:
        if require_session(db, session)['state'] != 'pending':
            raise Problem(409, 'already_started', '只有待备料场次可开放')
        sheet = read_release(db, release)
        if sheet is None:
            raise Problem(404, 'release_missing', '没有此冻结作业')
    binding = check_readiness(session, sheet, issue, fetch_current_issue(bench_url, issue))
    with teaching_transaction(path) as db:
        if require_session(db, session)['state'] != 'pending':
            raise Problem(409, 'already_started', '只有待备料场次可开放')
        db.execute('''UPDATE sessions SET state = 'open', release_id = ?, issue_id = ?, fill_id = ?, brush = ?
                      WHERE id = ?''', (release, binding['issue'], binding['fill'], binding['brush'], session))
        return require_session(db, session)
