from .alerts import AlertWorker
from .birdeye import BirdeyeWorker
from .evmwatch import EvmWatchWorker
from .github import GitHubWorker, MMWorker
from .gmgn import GmgnWorker
from .dev import DevWatchWorker, DevWorker
from .hl_ws import HLWebSocketWorker
from .hl import HLLeaderboardWorker, HLPollWorker
from .hl_listing import HLListingWorker
from .hl_quality import HLOutcomeWorker, HLQualityWorker
from .market_alerts import MarketAlertWorker
from .madeonsol import MadeOnSolWorker
from .memes import MemeOutcomeWorker, MemeWorker
from .ops import BackupWorker, HealthWorker
from .solana import SolScanWorker, SolTrackWorker
from .intel import IntelWorker
from .labels import LabelWorker
from .terminal import TerminalWorker
from .tgpoll import TelegramPollWorker
from .tokens import TokenWorker


def build_workers(app):
    on = app.cfg.get("workers")
    ws = []
    if on.get("hyperliquid"):
        ws += [HLLeaderboardWorker(app), HLPollWorker(app), HLQualityWorker(app), HLOutcomeWorker(app), HLListingWorker(app)]
        if app.cfg.get("hyperliquid.realtime"):
            ws.append(HLWebSocketWorker(app))
    if on.get("birdeye", True):
        ws.append(BirdeyeWorker(app))
    if on.get("gmgn", True):
        ws.append(GmgnWorker(app))
    if on.get("github"):
        ws.append(GitHubWorker(app))
    if on.get("mm"):
        ws.append(MMWorker(app))
    if on.get("tokens"):
        ws.append(TokenWorker(app))
    if on.get("solana"):
        ws += [SolScanWorker(app), SolTrackWorker(app)]
    if on.get("madeonsol", True):
        ws.append(MadeOnSolWorker(app))
    if on.get("evmwatch", True):
        ws.append(EvmWatchWorker(app))
    if on.get("memes"):
        ws += [MemeWorker(app), MemeOutcomeWorker(app)]
    if on.get("dev"):
        ws += [DevWorker(app), DevWatchWorker(app)]
    if on.get("alerts"):
        ws += [AlertWorker(app), TelegramPollWorker(app), LabelWorker(app), IntelWorker(app)]
    if on.get("backup", True):
        ws.append(BackupWorker(app))
    if on.get("health", True):
        ws.append(HealthWorker(app))
    if on.get("hyperliquid") and on.get("terminal", True):
        ws.append(TerminalWorker(app))
    if on.get("hyperliquid") and on.get("alerts") and on.get("market_alerts", True):
        ws.append(MarketAlertWorker(app))
    return ws
