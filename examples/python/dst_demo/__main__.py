"""Production composition: only the concrete SQLite adapter is imported."""

import argparse
import asyncio
import json

from .core import Submit
from .runtime import run_request
from .sqlite_store import SQLiteStore


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one write through the shared core")
    parser.add_argument("--db", required=True, help="SQLite database file")
    parser.add_argument("--operation", default="example-operation")
    parser.add_argument("--request", default="example-request")
    parser.add_argument("--key", default="note")
    parser.add_argument("--value", default="hello")
    parser.add_argument("--timeout-ms", type=int, default=1000)
    arguments = parser.parse_args()
    store = SQLiteStore(arguments.db)
    request = Submit(
        arguments.request,
        arguments.operation,
        arguments.key,
        arguments.value.encode("utf-8"),
        arguments.timeout_ms,
    )
    reply = asyncio.run(run_request(request, store.apply))
    print(json.dumps({"request": reply.request_id, "operation": reply.operation_id, "status": reply.status.value}))


if __name__ == "__main__":
    main()
