"""Catatan pribadi per wallet dan token (alasan melacak, tag, status) + ekspor CSV/Markdown untuk bahan laporan atau konten.
Disimpan lokal di SQLite (tabel notes). Tidak dikirim ke mana pun, tidak termasuk dalam data AI thesis."""
import csv
import io
import re
import time

KINDS = ("wallet", "token")
STATUSES = ("", "watching", "promising", "follow", "ignore")
TAG_RE = re.compile(r"^[a-z0-9_-]{1,24}$")
ADDR_EVM = re.compile(r"^0x[0-9a-fA-F]{40}$")
ADDR_SOL = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def norm_subject(kind, subject):
    s = (subject or "").strip()
    if kind == "wallet":
        if ADDR_EVM.match(s):
            return s.lower()
        if ADDR_SOL.match(s):
            return s                                         # alamat Solana peka huruf besar/kecil
        raise ValueError("alamat wallet tidak valid")
    if kind == "token":
        chain, _, contract = s.partition("/")
        if not chain or not contract:
            raise ValueError("token harus berformat chain/kontrak")
        if not (ADDR_EVM.match(contract) or ADDR_SOL.match(contract)):
            raise ValueError("kontrak token tidak valid")
        return f"{chain}/{contract.lower() if contract.startswith('0x') else contract}"
    raise ValueError("jenis catatan tidak dikenal")


def clean_tags(tags):
    if isinstance(tags, str):
        tags = tags.split(",")
    out = []
    for t in tags or []:
        t = re.sub(r"[\s]+", "-", str(t).strip().lower().lstrip("#"))
        if t and TAG_RE.match(t) and t not in out:
            out.append(t)
    return out[:8]


def _row(r):
    return {"kind": r["kind"], "subject": r["subject"], "note": r["note"], "tags": [t for t in (r["tags"] or "").split(",") if t],
            "status": r["status"] or "", "updated_at": r["updated_at"]}


def get(db, kind, subject):
    r = db.one("SELECT * FROM notes WHERE kind=? AND subject=?", (kind, norm_subject(kind, subject)))
    return _row(r) if r else None


def set_note(db, kind, subject, note="", tags=(), status="", now=None):
    """Simpan catatan; bila catatan, tag, dan status semuanya kosong, entri dihapus. Mengembalikan baris tersimpan atau None."""
    if kind not in KINDS:
        raise ValueError("jenis catatan tidak dikenal")
    subject = norm_subject(kind, subject)
    note = (note or "").strip()[:2000]
    tags = clean_tags(tags)
    status = (status or "").strip().lower()
    if status not in STATUSES:
        raise ValueError("status tidak dikenal")
    if not (note or tags or status):
        db.exec("DELETE FROM notes WHERE kind=? AND subject=?", (kind, subject))
        return None
    db.exec("INSERT OR REPLACE INTO notes(kind, subject, note, tags, status, updated_at) VALUES(?,?,?,?,?,?)",
            (kind, subject, note, ",".join(tags), status, now or time.time()))
    return get(db, kind, subject)


def delete(db, kind, subject):
    db.exec("DELETE FROM notes WHERE kind=? AND subject=?", (kind, norm_subject(kind, subject)))


def list_notes(db, kind=None, tag=None, status=None, q=None):
    rows = [_row(r) for r in db.q("SELECT * FROM notes ORDER BY updated_at DESC")]
    if kind:
        rows = [r for r in rows if r["kind"] == kind]
    if tag:
        rows = [r for r in rows if tag.lower() in r["tags"]]
    if status:
        rows = [r for r in rows if r["status"] == status]
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in r["note"].lower() or ql in r["subject"].lower() or any(ql in t for t in r["tags"])]
    return rows


# ------------------------------------------------------------------ ekspor
def wallet_rows(app):
    """Wallet Hyperliquid yang dipantau + semua wallet yang punya catatan (termasuk Solana), digabung dengan catatannya."""
    from . import labels, services
    nmap = {r["subject"]: r for r in list_notes(app.db, "wallet")}
    out, seen = [], set()
    for w in services.whales(app):
        n = nmap.get(w["address"].lower(), {})
        q = w.get("quality") or {}
        out.append({"address": w["address"], "chain": "hyperliquid", "name": w.get("label") or w.get("display_name") or w.get("owner") or "",
                    "type": "bot/MM" if w.get("is_bot") else "human", "grade": q.get("grade") or "", "score": q.get("score"),
                    "account_value_usd": w.get("account_value"), "pnl_week_usd": w.get("week_pnl"), "pnl_month_usd": w.get("month_pnl"),
                    "open_positions": w.get("n_positions"), "notional_usd": w.get("notional"),
                    "status": n.get("status", ""), "tags": ",".join(n.get("tags", [])), "note": n.get("note", "")})
        seen.add(w["address"].lower())
    for sub, n in nmap.items():
        if sub in seen:
            continue
        out.append({"address": sub, "chain": "solana" if not sub.startswith("0x") else "other", "name": labels.name_of(app.db, sub) if sub.startswith("0x") else "",
                    "type": "", "grade": "", "score": None, "account_value_usd": None, "pnl_week_usd": None, "pnl_month_usd": None,
                    "open_positions": None, "notional_usd": None, "status": n["status"], "tags": ",".join(n["tags"]), "note": n["note"]})
    return out


COLS = ["address", "chain", "name", "type", "grade", "score", "account_value_usd", "pnl_week_usd", "pnl_month_usd", "open_positions", "notional_usd", "status", "tags", "note"]


def _cell(v):
    if v is None:
        return ""
    return round(v, 2) if isinstance(v, float) else v


def to_csv(rows, cols=COLS):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(cols)
    for r in rows:
        w.writerow([_cell(r.get(c)) for c in cols])
    return "\ufeff" + buf.getvalue()                          # BOM agar Excel membaca UTF-8 (nama/catatan non-ASCII)


def to_markdown(rows, title="Onchain Sonar: wallet"):
    def esc(s):
        return str(s).replace("|", "\\|").replace("\n", " ")
    head = ["Wallet", "Chain", "Name", "Grade", "Value (USD)", "PnL 30d (USD)", "Status", "Tags", "Note"]
    lines = [f"# {title}", f"_Exported {time.strftime('%Y-%m-%d %H:%M')} · not financial advice_", "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        v, m = r.get("account_value_usd"), r.get("pnl_month_usd")
        lines.append("| " + " | ".join(esc(x) for x in (f"`{r['address']}`", r["chain"], r["name"], r["grade"], f"{v:,.0f}" if v is not None else "", f"{m:,.0f}" if m is not None else "",
                                                          r["status"], r["tags"], r["note"])) + " |")
    return "\n".join(lines) + "\n"


def notes_markdown(db):
    out = ["# Onchain Sonar: catatan", f"_Exported {time.strftime('%Y-%m-%d %H:%M')}_", ""]
    for kind, title in (("wallet", "Wallets"), ("token", "Tokens")):
        rows = list_notes(db, kind)
        if not rows:
            continue
        out += [f"## {title}", ""]
        for r in rows:
            meta = " · ".join(x for x in (r["status"], " ".join("#" + t for t in r["tags"])) if x)
            out.append(f"- `{r['subject']}`" + (f" ({meta})" if meta else "") + (f": {r['note']}" if r["note"] else ""))
        out.append("")
    return "\n".join(out) + "\n"
