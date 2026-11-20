#!/usr/bin/env python3
"""Onchain Sonar - titik masuk. Contoh:  python3 sonar.py   |   python3 sonar.py --demo"""
import argparse
import logging
import os
import signal
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from sonar.app import App  # noqa: E402
from sonar.config import Config  # noqa: E402
from sonar.db import DB  # noqa: E402
from sonar.web.server import serve  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description="Onchain Sonar: pelacak smart money on-chain pribadi")
    ap.add_argument("--config", default=os.path.join(ROOT, "config.json"))
    ap.add_argument("--demo", action="store_true", help="isi DB dari fixture (tanpa jaringan), worker dimatikan")
    ap.add_argument("--host")
    ap.add_argument("--port", type=int)
    ap.add_argument("--no-workers", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("sonar")

    if a.demo:
        from sonar.demo import seed
        from sonar.fixtures import FixtureTransport
        dbp = os.path.join(ROOT, "sonar-demo.db")
        for ext in ("", "-wal", "-shm"):
            if os.path.exists(dbp + ext):
                os.remove(dbp + ext)
        cfg = Config(data={})  # tanpa path: mode demo tidak menulis config.json
        app = App(cfg, DB(dbp), transport=FixtureTransport())
        app.demo = True
        seed(app)
        log.info("Mode DEMO: data dari fixture, worker jaringan dimatikan.")
    else:
        if not os.path.exists(a.config):
            log.warning("config.json belum ada; pakai default. Salin config.example.json -> config.json")
        cfg = Config(a.config if os.path.exists(a.config) else None)
        if not os.path.exists(a.config):
            cfg.path = a.config  # simpan di sini saat Pengaturan diubah dari UI
        dbp = cfg.get("db_path")
        dbp = dbp if os.path.isabs(dbp) else os.path.join(ROOT, dbp)
        app = App(cfg, DB(dbp))
        if not a.no_workers:
            app.start_workers()
            log.info("Worker aktif: %s", ", ".join(w.name_id for w in app.workers))
    host = a.host or cfg.get("host", "127.0.0.1")
    port = a.port or cfg.get("port", 8787)
    httpd = serve(app, host, port, block=False)
    log.info("Dashboard: http://%s:%s", "localhost" if host in ("127.0.0.1", "0.0.0.0") else host, port)
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    try:
        while not stop:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    log.info("Berhenti...")
    app.stop_workers()
    httpd.shutdown()


if __name__ == "__main__":
    main()
