"""Klien OpenAI Chat Completions (opsional; dipakai hanya untuk "AI thesis").

POST https://api.openai.com/v1/chat/completions   header: Authorization: Bearer <kunci>
body: {model, messages:[{role,content}], max_completion_tokens, response_format:{"type":"json_object"}}
Respons: {"model":..., "choices":[{"message":{"content":"..."}}], "usage":{prompt_tokens, completion_tokens}}
GET https://api.openai.com/v1/models -> {"data":[{"id":"gpt-..."}]}

Kompatibilitas: model baru kadang menolak parameter tertentu (response_format / max_completion_tokens); klien mencoba ulang tanpa parameter
yang ditolak. Kunci TIDAK PERNAH disertakan di pesan galat atau log.
"""
import json

from ..net import Http, HttpError

HOST = "https://api.openai.com/v1"


class OpenAIError(Exception):
    pass


class OpenAIClient:
    def __init__(self, api_key, http=None):
        self.api_key = (api_key or "").strip()
        self.http = http or Http(min_interval=0.5, retries=1, timeout=90)

    @property
    def configured(self):
        return bool(self.api_key)

    def _call(self, method, path, body=None):
        if not self.configured:
            raise OpenAIError("API key OpenAI belum diisi (Pengaturan > AI)")
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        try:
            r = self.http.post(HOST + path, json_body=body, headers=headers) if method == "POST" else self.http.get(HOST + path, headers=headers)
        except HttpError as e:
            raw = e.body.decode("utf-8", "replace") if isinstance(e.body, bytes) else str(e.body or "")
            try:
                msg = (json.loads(raw).get("error") or {}).get("message") or ""
            except (ValueError, AttributeError):
                msg = ""
            e2 = OpenAIError({401: "OpenAI menolak kunci (periksa API key)", 429: "OpenAI membatasi/kuota habis (cek billing & limit akun)", 404: "model tidak ditemukan di akunmu"}
                             .get(e.status, f"OpenAI gagal (HTTP {e.status})" + (f": {msg[:160]}" if msg else "")))
            e2.status, e2.api_message = e.status, msg
            raise e2 from None
        return r.data

    def models(self):
        d = self._call("GET", "/models")
        return sorted(x["id"] for x in (d or {}).get("data", []) if isinstance(x, dict) and "id" in x)

    def models_detail(self):
        """[{id, created}] untuk semua model di akun (created = detik epoch rilis)."""
        d = self._call("GET", "/models")
        return [{"id": x["id"], "created": int(x.get("created") or 0)} for x in (d or {}).get("data", []) if isinstance(x, dict) and "id" in x]

    SKIP = ("audio", "realtime", "transcribe", "tts", "image", "search", "embedding", "moderation", "whisper", "dall", "instruct", "codex", "computer",
            "deep-research", "chat-latest", "vision", "diarize", "live")

    @classmethod
    def newest_chat(cls, detail, n=8):
        """Model obrolan terbaru (tanpa snapshot bertanggal & varian audio/gambar/dll), terbaru dulu."""
        import re
        ok = [x for x in detail if re.match(r"^(gpt-|o\d)", x["id"]) and not any(k in x["id"] for k in cls.SKIP) and not re.search(r"-\d{4}-\d{2}-\d{2}$", x["id"])]
        return [x["id"] for x in sorted(ok, key=lambda x: (-x["created"], x["id"]))][:n]

    @staticmethod
    def is_reasoning(model):
        """Model "reasoning" (o-series, gpt-5*) menghabiskan token tersembunyi untuk berpikir dan menolak beberapa parameter lama."""
        m = (model or "").lower()
        return m.startswith(("o1", "o3", "o4", "gpt-5"))

    def chat(self, model, messages, max_tokens=450, json_mode=True):
        body = {"model": model, "messages": messages, "max_completion_tokens": int(max_tokens)}
        if self.is_reasoning(model):
            body["max_completion_tokens"] = min(int(max_tokens) * 4, 4000)       # sisakan ruang untuk token berpikir
            body["reasoning_effort"] = "minimal" if (model or "").lower().startswith("gpt-5") else "low"
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        for _ in range(4):
            try:
                d = self._call("POST", "/chat/completions", body)
                break
            except OpenAIError as e:
                m = (getattr(e, "api_message", "") or "").lower()
                if getattr(e, "status", None) == 400 and "reasoning_effort" in m and "reasoning_effort" in body:
                    body.pop("reasoning_effort")
                elif getattr(e, "status", None) == 400 and "response_format" in m and "response_format" in body:
                    body.pop("response_format")
                elif getattr(e, "status", None) == 400 and "max_completion_tokens" in m and "max_completion_tokens" in body:
                    body["max_tokens"] = body.pop("max_completion_tokens")
                elif getattr(e, "status", None) == 400 and "max_tokens" in m and "max_tokens" in body:
                    body.pop("max_tokens")
                else:
                    raise
        else:
            raise OpenAIError("OpenAI menolak parameter permintaan")
        try:
            text = d["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            raise OpenAIError("respons OpenAI tidak dikenal") from None
        return {"text": text, "model": d.get("model") or model, "usage": d.get("usage") or {}}
