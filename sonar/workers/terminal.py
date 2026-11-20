"""Perekam data Terminal: snapshot order book tiap menit (heatmap) dan OI/funding tiap ~5 menit. Satu putaran gagal tidak menghentikan yang lain."""
import logging

from ..analysis import confluence
from ..analysis import terminal as T
from .base import Worker

log = logging.getLogger("sonar.terminal")


class TerminalWorker(Worker):
    name_id = "terminal"

    def __init__(self, app):
        super().__init__(app)
        self.n = 0

    def interval(self):
        return 30                       # snapshot order book tiap 30 dtk (heatmap lebih rapat); OI tiap 10 putaran (~5 menit)

    def tick(self):
        if not self.app.cfg.get("terminal.enabled", True):
            return
        errs = []
        try:
            T.record_l2(self.app)
        except Exception as e:  # noqa: BLE001
            errs.append(e)
        if self.n % 10 == 0:
            try:
                T.record_oi(self.app)
            except Exception as e:  # noqa: BLE001
                errs.append(e)
        if self.n % 10 == 2:                 # skor konfluensi direkam tiap ~jam (ada penjaga jarak di dalam record)
            try:
                confluence.record(self.app)
            except Exception as e:  # noqa: BLE001
                errs.append(e)
        self.n += 1
        if errs:
            raise errs[0]
