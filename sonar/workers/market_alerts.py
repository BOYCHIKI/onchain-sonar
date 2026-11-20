"""Worker alert pasar (harga, funding, OI, klaster likuidasi) ke Telegram, tiap 60 detik."""
from .. import market_alerts
from .base import Worker


class MarketAlertWorker(Worker):
    name_id = "market_alerts"

    def interval(self):
        return 60

    def tick(self):
        market_alerts.process(self.app)
