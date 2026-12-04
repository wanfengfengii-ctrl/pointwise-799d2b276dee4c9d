import argparse
import signal
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from application.server import build_teaching_server
from bench.server import build_bench_server
from demo import origin, stop_server


def terminate(_signal, _frame):
    raise SystemExit(0)


def main(argv=None):
    parser = argparse.ArgumentParser(description="启动南桥陶艺工坊的两台工作站")
    parser.add_argument("--host", choices=("127.0.0.1",), default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--directory", type=Path, help="可选，使用已存在的数据目录")
    options = parser.parse_args(argv)
    signal.signal(signal.SIGTERM, terminate)
    with ExitStack() as stack:
        root = options.directory
        if root is None:
            root = Path(stack.enter_context(TemporaryDirectory(prefix="pottery-workshop-")))
        teaching = stack.enter_context(build_teaching_server(root / "teaching.sqlite3", options.port))
        bench = stack.enter_context(build_bench_server(root / "bench.sqlite3", 0, origin(teaching)))
        teaching.peer = origin(bench)
        worker = Thread(target=bench.serve_forever, daemon=True)
        worker.start()
        stack.callback(stop_server, bench, worker)
        print(f"试涂讲评台 {origin(teaching)}/，备料清洗台 {origin(bench)}/", flush=True)
        try:
            teaching.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
