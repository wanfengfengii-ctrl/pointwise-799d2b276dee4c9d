from contextlib import closing

from workshop_data import connect_store, install_schema, read_sample, transaction


def connect_bench_store(path):
    return connect_store(path)


def bench_transaction(path, *, write=True):
    return transaction(connect_bench_store(path), write=write)


def initialize_bench_store(path):
    from bench.brushes import BRUSH_SCHEMA, seed_sample_brush
    from bench.cleanup import CLEAN_SCHEMA
    from bench.issue import ISSUE_SCHEMA
    from bench.loading import LOADING_SCHEMA
    from bench.wet import WET_PRESS_SCHEMA

    sample = read_sample()
    with closing(connect_bench_store(path)) as db:
        install_schema(db, (BRUSH_SCHEMA, LOADING_SCHEMA, ISSUE_SCHEMA, CLEAN_SCHEMA, WET_PRESS_SCHEMA))
    with bench_transaction(path) as db:
        seed_sample_brush(db, sample['brush'])
