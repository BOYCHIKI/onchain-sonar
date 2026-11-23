import gzip
import os
import shutil
import sqlite3
import tempfile
import time
import unittest

from sonar import ops
from sonar.app import App
from sonar.config import Config
from sonar.db import DB
from sonar.fixtures import FixtureTransport

NOW = 1_760_000_000


def file_app(tmp, **cfg):
    data = {"backup": {"dir": os.path.join(tmp, "bk"), **cfg.pop("backup", {})}, "telegram": {"bot_token": "T", "chat_id": "1", "lang": "en"}, **cfg}
    tr = FixtureTransport()
    app = App(Config(data=data), DB(os.path.join(tmp, "live.db")), transport=tr)
    return app, tr


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))

    def test_backup_is_a_valid_gzipped_copy_of_live_data(self):
        app, _ = file_app(self.tmp)
        app.db.kv_set("probe", {"x": 42})
        r = ops.run_backup(app, NOW)
        self.assertEqual(r["check"], "ok")
        self.assertTrue(r["path"].endswith(".db.gz"))
        raw = os.path.join(self.tmp, "restored.db")
        with gzip.open(r["path"], "rb") as g, open(raw, "wb") as f:
            shutil.copyfileobj(g, f)
        c = sqlite3.connect(raw)
        self.assertEqual(c.execute("SELECT value FROM kv WHERE key='probe'").fetchone()[0], '{"x": 42}')
        c.close()
        self.assertEqual([f for f in os.listdir(os.path.dirname(r["path"])) if not f.endswith(".db.gz")], [])     # tanpa sisa berkas sementara

    def test_rotation_keeps_only_the_newest_n(self):
        app, _ = file_app(self.tmp, backup={"keep": 3})
        for i in range(5):
            ops.run_backup(app, NOW + i * 86400)
        names = [os.path.basename(p) for p in ops.list_backups(app.cfg)]
        self.assertEqual(len(names), 3)
        self.assertEqual(names, sorted(names))
        self.assertEqual(names[-1], "sonar-" + time.strftime("%Y%m%d-%H%M", time.localtime(NOW + 4 * 86400)) + ".db.gz")

    def test_due_once_per_day_after_the_configured_hour(self):
        hour = time.localtime(NOW).tm_hour
        app, _ = file_app(self.tmp, backup={"hour": hour})
        self.assertTrue(ops.backup_due(app, NOW))
        ops.run_backup(app, NOW)
        self.assertFalse(ops.backup_due(app, NOW + 60))                                         # sudah ada untuk hari ini
        self.assertTrue(ops.backup_due(app, NOW + 86400))                                       # hari berikutnya
        if hour < 23:
            os.makedirs(self.tmp + "x", exist_ok=True)
            self.addCleanup(lambda: shutil.rmtree(self.tmp + "x", ignore_errors=True))
            app2, _ = file_app(self.tmp + "x", backup={"hour": hour + 1})
            self.assertFalse(ops.backup_due(app2, NOW))                                         # belum jam-nya

    def test_disabled_and_memory_db_do_nothing(self):
        app, _ = file_app(self.tmp, backup={"enabled": False})
        self.assertFalse(ops.backup_due(app, NOW))
        mem = App(Config(data={}), DB(":memory:"), transport=FixtureTransport())
        self.assertIsNone(ops.run_backup(mem, NOW))

    def test_config_with_secrets_is_never_copied(self):
        app, _ = file_app(self.tmp)
        r = ops.run_backup(app, NOW)
        self.assertEqual([os.path.basename(p) for p in ops.list_backups(app.cfg)], [os.path.basename(r["path"])])
        with gzip.open(r["path"], "rb") as g:
            self.assertNotIn(b"bot_token", g.read())


