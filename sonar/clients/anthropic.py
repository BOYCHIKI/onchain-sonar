"""Klien Anthropic Messages API (opsional; alternatif OpenAI untuk "AI thesis").

POST https://api.anthropic.com/v1/messages   header: x-api-key: <kunci>, anthropic-version: 2023-06-01
body: {model, max_tokens, system, messages:[{role:"user", content}]}
Respons: {"model":..., "content":[{"type":"text","text":"..."}], "usage":{input_tokens, output_tokens}}
GET https://api.anthropic.com/v1/models -> {"data":[{"id":"claude-...","display_name":...}]}

Antarmuka sengaja sama dengan OpenAIClient (chat/models/configured) agar thesis.generate bisa memakai keduanya. Anthropic tidak punya
response_format JSON: format dipaksa lewat prompt dan dibersihkan oleh thesis.clean. Kunci TIDAK PERNAH disertakan di galat atau log.
"""
import json

from ..net import Http, HttpError
from .openai import OpenAIError

HOST = "https://api.anthropic.com/v1"
VERSION = "2023-06-01"


class AnthropicError(OpenAIError):
    """Subkelas OpenAIError supaya penangan galat yang sudah ada (API/UI) tetap berlaku."""


class AnthropicClient:
    def __init__(self, api_key, http=None):
        self.api_key = (api_key or "").strip()
        self.http = http or Http(min_interval=0.5, retries=1, timeout=90)

    @property
    def configured(self):
        return bool(self.api_key)

    def _call(self, method, path, body=None):
        if not self.configured:
            raise AnthropicError("API key Anthropic belum diisi (Pengaturan > AI)")
        headers = {"x-api-key": self.api_key, "anthropic-version": VERSION, "Content-Type": "application/json"}
        try:
            r = self.http.post(HOST + path, json_body=body, headers=headers) if method == "POST" else self.http.get(HOST + path, headers=headers)
        except HttpError as e:
            raw = e.body.decode("utf-8", "replace") if isinstance(e.body, bytes) else str(e.body or "")
            try:
                msg = (json.loads(raw).get("error") or {}).get("message") or ""
            except (ValueError, AttributeError):
                msg = ""
            e2 = AnthropicError({401: "Anthropic menolak kunci (periksa API key)", 403: "kunci Anthropic tidak punya izin untuk model ini",
                                 404: "model tidak ditemukan di akun Anthropic-mu", 429: "Anthropic membatasi/kuota habis (cek billing & limit akun)",
                                 529: "Anthropic sedang kelebihan beban, coba lagi sebentar"}.get(e.status, f"Anthropic gagal (HTTP {e.status})" + (f": {msg[:160]}" if msg else "")))
            e2.status, e2.api_message = e.status, msg
            raise e2 from None
        return r.data

    def models(self):
        d = self._call("GET", "/models?limit=100")
        return sorted(x["id"] for x in (d or {}).get("data", []) if isinstance(x, dict) and "id" in x)

    def chat(self, model, messages, max_tokens=450, json_mode=True):
        system = "\n\n".join(m["content"] for m in messages if m.get("role") == "system")
        turns = [{"role": m["role"], "content": m["content"]} for m in messages if m.get("role") in ("user", "assistant")]
        body = {"model": model, "max_tokens": max(int(max_tokens), 600), "messages": turns}
        if system:
            body["system"] = system
        d = self._call("POST", "/messages", body)
        try:
            text = "".join(b.get("text", "") for b in d["content"] if isinstance(b, dict) and b.get("type") == "text")
        except (KeyError, TypeError):
            raise AnthropicError("respons Anthropic tidak dikenal") from None
        u = d.get("usage") or {}
        return {"text": text, "model": d.get("model") or model,
                "usage": {"prompt_tokens": u.get("input_tokens"), "completion_tokens": u.get("output_tokens")}}
