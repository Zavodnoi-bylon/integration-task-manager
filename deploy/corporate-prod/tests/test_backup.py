from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location("backup", Path(__file__).parents[1] / "backup.py")
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name, value in {"STATE": self.root / "state", "STAGING": self.root / "staging"}.items():
            patcher = patch.object(backup, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.subject = backup.Backup()
        self.subject.work.mkdir(parents=True)
        self.addCleanup(self.subject.lock.close)
        self.addCleanup(self.subject.log.close)
        self.addCleanup(self.subject.db.close)

    def artifact(self):
        path = self.subject.work / "test.dump"
        path.write_bytes(b"example backup contents")
        return path

    def transfer(self, path, returned, exit_code=0):
        process = SimpleNamespace(stdout=io.BytesIO(returned), wait=lambda: exit_code)
        with patch.object(self.subject, "command"), patch.object(backup.subprocess, "Popen", return_value=process), redirect_stdout(io.StringIO()):
            return self.subject.upload(path, "unit-test/test.dump")

    def test_verified_readback_records_digest_and_releases_only_own_staging_file(self):
        path = self.artifact()
        content = path.read_bytes()
        item = self.transfer(path, content)
        self.assertEqual(item["sha256"], hashlib.sha256(content).hexdigest())
        self.assertEqual(item["size_bytes"], len(content))
        self.assertFalse(path.exists())
        self.assertEqual(len(self.subject.files), 1)

    def test_truncated_readback_preserves_recovery_artifact_and_no_success_record(self):
        path = self.artifact()
        with self.assertRaisesRegex(RuntimeError, "read-back mismatch"):
            self.transfer(path, b"truncated")
        self.assertTrue(path.exists())
        self.assertEqual(self.subject.files, [])

    def test_failed_transport_is_not_accepted_even_when_bytes_match(self):
        path = self.artifact()
        with self.assertRaisesRegex(RuntimeError, "read-back mismatch"):
            self.transfer(path, path.read_bytes(), exit_code=1)
        self.assertTrue(path.exists())
        self.assertEqual(self.subject.files, [])

    def test_sqlite_backup_keeps_committed_wal_data(self):
        source = self.root / "live"
        source.mkdir()
        database = source / "state.sqlite3"
        with sqlite3.connect(database) as live:
            live.execute("PRAGMA journal_mode=WAL")
            live.execute("CREATE TABLE deliveries (id INTEGER PRIMARY KEY)")
            live.execute("INSERT INTO deliveries VALUES (42)")
            live.commit()
            with patch.object(backup, "SQLITE_ROOTS", [source]):
                folder = self.subject.snapshot_sqlite()
            with sqlite3.connect(folder / database.relative_to("/")) as restored:
                self.assertEqual(restored.execute("SELECT id FROM deliveries").fetchall(), [(42,)])
            self.assertIn(str(database).lstrip("/") + "-wal", self.subject.sqlite_excludes)

    def test_session_files_are_not_opened_as_sqlite(self):
        source = self.root / "sessions"
        source.mkdir()
        session = source / "user.session"
        session.write_bytes(b"opaque dummy session")
        with patch.object(backup, "SQLITE_ROOTS", [source]), patch.object(backup.sqlite3, "connect", wraps=sqlite3.connect) as connect:
            folder = self.subject.snapshot_sqlite()
        connect.assert_not_called()
        self.assertEqual(list(folder.rglob("*.session")), [])
        self.assertEqual(session.read_bytes(), b"opaque dummy session")

    def test_insecure_config_fails_before_upload_and_records_failure(self):
        config = self.root / "rclone.conf"
        config.write_text("unit test config")
        config.chmod(0o644)
        with patch.object(backup, "CONFIG", config), patch.object(self.subject, "produce") as produce, redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "non-private S3"):
                self.subject.run()
        produce.assert_not_called()
        self.assertEqual(self.subject.db.execute("SELECT status FROM runs").fetchone()[0], "failed")
        self.assertFalse((self.subject.work / "READY").exists())

    def fake_image_upload(self, storage):
        def produce(name, args, validator=None, remote=None):
            self.assertNotIn(remote, storage, "Existing image objects must never be overwritten")
            item = {"name": name, "remote": remote, "size_bytes": 42,
                    "sha256": "example-hash", "readback_verified_at": "example-time"}
            storage[remote] = dict(item)
            return item
        return produce

    def test_lost_image_cache_preserves_previously_referenced_objects(self):
        images = [{"Id": "sha256:example", "RepoTags": ["example:latest"]}]
        storage = {}
        with patch.object(self.subject, "produce", side_effect=self.fake_image_upload(storage)):
            self.subject.image_bundle(images)
            previous = dict(storage)
            self.subject.db.execute("DELETE FROM image_sets")
            self.subject.db.commit()
            self.subject.run_id = "second-run"
            self.subject.image_bundle(images)
        self.assertEqual(len(storage), 2)
        self.assertTrue(all(storage[key] == value for key, value in previous.items()))

    def test_verified_image_cache_reuses_its_exact_remote(self):
        images = [{"Id": "sha256:example", "RepoTags": ["example:latest"]}]
        storage = {}
        with patch.object(self.subject, "produce", side_effect=self.fake_image_upload(storage)) as produce:
            self.subject.image_bundle(images)
            remote = next(iter(storage))
            with patch.object(self.subject, "capture", return_value=b'{"Size":42}') as capture:
                self.subject.image_bundle(images)
            self.assertEqual(produce.call_count, 1)
            self.assertIn(backup.REMOTE + remote, capture.call_args.args[0])
        self.assertEqual(self.subject.files[-1]["remote"], remote)
        self.assertTrue(self.subject.files[-1]["reused"])

    def test_changed_cached_image_object_is_not_claimed_as_valid(self):
        images = [{"Id": "sha256:example", "RepoTags": ["example:latest"]}]
        with patch.object(self.subject, "produce", side_effect=self.fake_image_upload({})):
            self.subject.image_bundle(images)
        with patch.object(self.subject, "capture", return_value=b'{"Size":41}'):
            with self.assertRaisesRegex(RuntimeError, "bundle size changed"):
                self.subject.image_bundle(images)
        self.assertEqual(self.subject.files, [])


if __name__ == "__main__":
    unittest.main()