class HealthTests(unittest.TestCase):
    def setUp(self):
        self.app, self.tr = file_app(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(os.path.dirname(self.app.db.path), ignore_errors=True))

    def test_first_ever_start_is_silent_then_long_gap_is_reported_once(self):
        self.assertIsNone(ops.heartbeat(self.app, NOW))                                          # belum ada detak sebelumnya
        self.assertEqual(self.tr.telegram_sent, [])
        self.app._hb_started = False                                                             # proses baru
        gap = ops.heartbeat(self.app, NOW + 30 * 60)
        self.assertEqual(gap, 30)
        self.assertIn("SONAR WAS OFFLINE", self.tr.telegram_sent[0]["text"])
        self.assertIn("≈ 30 min", self.tr.telegram_sent[0]["text"])
        ops.heartbeat(self.app, NOW + 31 * 60)                                                   # detak berikutnya biasa
        self.assertEqual(len(self.tr.telegram_sent), 1)

    def test_short_restart_gap_is_not_reported(self):
        ops.heartbeat(self.app, NOW)
        self.app._hb_started = False
        self.assertIsNone(ops.heartbeat(self.app, NOW + 120))
        self.assertEqual(self.tr.telegram_sent, [])

    def test_health_can_be_disabled(self):
        self.app.cfg.update({"health": {"enabled": False}}, save=False)
        ops.heartbeat(self.app, NOW)
        self.assertIsNone(self.app.db.kv_get("hb_ts"))

    def _worker(self, name, fails, err="boom"):
        class W:
            pass
        w = W()
        w.name_id, w.status = name, {"fails": fails, "last_error": err}
        return w

    def test_failing_worker_alerts_once_then_renotifies_and_reports_recovery(self):
        w = self._worker("hl-poll", 6, "HTTP 500 <x>")
        self.app.workers = [w]
        self.assertEqual(ops.check_workers(self.app, NOW), [("fail", "hl-poll")])
        self.assertIn("hl-poll", self.tr.telegram_sent[0]["text"])
        self.assertIn("&lt;x&gt;", self.tr.telegram_sent[0]["text"])                              # galat di-escape
        self.assertEqual(ops.check_workers(self.app, NOW + 600), [])                              # belum waktunya kabar ulang
        self.assertEqual(ops.check_workers(self.app, NOW + 7 * 3600), [("fail", "hl-poll")])      # lewat 6 jam
        w.status["fails"] = 0
        self.assertEqual(ops.check_workers(self.app, NOW + 8 * 3600), [("ok", "hl-poll")])
        self.assertIn("recovered", self.tr.telegram_sent[-1]["text"])
        self.assertTrue(self.tr.telegram_sent[-1].get("disable_notification"))
        self.assertEqual(ops.check_workers(self.app, NOW + 9 * 3600), [])

    def test_a_few_failures_are_ignored_and_own_workers_are_skipped(self):
        self.app.workers = [self._worker("tgpoll", 2), self._worker("backup", 9), self._worker("health", 9)]
        self.assertEqual(ops.check_workers(self.app, NOW), [])
        self.assertEqual(self.tr.telegram_sent, [])


class GuardTests(unittest.TestCase):
    def test_detects_a_listening_instance_and_ignores_a_free_port(self):
        import socket
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(8)
        port = srv.getsockname()[1]
        try:
            self.assertTrue(ops.already_running("127.0.0.1", port))
            self.assertTrue(ops.already_running("0.0.0.0", port))                                # 0.0.0.0 diperiksa lewat loopback
        finally:
            srv.close()
        self.assertFalse(ops.already_running("127.0.0.1", port))


class WiringTests(unittest.TestCase):
    def test_workers_are_registered_and_defaults_present(self):
        from sonar.workers import build_workers
        app = App(Config(data={}), DB(":memory:"), transport=FixtureTransport())
        names = [w.name_id for w in build_workers(app)]
        self.assertIn("backup", names)
        self.assertIn("health", names)
        self.assertEqual((app.cfg.get("backup.keep"), app.cfg.get("health.worker_fails")), (7, 5))


if __name__ == "__main__":
    unittest.main()
