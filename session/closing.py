from session.roster import require_session
from workshop_data import Problem


def close_session(db, session):
    if require_session(db, session)['state'] != 'open':
        raise Problem(409, 'session_not_open', '只有开放场次可关闭受理')
    db.execute("UPDATE sessions SET state = 'closed' WHERE id = ?", (session,))
