import base64
import hashlib
import json
import socket
import struct
import threading
import unittest

from tests.helpers import make_app, load
from sonar.clients.ws import WebSocketClient, GUID
from sonar.workers.alerts import process_alerts
from sonar.workers.hl import apply_leaderboard, poll_wallets
from sonar.workers.hl_ws import HLWebSocketWorker
from tests.test_alerts_web import TG, ev


def frame(op, payload=b"", fin=True, mask=False):
    b0 = (0x80 if fin else 0) | op
    n = len(payload)
    h = bytes([b0]) + (bytes([n]) if n < 126 else bytes([126]) + struct.pack(">H", n) if n < 65536 else bytes([127]) + struct.pack(">Q", n))
    return h + payload


class FakeWSServer(threading.Thread):
    """Server RFC6455 minimal untuk tes: handshake, baca frame client (masked), kirim skrip frame."""
    def __init__(self, script):
        super().__init__(daemon=True)
        self.script, self.received, self.pong = script, [], None
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(1)
        self.port = self.sock.getsockname()[1]
        self.start()

    def read_frame(self, c):
        def rd(n):
            d = b""
            while len(d) < n:
                x = c.recv(n - len(d))
                if not x:
                    raise EOFError
                d += x
            return d
        b0, b1 = rd(2)
        n = b1 & 0x7F
        if n == 126:
            n = struct.unpack(">H", rd(2))[0]
        m = rd(4)
        data = bytes(b ^ m[i % 4] for i, b in enumerate(rd(n)))
        self.client_masked = bool(b1 & 0x80)
        return b0 & 0x0F, data

    def run(self):
        c, _ = self.sock.accept()
        req = b""
        while b"\r\n\r\n" not in req:
            req += c.recv(1024)
        key = [l.split(b": ")[1] for l in req.split(b"\r\n") if l.lower().startswith(b"sec-websocket-key")][0]
        acc = base64.b64encode(hashlib.sha1(key + GUID).digest())
        c.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + acc + b"\r\n\r\n")
        try:
            for step in self.script:
                if step == "recv":
                    op, data = self.read_frame(c)
                    self.received.append((op, data))
                elif step == "pong":
                    op, data = self.read_frame(c)
                    self.pong = (op, data)
                else:
                    c.sendall(step)
        except EOFError:
            pass
        finally:
            c.close()
            self.sock.close()


class WSClientTests(unittest.TestCase):
    def test_handshake_text_ping_fragment_close(self):
        big = b"x" * 70000
        srv = FakeWSServer(["recv", frame(1, b'{"hello":1}'), frame(9, b"hi"), "pong",
                            frame(1, b"abc", fin=False), frame(0, b"def", fin=True),
                            frame(1, big), frame(8, struct.pack(">H", 1000))])
        c = WebSocketClient(f"ws://127.0.0.1:{srv.port}/ws")
        c.connect()
        c.send_text('{"method":"ping"}')
        self.assertEqual(c.recv(2), '{"hello":1}')
        self.assertEqual(c.recv(2), "abcdef")           # ping dijawab otomatis, fragmen digabung
        self.assertEqual(len(c.recv(2)), 70000)         # panjang 64-bit/16-bit
        with self.assertRaises(ConnectionError):
            c.recv(2)
        c.close()
        srv.join(2)
        self.assertEqual(srv.received[0], (1, b'{"method":"ping"}'))
        self.assertTrue(srv.client_masked)               # RFC: frame client wajib masked
        self.assertEqual(srv.pong, (0xA, b"hi"))

    def test_bad_accept_rejected(self):
        s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(1)
        def run():
            c, _ = s.accept(); c.recv(1024)
            c.sendall(b"HTTP/1.1 101 x\r\nSec-WebSocket-Accept: salah\r\n\r\n"); c.close()
        threading.Thread(target=run, daemon=True).start()
        with self.assertRaises(ConnectionError):
            WebSocketClient(f"ws://127.0.0.1:{s.getsockname()[1]}/").connect()

    def test_timeout_returns_none(self):
        srv = FakeWSServer(["recv"])
        c = WebSocketClient(f"ws://127.0.0.1:{srv.port}/")
        c.connect()
        self.assertIsNone(c.recv(0.2))
        c.send_text("x")
        c.close()


