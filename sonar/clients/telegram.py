"""Klien Telegram Bot API: sendMessage.
Docs: https://core.telegram.org/bots/api#sendmessage
POST https://api.telegram.org/bot<TOKEN>/sendMessage  {chat_id, text, parse_mode:"HTML", disable_web_page_preview}
Respons: {"ok":true,"result":{message_id,...}} atau {"ok":false,"error_code":429,"parameters":{"retry_after":N}}
editMessageText: POST .../editMessageText {chat_id, message_id, text, parse_mode}; error "message is not modified"
bukan kegagalan. https://core.telegram.org/bots/api#editmessagetext
Batas: ~1 pesan/detik per chat, 20 pesan/menit ke grup.
"""
from ..net import Http, HttpError


class TelegramClient:
    def __init__(self, token, chat_id, http=None):
        self.token, self.chat_id = token, chat_id
        self.http = http or Http(min_interval=1.1, retries=2)

    @property
    def configured(self):
        return bool(self.token and self.chat_id)

    def _post(self, method, payload):
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        try:
            r = self.http.post(url, json_body=payload)
        except HttpError as e:  # jangan bocorkan token di pesan error
            body = (e.body or b"").decode("utf-8", "replace") if isinstance(e.body, bytes) else str(e.body or "")
            if "not modified" in body:
                return {"ok": True, "result": {}}
            raise RuntimeError(f"Telegram gagal (HTTP {e.status})") from None
        if not (r.data or {}).get("ok"):
            raise RuntimeError(f"Telegram menolak: {(r.data or {}).get('description')}")
        return r.data

    def send(self, text, reply_to=None, silent=False, markup=None):
        """reply_to: balas pesan itu (thread posisi); silent: tanpa bunyi/getar; markup: tombol inline (reply_markup)."""
        if not self.configured:
            raise RuntimeError("Telegram belum dikonfigurasi")
        payload = {"chat_id": self.chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
        if reply_to:
            payload.update(reply_to_message_id=reply_to, allow_sending_without_reply=True)  # pesan induk dihapus -> tetap terkirim
        if silent:
            payload["disable_notification"] = True
        if markup:
            payload["reply_markup"] = markup
        return self._post("sendMessage", payload)

    def edit(self, message_id, text, markup=None):
        if not self.configured:
            raise RuntimeError("Telegram belum dikonfigurasi")
        payload = {"chat_id": self.chat_id, "message_id": message_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
        if markup:
            payload["reply_markup"] = markup
        return self._post("editMessageText", payload)

    def updates(self, offset=0, timeout=20):
        """Long-polling klik tombol (callback_query). Hanya untuk klien dengan Http ber-timeout > `timeout`."""
        return (self._post("getUpdates", {"offset": offset, "timeout": timeout, "allowed_updates": ["callback_query", "message"]}) or {}).get("result") or []

    def answer_callback(self, callback_id, text=""):
        return self._post("answerCallbackQuery", {"callback_query_id": callback_id, "text": text[:190]})

    def edit_markup(self, message_id, markup):
        return self._post("editMessageReplyMarkup", {"chat_id": self.chat_id, "message_id": message_id, "reply_markup": markup})
