import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from build_prod import build
from dst_demo.core import Outcome, Reply, Status, Submit, Write
from dst_demo.runtime import run_request
from dst_demo.sqlite_store import SQLiteStore
from model import ModelStore, World, seeded_run


class CoreSimulationTests(unittest.TestCase):
    def make_world(self) -> World:
        world = World()
        world.start(Submit("request-1", "operation-1", "note", b"hello", timeout_ms=10))
        return world

    def test_apply_is_separate_from_observation(self):
        world = self.make_world()
        world.apply()
        self.assertEqual(world.store.get("note"), b"hello")
        self.assertEqual(world.replies, [])
        world.complete()
        self.assertEqual([reply.status for reply in world.replies], [Status.SUCCESS])
        world.advance(10)
        world.deadline()
        self.assertEqual(len(world.replies), 1)

    def test_committed_write_then_timeout_then_late_completion(self):
        world = self.make_world()
        world.apply()
        world.advance(10)
        world.deadline()
        self.assertEqual([reply.status for reply in world.replies], [Status.UNKNOWN])
        self.assertEqual(world.store.get("note"), b"hello")
        world.complete()
        self.assertEqual([reply.status for reply in world.replies], [Status.UNKNOWN])

    def test_timeout_does_not_prevent_a_later_write(self):
        world = self.make_world()
        world.advance(10)
        world.deadline()
        self.assertIsNone(world.store.get("note"))
        self.assertEqual(world.replies[0].status, Status.UNKNOWN)
        world.apply()
        world.complete()
        self.assertEqual(world.store.get("note"), b"hello")
        self.assertEqual(len(world.replies), 1)

    def test_duplicate_and_stale_completions(self):
        world = self.make_world()
        world.stale_completion()
        self.assertEqual(world.replies, [])
        world.apply()
        world.complete()
        world.complete()
        world.stale_completion()
        self.assertEqual([reply.status for reply in world.replies], [Status.SUCCESS])

    def test_lost_acknowledgement_then_idempotent_retry(self):
        first = self.make_world()
        first.apply()
        first.unknown()
        self.assertEqual(first.replies[0].status, Status.UNKNOWN)
        retry = World(first.store)
        retry.start(Submit("request-2", "operation-1", "note", b"hello"))
        retry.apply()
        retry.complete()
        self.assertEqual(retry.replies[0].status, Status.SUCCESS)
        self.assertEqual(len(retry.store.operations), 1)

    def test_model_rejects_impossible_delivery_and_early_deadline(self):
        world = self.make_world()
        with self.assertRaises(ValueError):
            world.complete()
        with self.assertRaises(ValueError):
            world.deadline()
        with self.assertRaises(ValueError):
            world.advance(-1)

    def test_oracle_rejects_canned_success_without_storage(self):
        world = self.make_world()
        world.replies.append(Reply("request-1", "operation-1", Status.SUCCESS))
        with self.assertRaisesRegex(AssertionError, "without a matching committed operation"):
            world.check()

    def test_oracle_rejects_duplicate_terminal_reply(self):
        world = self.make_world()
        world.apply()
        world.complete()
        world.replies.append(world.replies[0])
        with self.assertRaisesRegex(AssertionError, "multiple terminal replies"):
            world.check()

    def test_seeded_histories_replay_and_finish(self):
        observed = set()
        for seed in range(64):
            with self.subTest(seed=seed):
                first = seeded_run(seed)
                second = seeded_run(seed)
                self.assertEqual(first.trace, second.trace)
                self.assertEqual(len(first.replies), 1)
                observed.add(first.replies[0].status)
        self.assertEqual(observed, {Status.SUCCESS, Status.UNKNOWN})


class AdapterContractTests(unittest.TestCase):
    def test_model_and_sqlite_share_the_documented_store_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            stores = [ModelStore(), SQLiteStore(Path(directory) / "store.sqlite3")]
            for store in stores:
                with self.subTest(adapter=type(store).__name__):
                    first = Write("r1", "op1", "note", b"first")
                    second = Write("r2", "op2", "note", b"second")
                    conflict = Write("r3", "op1", "note", b"different")
                    self.assertIsNone(store.get("note"))
                    self.assertEqual(store.apply(first), Outcome.APPLIED)
                    self.assertEqual(store.apply(first), Outcome.APPLIED)
                    self.assertEqual(store.apply(second), Outcome.APPLIED)
                    # Retrying an older operation must not roll back a newer write.
                    self.assertEqual(store.apply(first), Outcome.APPLIED)
                    self.assertEqual(store.get("note"), b"second")
                    self.assertEqual(store.apply(conflict), Outcome.CONFLICT)
                    self.assertEqual(store.get("note"), b"second")
                    self.assertEqual(store.operation("op1"), ("note", b"first"))

    def test_sqlite_reopen_preserves_operation_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "store.sqlite3"
            write = Write("r1", "op1", "note", b"hello")
            self.assertEqual(SQLiteStore(path).apply(write), Outcome.APPLIED)
            reopened = SQLiteStore(path)
            self.assertEqual(reopened.operation("op1"), ("note", b"hello"))
            self.assertEqual(reopened.apply(write), Outcome.APPLIED)

    def test_production_runtime_uses_the_real_adapter(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "store.sqlite3")
            request = Submit("r1", "op1", "note", b"hello", timeout_ms=5000)
            reply = asyncio.run(run_request(request, store.apply))
            self.assertEqual(reply.status, Status.SUCCESS)
            self.assertEqual(store.operation("op1"), ("note", b"hello"))


class ProductionArtifactTests(unittest.TestCase):
    def test_production_imports_no_model_or_tests(self):
        command = (
            "import sys; import dst_demo.__main__; "
            "unexpected = [name for name in sys.modules "
            "if name == 'model' or name == 'tests' or name.startswith('tests.')]; "
            "print(unexpected); raise SystemExit(bool(unexpected))"
        )
        result = subprocess.run([sys.executable, "-c", command], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_export_excludes_simulator_and_runs(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "production.pyz"
            build(archive)
            with zipfile.ZipFile(archive) as package:
                files = {name for name in package.namelist() if not name.endswith("/")}
            self.assertEqual(files, {
                "__main__.py",
                "dst_demo/__init__.py",
                "dst_demo/__main__.py",
                "dst_demo/core.py",
                "dst_demo/runtime.py",
                "dst_demo/sqlite_store.py",
            })
            result = subprocess.run(
                [sys.executable, str(archive), "--db", str(Path(directory) / "packaged.sqlite3"), "--timeout-ms", "5000"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"], "success")


if __name__ == "__main__":
    unittest.main()
