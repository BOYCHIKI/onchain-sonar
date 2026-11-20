"""Worker dasar: thread daemon, semua error ditangkap (tidak pernah menjatuhkan server), backoff saat gagal beruntun."""
import logging
import threading
import time

log = logging.getLogger("sonar.worker")


class Worker(threading.Thread):
    name_id = "worker"

    def __init__(self, app):
        super().__init__(daemon=True, name=self.name_id)
        self.app = app
        self.stop_evt = threading.Event()
        self.fails = 0
        self.status = {"name": self.name_id, "runs": 0, "last_ok": None, "last_error": None, "fails": 0}

    def interval(self):
        return 60

    def tick(self):
        raise NotImplementedError

    def run_once(self):
        """Satu iterasi dengan penanganan error; dipakai juga oleh tes."""
        try:
            self.tick()
            self.fails = 0
            self.status.update(last_ok=time.time(), last_error=None, fails=0)
        except Exception as e:  # noqa: BLE001 - worker tidak boleh mati
            self.fails += 1
            self.status.update(last_error=f"{type(e).__name__}: {e}", fails=self.fails)
            log.warning("%s gagal (%d): %s", self.name_id, self.fails, e)
        self.status["runs"] += 1

    def run(self):
        while not self.stop_evt.is_set():
            self.run_once()
            delay = self.interval() * (2 ** min(self.fails, 5)) if self.fails else self.interval()
            self.stop_evt.wait(min(delay, 1800))

    def stop(self):
        self.stop_evt.set()