class WSWorkerTests(unittest.TestCase):
    def test_fill_triggers_reconcile_and_snapshot_ignored(self):
        app, tr = make_app({"hyperliquid": {"realtime": True}})
        apply_leaderboard(app, app.hyperliquid().leaderboard())
        tr.phase = 0
        poll_wallets(app, now=1000)  # baseline
        whale = load("hl_addresses.json")["btc-whale"]
        users = [w["address"] for w in app.db.watched_wallets()]
        fill = lambda snap: frame(1, json.dumps({"channel": "userFills", "data": {"isSnapshot": snap, "user": whale, "fills": [{"coin": "BTC", "px": "1", "sz": "1"}]}}).encode())
        srv = FakeWSServer(["recv"] * len(users) + [fill(True), fill(False), frame(8, b"\x03\xe8")])
        tr.phase = 1  # keadaan di Hyperliquid sudah berubah
        app.cfg.update({"hyperliquid": {"ws_url": f"ws://127.0.0.1:{srv.port}/ws"}}, save=False)
        w = HLWebSocketWorker(app)
        with self.assertRaises(ConnectionError):  # server menutup -> tick keluar (backoff diurus Worker.run)
            w.tick()
        subs = [json.loads(d)["subscription"]["user"] for _, d in srv.received]
        self.assertEqual(subs, users)
        self.assertEqual(w.reconciled, 1)  # snapshot diabaikan, fill nyata memicu 1 rekonsiliasi
        evs = [e for e in app.db.recent_events(limit=50) if e["address"] == whale]
        self.assertEqual([(e["type"], e["coin"]) for e in evs], [("INCREASE", "BTC")])

    def test_disabled_by_default(self):
        app, _ = make_app()
        HLWebSocketWorker(app).tick()  # tidak melakukan apa pun, tidak connect


class SilentSeedTests(unittest.TestCase):
    def test_existing_positions_seeded_without_events_and_restart_safe(self):
        app, tr = make_app()
        apply_leaderboard(app, app.hyperliquid().leaderboard())
        poll_wallets(app, now=1000)
        self.assertGreater(len(app.db.q("SELECT * FROM positions")), 10)
        self.assertEqual(app.db.recent_events(), [])
        poll_wallets(app, now=1060)  # keadaan sama -> tetap sunyi
        self.assertEqual(app.db.recent_events(), [])
        # dompet baru ditambahkan belakangan: posisinya yang sudah ada juga di-seed diam-diam
        addr = load("hl_addresses.json")["old-whale"]
        app.db.add_manual_wallet(addr, "baru")
        poll_wallets(app, now=1120)
        self.assertEqual(app.db.recent_events(), [])


class TelegramThreadTests(unittest.TestCase):
    def test_one_message_per_position_then_edits(self):
        app, tr = make_app(TG)
        A = "0x" + "a" * 40
        mk = lambda i, typ, n, ts: ev(app, i, n, ts=ts, type=typ) if False else app.db.add_event(
            {"kind": "HL", "type": typ, "address": A, "coin": "BTC", "side": "LONG", "size": 1, "notional": n, "entry_px": 95000,
             "leverage": 10, "liq_px": None, "upnl": 0, "title": typ, "ts": ts, "dedupe_key": f"t{i}"})
        app.cfg.update({"telegram": {"max_per_minute": 50, "thread_mode": "edit"}}, save=False)
        mk(1, "OPEN", 2_000_000, 1000)
        process_alerts(app, now=1010)
        self.assertEqual((len(tr.telegram_sent), len(tr.telegram_edited)), (1, 0))
        mid = app.db.one("SELECT message_id FROM tg_threads")["message_id"]
        mk(2, "INCREASE", 1_000_000, 1100)
        mk(3, "REDUCE", 800_000, 1200)
        process_alerts(app, now=1210)
        self.assertEqual(len(tr.telegram_sent), 1)  # tidak ada pesan baru
        self.assertEqual([e["message_id"] for e in tr.telegram_edited], [mid, mid])
        self.assertIn("Riwayat posisi", tr.telegram_edited[-1]["text"])
        self.assertEqual(tr.telegram_edited[-1]["text"].count("•"), 3)
        mk(4, "CLOSE", 3_000_000, 1300)
        process_alerts(app, now=1310)
        self.assertEqual(len(tr.telegram_edited), 3)
        self.assertIsNone(app.db.one("SELECT * FROM tg_threads"))  # thread ditutup
        mk(5, "OPEN", 2_000_000, 1400)  # posisi baru -> pesan baru
        process_alerts(app, now=1410)
        self.assertEqual(len(tr.telegram_sent), 2)

    def test_other_coin_gets_own_message_and_edit_failure_falls_back(self):
        app, tr = make_app(TG)
        A = "0x" + "a" * 40
        app.cfg.update({"telegram": {"max_per_minute": 50, "thread_mode": "edit"}}, save=False)
        add = lambda i, coin, typ, ts: app.db.add_event({"kind": "HL", "type": typ, "address": A, "coin": coin, "side": "SHORT", "size": 1,
            "notional": 2e6, "entry_px": 1, "leverage": 3, "liq_px": 5, "upnl": 0, "title": typ, "ts": ts, "dedupe_key": f"c{i}"})
        add(1, "BTC", "OPEN", 1000); add(2, "ETH", "OPEN", 1001)
        process_alerts(app, now=1010)
        self.assertEqual(len(tr.telegram_sent), 2)
        add(3, "BTC", "INCREASE", 1100)
        tr.telegram_fail_edit = True  # pesan lama tak bisa diedit -> kirim pesan baru, thread diperbarui
        process_alerts(app, now=1110)
        self.assertEqual((len(tr.telegram_sent), len(tr.telegram_edited)), (3, 0))
        tr.telegram_fail_edit = False
        add(4, "BTC", "REDUCE", 1200)
        process_alerts(app, now=1210)
        self.assertEqual(len(tr.telegram_edited), 1)  # kini mengedit pesan pengganti
        self.assertEqual(tr.telegram_edited[0]["message_id"], app.db.one("SELECT message_id FROM tg_threads WHERE coin='BTC'")["message_id"])


