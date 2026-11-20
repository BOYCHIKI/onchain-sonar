"""Worker skor kualitas paus + pencatat hasil event (backtest)."""
from ..analysis.backtest import process_outcomes
from ..analysis.quality import refresh_quality
from .base import Worker


class HLQualityWorker(Worker):
    name_id = "hl-quality"

    def interval(self):
        return 120  # tiap putaran memproses paling banyak quality_batch paus yang skornya sudah basi

    def tick(self):
        done, errs = refresh_quality(self.app)
        if errs and not done:
            raise RuntimeError(f"{errs} dompet gagal diambil riwayat fill-nya")


class HLOutcomeWorker(Worker):
    name_id = "hl-outcome"

    def interval(self):
        return 120

    def tick(self):
        process_outcomes(self.app)
