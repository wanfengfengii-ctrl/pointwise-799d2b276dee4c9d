from contextlib import closing

from workshop_data import connect_store, install_schema, read_sample, transaction


def connect_teaching_store(path):
    return connect_store(path)


def teaching_transaction(path, *, write=True):
    return transaction(connect_teaching_store(path), write=write)


def initialize_teaching_store(path):
    from application.receipts import RECEIPT_SCHEMA
    from application.wet import WET_STATION_SCHEMA
    from design.glazes import GLAZE_SCHEMA, seed_sample_glazes
    from design.panels import PANEL_SCHEMA, seed_sample_revision
    from design.release import RELEASE_SCHEMA
    from review.book import BOOK_SCHEMA
    from review.eligibility import PRESS_SCHEMA
    from session.roster import SESSION_SCHEMA

    sample = read_sample()
    with closing(connect_teaching_store(path)) as db:
        install_schema(db, (PANEL_SCHEMA, GLAZE_SCHEMA, RELEASE_SCHEMA, SESSION_SCHEMA, RECEIPT_SCHEMA,
                            WET_STATION_SCHEMA, PRESS_SCHEMA, BOOK_SCHEMA))
    with teaching_transaction(path) as db:
        from session.roster import ensure_session_columns
        ensure_session_columns(db)
        seed_sample_revision(db, sample['panel'])
        seed_sample_glazes(db, sample['glazes'])