class TelegramStage2Tests(unittest.TestCase):
    A = "0x" + "a" * 40

    def _ev(self, app, i, typ, n, ts, **kw):
        app.db.add_event({"kind": "HL", "type": typ, "address": self.A, "coin": "BTC", "side": "LONG", "size": 1, "notional": n, "entry_px": 95000,
                          "leverage": 10, "liq_px": None, "upnl": 0, "title": typ, "ts": ts, "dedupe_key": f"s{i}", **kw})

    def test_reply_mode_threads_under_root_and_close_ends_thread(self):
        app, tr = make_app(TG)
        app.cfg.update({"telegram": {"max_per_minute": 50, "silent_below_score": 0}}, save=False)
        self._ev(app, 1, "OPEN", 2e6, 1000)
        process_alerts(app, now=1010)
        root = app.db.one("SELECT message_id FROM tg_threads")["message_id"]
        self.assertNotIn("reply_to_message_id", tr.telegram_sent[0])
        self._ev(app, 2, "INCREASE", 1e6, 1100)
        self._ev(app, 3, "CLOSE", 1e6, 1200)
        process_alerts(app, now=1210)
        self.assertEqual(len(tr.telegram_sent), 3)
        self.assertEqual([m.get("reply_to_message_id") for m in tr.telegram_sent[1:]], [root, root])
        self.assertEqual(tr.telegram_edited, [])
        self.assertIsNone(app.db.one("SELECT * FROM tg_threads"))
        self._ev(app, 4, "OPEN", 2e6, 1300)
        process_alerts(app, now=1310)
        self.assertNotIn("reply_to_message_id", tr.telegram_sent[-1])

    def test_silent_for_low_score_only(self):
        app, tr = make_app(TG)
        app.cfg.update({"telegram": {"max_per_minute": 50, "silent_below_score": 50}}, save=False)
        app.db.save_quality(self.A, {"score": 30.0, "grade": "D", "n_trades": 40, "win_rate": .5, "profit_factor": 1, "pos_day_share": .5,
                                     "top_win_share": .2, "max_dd_pct": .1, "total_pnl": 1, "avg_win": 1, "avg_loss": 1, "span_days": 5}, 1)
        self._ev(app, 1, "OPEN", 2e6, 1000)
        process_alerts(app, now=1010)
        self.assertTrue(tr.telegram_sent[0].get("disable_notification"))
        app.db.save_quality(self.A, {"score": 90.0, "grade": "A", "n_trades": 40, "win_rate": .6, "profit_factor": 2, "pos_day_share": .6,
                                     "top_win_share": .2, "max_dd_pct": .1, "total_pnl": 1, "avg_win": 1, "avg_loss": 1, "span_days": 5}, 1)
        self._ev(app, 2, "OPEN", 2e6, 1100)
        process_alerts(app, now=1110)
        self.assertNotIn("disable_notification", tr.telegram_sent[-1])

    def test_duplicate_ticker_flagged_within_window(self):
        app, tr = make_app(TG)
        app.cfg.update({"telegram": {"max_per_minute": 50, "kirim_sinyal": True}}, save=False)
        mk = lambda i, contract, ts: app.db.add_event({"kind": "SIGNAL", "type": "MEME_NEW", "coin": "PEPEX", "title": "meme", "ts": ts, "dedupe_key": f"m{i}",
            "detail": {"source": "meme_new", "ticker": "PEPEX", "chain": "8453", "contract": contract, "flags": []}})
        mk(1, "0x" + "1" * 40, 1000)
        mk(2, "0x" + "2" * 40, 1300)
        process_alerts(app, now=1310)
        self.assertNotIn("DUPLIKAT", tr.telegram_sent[0]["text"].upper().replace("DUPLICATE", "DUPLIKAT"))
        self.assertIn("0x" + "1" * 40, tr.telegram_sent[1]["text"])
        self.assertTrue("DUPLICATE" in tr.telegram_sent[1]["text"].upper() or "KEMBAR" in tr.telegram_sent[1]["text"].upper())


if __name__ == "__main__":
    unittest.main()
