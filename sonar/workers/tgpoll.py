"""Menerima klik tombol inline Telegram (long-polling getUpdates; tidak perlu URL publik). Hanya chat_id yang dikonfigurasi yang
dipercaya; klik dari chat lain diabaikan."""
import logging

from .. import focus, tgbuttons, tgwallets
from .base import Worker

log = logging.getLogger("sonar.tgpoll")


def process_message(app, m):
    """Perintah teks (/btc, /token ...). Hanya chat yang dikonfigurasi dilayani; selain itu diabaikan tanpa balasan."""
    from .. import tgbot
    if str((m.get("chat") or {}).get("id")) != str(app.cfg.get("telegram.chat_id")):
        return False
    cmd = ((m.get("text") or "").split() or [""])[0][1:].split("@")[0].lower()
    if cmd == "wallets":                                   # panel tombol: menu kategori dompet
        try:
            text, mk = tgwallets.panel(app, "menu")
            app.telegram().send(text, reply_to=m.get("message_id"), markup=mk)
            return True
        except Exception as e:  # noqa: BLE001
            log.info("panel dompet gagal: %s", e)
            return False
    try:
        reply = tgbot.handle_text(app, m.get("text"))
    except Exception as e:  # noqa: BLE001 - satu perintah gagal tidak boleh menghentikan polling
        log.warning("perintah gagal: %s", e)
        reply = None
    if not reply:
        return False
    try:
        app.telegram().send(reply, reply_to=m.get("message_id"))
    except Exception as e:  # noqa: BLE001
        log.info("balasan perintah gagal: %s", e)
        return False
    return True


def process_update(app, u):
    if u.get("message"):
        return process_message(app, u["message"])
    cq = u.get("callback_query")
    if not cq:
        return False
    tg = app.telegram()
    msg = cq.get("message") or {}
    if str((msg.get("chat") or {}).get("id")) != str(app.cfg.get("telegram.chat_id")):
        try:
            tg.answer_callback(cq["id"], "")
        except Exception:  # noqa: BLE001
            pass
        return False
    data = cq.get("data") or ""
    if data.startswith("W|"):                              # navigasi panel dompet: edit pesan yang sama
        try:
            text, mk = tgwallets.panel(app, data[2:])
            tg.answer_callback(cq["id"], "")
            if msg.get("message_id"):
                tg.edit(msg["message_id"], text, mk)
        except Exception as e:  # noqa: BLE001
            log.info("navigasi panel dompet gagal: %s", e)
        return True
    toast, state = focus.handle_callback(app, cq.get("data"))
    try:
        tg.answer_callback(cq["id"], toast)
        if state and msg.get("message_id") and msg.get("reply_markup"):
            tg.edit_markup(msg["message_id"], tgbuttons.toggled(msg["reply_markup"], cq.get("data"), app.cfg.get("telegram.lang", "en")))
    except Exception as e:  # noqa: BLE001 - aksi sudah berjalan; gagal memperbarui tombol bukan masalah besar
        log.info("balasan tombol gagal: %s", e)
    return True


class TelegramPollWorker(Worker):
    name_id = "tgpoll"

    def interval(self):
        return 1 if self.app.cfg.get("telegram.bot_token") and self.app.cfg.get("telegram.chat_id") else 30

    def tick(self):
        tg = self.app.telegram_poll()
        if not tg.configured:
            return
        off = self.app.db.kv_get("tg_offset", 0)
        for u in tg.updates(off, timeout=0 if self.app.transport is not None else 20):
            self.app.db.kv_set("tg_offset", u["update_id"] + 1)
            process_update(self.app, u)
