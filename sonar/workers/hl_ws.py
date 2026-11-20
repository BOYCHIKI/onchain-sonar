"""Mode real-time opsional: WebSocket Hyperliquid (userFills) hanya sebagai PEMICU rekonsiliasi.
Sumber kebenaran tetap clearinghouseState (REST). Polling tetap berjalan sebagai cadangan/rekonsiliasi berkala.

Protokol (docs: https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/websocket/subscriptions;
dari ingatan, belum dibuka ulang di sesi ini): kirim {"method":"subscribe","subscription":{"type":"userFills","user":"0x.."}};
balasan {"channel":"userFills","data":{"isSnapshot":true,"user":"0x..","fills":[..]}}; snapshot pertama diabaikan.
Server menutup koneksi tanpa aktivitas ~60 dtk -> kirim {"method":"ping"} tiap ~50 dtk. Batas publik jumlah user unik
per koneksi (~10) -> dibatasi oleh hyperliquid.ws_max_users.
"""
import json
import logging
import time

from ..clients.ws import WebSocketClient
from .base import Worker
from .hl import process_state

log = logging.getLogger("sonar.hl.ws")


class HLWebSocketWorker(Worker):
    name_id = "hl-ws"

    def __init__(self, app, client_factory=None):
        super().__init__(app)
        self.client_factory = client_factory or (lambda url: WebSocketClient(url))
        self.reconciled = 0

    def interval(self):
        return 5

    def _users(self):
        n = int(self.app.cfg.get("hyperliquid.ws_max_users", 10))
        return [w["address"] for w in self.app.db.watched_wallets()][:n]

    def reconcile(self, address):
        process_state(self.app, address, self.app.hyperliquid().clearinghouse_state(address))
        self.reconciled += 1

    def tick(self):
        if not self.app.cfg.get("hyperliquid.realtime"):
            return
        users = self._users()
        if not users:
            return
        ws = self.client_factory(self.app.cfg.get("hyperliquid.ws_url"))
        ws.connect()
        try:
            for u in users:
                ws.send_text(json.dumps({"method": "subscribe", "subscription": {"type": "userFills", "user": u}}))
            last_ping, last_users, last_rec = time.time(), time.time(), {}
            while not self.stop_evt.is_set():
                raw = ws.recv(timeout=5)
                now = time.time()
                if now - last_ping > 50:
                    ws.send_text('{"method":"ping"}')
                    last_ping = now
                if now - last_users > 60:  # daftar dompet berubah -> sambung ulang
                    if self._users() != users or not self.app.cfg.get("hyperliquid.realtime"):
                        return
                    last_users = now
                if raw is None:
                    continue
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                if msg.get("channel") != "userFills":
                    continue
                d = msg.get("data") or {}
                addr = (d.get("user") or "").lower()
                if d.get("isSnapshot") or not d.get("fills") or addr not in users:
                    continue
                if now - last_rec.get(addr, 0) < 2:  # redam rentetan fill
                    continue
                last_rec[addr] = now
                try:
                    self.reconcile(addr)
                except Exception as e:
                    log.warning("rekonsiliasi %s gagal: %s", addr, e)
        finally:
            ws.close()
