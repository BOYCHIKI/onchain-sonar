"""Mencatat riwayat indeks panas pasar (satu titik per ~jam) agar sparkline di beranda punya data meski halaman tidak dibuka."""
from ..analysis import intel
from .base import Worker


class IntelWorker(Worker):
    name_id = "intel"

    def interval(self):
        return 600

    def tick(self):
        intel.record_heat(self.app.db)
