"""SQLite (stdlib). Satu koneksi + lock; WAL supaya UI tetap lancar saat worker menulis."""
import html
import json
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS wallets(
  address TEXT PRIMARY KEY, label TEXT DEFAULT '', display_name TEXT DEFAULT '',
  source TEXT DEFAULT 'leaderboard', watched INTEGER DEFAULT 1, blocked INTEGER DEFAULT 0,
  account_value REAL DEFAULT 0, day_pnl REAL DEFAULT 0, week_pnl REAL DEFAULT 0, month_pnl REAL DEFAULT 0,
  alltime_pnl REAL DEFAULT 0, week_vlm REAL DEFAULT 0, month_vlm REAL DEFAULT 0,
  is_bot INTEGER DEFAULT 0, bot_reason TEXT DEFAULT '', updated_at REAL DEFAULT 0, last_poll REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS snapshots(
  id INTEGER PRIMARY KEY, address TEXT, ts REAL, account_value REAL, total_ntl REAL, n_pos INTEGER);
CREATE INDEX IF NOT EXISTS ix_snap ON snapshots(address, ts);
CREATE TABLE IF NOT EXISTS positions(
  address TEXT, coin TEXT, szi REAL, side TEXT, entry_px REAL, position_value REAL, leverage REAL,
  lev_type TEXT, liq_px REAL, upnl REAL, margin_used REAL, roe REAL, ts REAL, PRIMARY KEY(address, coin));
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, ts REAL, kind TEXT, type TEXT, address TEXT, coin TEXT, side TEXT,
  size REAL, notional REAL, entry_px REAL, leverage REAL, liq_px REAL, upnl REAL, title TEXT,
  detail TEXT, dedupe_key TEXT UNIQUE, alerted INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_ev ON events(ts);
CREATE TABLE IF NOT EXISTS signals(
  id INTEGER PRIMARY KEY, ts REAL, source TEXT, ticker TEXT, name TEXT, contract TEXT, chain TEXT,
  confidence TEXT, url TEXT, title TEXT, detail TEXT, dedupe_key TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS meme_outcomes(
  sig_id INTEGER PRIMARY KEY, network TEXT, token TEXT, symbol TEXT, confidence TEXT, flags TEXT DEFAULT '[]', ts REAL,
  p0 REAL, p1 REAL, p6 REAL, p24 REAL);
CREATE TABLE IF NOT EXISTS meme_snap(
  chain_id INTEGER, token TEXT, ts REAL, trades INTEGER, buys INTEGER, sells INTEGER, price REAL, liq REAL);
CREATE INDEX IF NOT EXISTS ix_meme_snap ON meme_snap(chain_id, token, ts);
CREATE TABLE IF NOT EXISTS tokens(
  id INTEGER PRIMARY KEY, chain_id INTEGER, contract TEXT, symbol TEXT DEFAULT '', name TEXT DEFAULT '',
  decimals INTEGER DEFAULT 18, total_supply TEXT DEFAULT '', added_at REAL, status TEXT DEFAULT 'pending',
  error TEXT DEFAULT '', last_scan REAL DEFAULT 0, launch_ts REAL, UNIQUE(chain_id, contract));
CREATE TABLE IF NOT EXISTS early_buyers(
  token_id INTEGER, wallet TEXT, rank INTEGER, amount REAL, pct_supply REAL, first_buy_ts REAL,
  secs_after_launch REAL, n_buys INTEGER, score REAL, funding TEXT, cluster TEXT,
  PRIMARY KEY(token_id, wallet));
CREATE TABLE IF NOT EXISTS wallet_cache(
  address TEXT, chain_id INTEGER, kind TEXT, payload TEXT, fetched_at REAL, PRIMARY KEY(address, chain_id, kind));
CREATE TABLE IF NOT EXISTS mm_seen(wallet TEXT, chain_id INTEGER, contract TEXT, PRIMARY KEY(wallet, chain_id, contract));
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS tg_threads(address TEXT, coin TEXT, message_id INTEGER, history TEXT, PRIMARY KEY(address, coin));
CREATE TABLE IF NOT EXISTS wallet_quality(
  address TEXT PRIMARY KEY, score REAL, grade TEXT, n_trades INTEGER, win_rate REAL, profit_factor REAL,
  pos_day_share REAL, top_win_share REAL, max_dd_pct REAL, total_pnl REAL, avg_win REAL, avg_loss REAL,
  span_days REAL, detail TEXT DEFAULT '{}', updated_at REAL);
CREATE TABLE IF NOT EXISTS event_outcomes(
  event_id INTEGER PRIMARY KEY, address TEXT, coin TEXT, side TEXT, type TEXT, ts REAL, base_px REAL,
  p_1h REAL, p_24h REAL, p_7d REAL, r_1h REAL, r_24h REAL, r_7d REAL, done INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_out_done ON event_outcomes(done, ts);
CREATE TABLE IF NOT EXISTS token_dev(
  token_id INTEGER PRIMARY KEY, deployer TEXT, deploy_tx TEXT, summary TEXT DEFAULT '{}', risk REAL, level TEXT, updated_at REAL);
CREATE TABLE IF NOT EXISTS dev_watch(address TEXT PRIMARY KEY, label TEXT DEFAULT '', added_at REAL);
CREATE TABLE IF NOT EXISTS meme_pools(
  chain_id INTEGER, token TEXT, network TEXT, pool TEXT, symbol TEXT, name TEXT, quote TEXT, dex TEXT, created_ts REAL,
  first_seen REAL, last_seen REAL, price REAL, fdv REAL, liquidity REAL, vol24 REAL, buys_h1 INTEGER, sells_h1 INTEGER,
  buyers_h1 INTEGER, sellers_h1 INTEGER, chg_h1 REAL, signaled INTEGER DEFAULT 0, PRIMARY KEY(chain_id, token));
CREATE INDEX IF NOT EXISTS ix_meme_seen ON meme_pools(first_seen);
CREATE TABLE IF NOT EXISTS sol_tokens(
  mint TEXT PRIMARY KEY, status TEXT DEFAULT 'pending', error TEXT DEFAULT '', symbol TEXT DEFAULT '', name TEXT DEFAULT '',
  decimals INTEGER DEFAULT 0, supply REAL DEFAULT 0, mint_auth TEXT, freeze_auth TEXT, creator TEXT, created_ts REAL,
  creator_held_pct REAL, creator_peak_pct REAL, top1_pct REAL, top5_pct REAL, top10_pct REAL, top10_ex_pool_pct REAL,
  holders TEXT DEFAULT '[]', risk REAL, level TEXT, flags TEXT DEFAULT '[]', auto INTEGER DEFAULT 0, added_at REAL, last_scan REAL DEFAULT 0,
  last_creator_check REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sol_watch(address TEXT PRIMARY KEY, label TEXT DEFAULT '', added_at REAL, last_sig TEXT, initialized INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS evm_watch(address TEXT PRIMARY KEY, chain INTEGER DEFAULT 1, label TEXT DEFAULT '', added_at REAL, last_ts REAL DEFAULT 0, initialized INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS trader_rank(platform TEXT, address TEXT, name TEXT DEFAULT '', pnl_7d REAL, pnl_30d REAL, pnl_all REAL, equity REAL, volume REAL, is_bot INTEGER DEFAULT 0, extra TEXT DEFAULT '{}', updated_at REAL, score REAL, PRIMARY KEY(platform, address));
CREATE TABLE IF NOT EXISTS alert_log(dedupe_key TEXT PRIMARY KEY, ts REAL);
CREATE TABLE IF NOT EXISTS focus(address TEXT PRIMARY KEY, kind TEXT, label TEXT DEFAULT '', added_at REAL);
CREATE TABLE IF NOT EXISTS tg_muted(address TEXT PRIMARY KEY, ts REAL);
CREATE TABLE IF NOT EXISTS logos(key TEXT PRIMARY KEY, ctype TEXT, data BLOB, ts REAL, ok INTEGER, url TEXT);
CREATE TABLE IF NOT EXISTS oi_hist(coin TEXT, ts REAL, oi_usd REAL, funding REAL, mark REAL, PRIMARY KEY(coin, ts));
CREATE TABLE IF NOT EXISTS l2_snaps(coin TEXT, ts REAL, mid REAL, bids TEXT, asks TEXT, PRIMARY KEY(coin, ts));
CREATE TABLE IF NOT EXISTS notes(kind TEXT, subject TEXT, note TEXT DEFAULT '', tags TEXT DEFAULT '', status TEXT DEFAULT '', updated_at REAL, PRIMARY KEY(kind, subject));
CREATE TABLE IF NOT EXISTS labels(address TEXT PRIMARY KEY, name TEXT, kind TEXT DEFAULT 'other', source TEXT DEFAULT 'user', prio INTEGER DEFAULT 4, updated_at REAL);
"""


MIGRATIONS = {"trader_rank": {"score": "REAL"}, "meme_pools": {"image": "TEXT"}, "meme_outcomes": {"kind": "TEXT DEFAULT 'new'", "pool": "TEXT"}, "sol_tokens": {"bundle": "TEXT DEFAULT '{}'", "links": "TEXT DEFAULT '{}'", "cluster": "TEXT DEFAULT '[]'",
                             "cluster_held_pct": "REAL", "cluster_peak_pct": "REAL"}}


class DB:
    def __init__(self, path=":memory:"):
        self.path = path
        self.conn = sqlite3.connect(path, check_same_thread=False, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            if path != ":memory:":
                self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
            self.conn.executescript(SCHEMA)
            for tbl, cols in MIGRATIONS.items():  # tambah kolom baru pada DB lama
                have = {r[1] for r in self.conn.execute(f"PRAGMA table_info({tbl})")}
                for name, ddl in cols.items():
                    if name not in have:
                        self.conn.execute(f"ALTER TABLE {tbl} ADD COLUMN {name} {ddl}")
            self._unescape_legacy()
            self.conn.commit()

    # Nama token dari sumber lama tersimpan dengan entitas HTML ("&amp;"); bersihkan sekali agar tidak tampil mentah / ter-escape ganda.
    _TEXT_COLS = {"sol_tokens": ("symbol", "name"), "meme_pools": ("symbol", "name"), "signals": ("ticker", "name", "title"), "events": ("coin", "title")}

    def _unescape_legacy(self):
        for tbl, cols in self._TEXT_COLS.items():
            for col in cols:
                for r in self.conn.execute(f"SELECT rowid AS rid, {col} AS v FROM {tbl} WHERE {col} LIKE '%&%;%'").fetchall():
                    fixed = html.unescape(r["v"])
                    if fixed != r["v"]:
                        self.conn.execute(f"UPDATE {tbl} SET {col}=? WHERE rowid=?", (fixed, r["rid"]))

    def exec(self, sql, args=()):
        with self.lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur

    def q(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def one(self, sql, args=()):
        r = self.q(sql, args)
        return r[0] if r else None

    # ---- kv
    def kv_get(self, key, default=None):
        r = self.one("SELECT value FROM kv WHERE key=?", (key,))
        return json.loads(r["value"]) if r else default

    def kv_set(self, key, value):
        self.exec("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (key, json.dumps(value)))

    # ---- wallets
    def upsert_leaderboard_wallet(self, w, watched, is_bot, bot_reason):
        now = time.time()
        self.exec("""INSERT INTO wallets(address,display_name,source,watched,account_value,day_pnl,week_pnl,month_pnl,
                     alltime_pnl,week_vlm,month_vlm,is_bot,bot_reason,updated_at)
                     VALUES(?,?,'leaderboard',?,?,?,?,?,?,?,?,?,?,?)
                     ON CONFLICT(address) DO UPDATE SET display_name=excluded.display_name,
                       account_value=excluded.account_value, day_pnl=excluded.day_pnl, week_pnl=excluded.week_pnl,
                       month_pnl=excluded.month_pnl, alltime_pnl=excluded.alltime_pnl, week_vlm=excluded.week_vlm,
                       month_vlm=excluded.month_vlm, is_bot=excluded.is_bot, bot_reason=excluded.bot_reason,
                       updated_at=excluded.updated_at,
                       watched=CASE WHEN wallets.blocked=1 THEN 0 WHEN wallets.source='manual' THEN wallets.watched
                                    ELSE excluded.watched END""",
                  (w["address"], w.get("display_name") or "", int(watched), w["account_value"], w["day_pnl"],
                   w["week_pnl"], w["month_pnl"], w["alltime_pnl"], w["week_vlm"], w["month_vlm"],
                   int(is_bot), bot_reason, now))

    def add_manual_wallet(self, address, label=""):
        address = address.lower()
        self.exec("""INSERT INTO wallets(address,label,source,watched,blocked,updated_at) VALUES(?,?,'manual',1,0,?)
                     ON CONFLICT(address) DO UPDATE SET watched=1, blocked=0, label=CASE WHEN ?<>'' THEN ? ELSE label END""",
                  (address, label, time.time(), label, label))

    def remove_wallet(self, address):
        self.exec("UPDATE wallets SET watched=0, blocked=1 WHERE address=?", (address.lower(),))

    def set_label(self, address, label):
        self.exec("UPDATE wallets SET label=? WHERE address=?", (label, address.lower()))

    def watched_wallets(self):
        return self.q("SELECT * FROM wallets WHERE watched=1 ORDER BY account_value DESC")

    # ---- snapshots / positions
    def current_positions(self, address):
        return {r["coin"]: r for r in self.q("SELECT * FROM positions WHERE address=?", (address,))}

    def save_state(self, address, ts, state):
        """Simpan snapshot ringkas dan ganti posisi saat ini."""
        with self.lock:
            c = self.conn
            c.execute("INSERT INTO snapshots(address,ts,account_value,total_ntl,n_pos) VALUES(?,?,?,?,?)",
                      (address, ts, state["account_value"], state["total_ntl"], len(state["positions"])))
            c.execute("DELETE FROM positions WHERE address=?", (address,))
            for p in state["positions"]:
                c.execute("INSERT INTO positions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (address, p["coin"], p["szi"], p["side"], p["entry_px"], p["position_value"], p["leverage"],
                           p["lev_type"], p["liq_px"], p["upnl"], p["margin_used"], p["roe"], ts))
            c.execute("UPDATE wallets SET account_value=?, last_poll=? WHERE address=?",
                      (state["account_value"], ts, address))
            c.commit()

    def has_snapshot(self, address):
        return self.one("SELECT 1 AS x FROM snapshots WHERE address=? LIMIT 1", (address,)) is not None

    def prune(self, days=14):
        self.exec("DELETE FROM snapshots WHERE ts<?", (time.time() - days * 86400,))

    # ---- events
    def add_event(self, ev):
        """Sisipkan event; kembalikan id atau None bila duplikat (dedupe_key)."""
        try:
            cur = self.exec(
                """INSERT INTO events(ts,kind,type,address,coin,side,size,notional,entry_px,leverage,liq_px,upnl,title,detail,dedupe_key)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (ev.get("ts", time.time()), ev.get("kind", "HL"), ev["type"], ev.get("address"), ev.get("coin"),
                 ev.get("side"), ev.get("size"), ev.get("notional"), ev.get("entry_px"), ev.get("leverage"),
                 ev.get("liq_px"), ev.get("upnl"), ev.get("title", ""), json.dumps(ev.get("detail", {})),
                 ev.get("dedupe_key")))
            return cur.lastrowid
        except Exception as e:  # sqlite3.IntegrityError
            if "UNIQUE" in str(e):
                return None
            raise

    def recent_events(self, kind=None, limit=50, before_id=None):
        sql, args = "SELECT e.*, w.label, w.display_name FROM events e LEFT JOIN wallets w ON w.address=e.address WHERE 1=1", []
        if kind:
            sql += " AND e.kind=?"
            args.append(kind)
        if before_id:
            sql += " AND e.id<?"
            args.append(before_id)
        sql += " ORDER BY e.ts DESC, e.id DESC LIMIT ?"
        args.append(limit)
        rows = self.q(sql, args)
        for r in rows:
            r["detail"] = json.loads(r["detail"] or "{}")
        return rows

    # ---- signals
    def add_signal(self, s):
        try:
            cur = self.exec(
                """INSERT INTO signals(ts,source,ticker,name,contract,chain,confidence,url,title,detail,dedupe_key)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (s.get("ts", time.time()), s["source"], html.unescape(s["ticker"]) if s.get("ticker") else s.get("ticker"), html.unescape(s["name"]) if s.get("name") else s.get("name"), s.get("contract"),
                 s.get("chain"), s.get("confidence", "tinggi"), s.get("url"), html.unescape(s["title"]) if s.get("title") else s.get("title"),
                 json.dumps(s.get("detail", {})), s["dedupe_key"]))
            return cur.lastrowid
        except Exception as e:
            if "UNIQUE" in str(e):
                return None
            raise

    def list_signals(self, limit=100):
        rows = self.q("SELECT * FROM signals ORDER BY ts DESC, id DESC LIMIT ?", (limit,))
        for r in rows:
            r["detail"] = json.loads(r["detail"] or "{}")
        return rows

    # ---- tokens
    def add_token(self, chain_id, contract):
        contract = contract.lower()
        self.exec("INSERT OR IGNORE INTO tokens(chain_id,contract,added_at,status) VALUES(?,?,?, 'pending')",
                  (chain_id, contract, time.time()))
        return self.one("SELECT * FROM tokens WHERE chain_id=? AND contract=?", (chain_id, contract))

    # ---- kualitas paus & backtest
    def save_quality(self, address, q, now):
        self.exec("""INSERT OR REPLACE INTO wallet_quality(address,score,grade,n_trades,win_rate,profit_factor,pos_day_share,
                     top_win_share,max_dd_pct,total_pnl,avg_win,avg_loss,span_days,detail,updated_at)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (address, q["score"], q["grade"], q["n_trades"], q["win_rate"], q["profit_factor"], q["pos_day_share"],
                   q["top_win_share"], q["max_dd_pct"], q["total_pnl"], q["avg_win"], q["avg_loss"], q["span_days"],
                   json.dumps(q.get("detail", {})), now))

    def quality_map(self):
        out = {}
        for r in self.q("SELECT * FROM wallet_quality"):
            r["detail"] = json.loads(r["detail"] or "{}")
            out[r["address"]] = r
        return out

    def add_outcome(self, event_id, address, coin, side, etype, ts, base_px):
        self.exec("INSERT OR IGNORE INTO event_outcomes(event_id,address,coin,side,type,ts,base_px) VALUES(?,?,?,?,?,?,?)",
                  (event_id, address, coin, side, etype, ts, base_px))

    def consensus(self, include_bots=True):
        sql = """SELECT p.coin,
                  SUM(CASE WHEN p.szi>0 THEN p.position_value ELSE 0 END) AS long_usd,
                  SUM(CASE WHEN p.szi<0 THEN p.position_value ELSE 0 END) AS short_usd,
                  SUM(CASE WHEN p.szi>0 THEN 1 ELSE 0 END) AS n_long,
                  SUM(CASE WHEN p.szi<0 THEN 1 ELSE 0 END) AS n_short,
                  SUM(CASE WHEN p.szi>0 THEN p.position_value * MAX(COALESCE(q.score,50),10)/100.0 ELSE 0 END) AS w_long_usd,
                  SUM(CASE WHEN p.szi<0 THEN p.position_value * MAX(COALESCE(q.score,50),10)/100.0 ELSE 0 END) AS w_short_usd
                 FROM positions p JOIN wallets w ON w.address=p.address
                 LEFT JOIN wallet_quality q ON q.address=p.address WHERE w.watched=1"""
        if not include_bots:
            sql += " AND w.is_bot=0"
        sql += " GROUP BY p.coin"
        rows = self.q(sql)
        for r in rows:
            gross = r["long_usd"] + r["short_usd"]
            r["net_usd"] = r["long_usd"] - r["short_usd"]
            r["gross_usd"] = gross
            r["long_pct"] = round(100 * r["long_usd"] / gross, 1) if gross else 0
            wg = r["w_long_usd"] + r["w_short_usd"]
            r["w_net_usd"] = r["w_long_usd"] - r["w_short_usd"]
            r["w_long_pct"] = round(100 * r["w_long_usd"] / wg, 1) if wg else 0
        rows.sort(key=lambda r: -r["gross_usd"])
        return rows
