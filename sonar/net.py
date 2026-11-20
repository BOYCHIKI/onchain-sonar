"""HTTP client berbasis urllib: retry + backoff, rate limit per-klien, transport bisa diganti (untuk tes)."""
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import namedtuple

Response = namedtuple("Response", "status headers data text")


class HttpError(Exception):
    def __init__(self, msg, status=None, body=None):
        super().__init__(msg)
        self.status = status
        self.body = body


def urllib_transport(method, url, headers, body, timeout):
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()


class Http:
    def __init__(self, transport=None, min_interval=0.0, retries=3, backoff=1.0, timeout=30,
                 sleep=time.sleep, user_agent="onchain-sonar/0.1 (personal tool)"):
        self.transport = transport or urllib_transport
        self.min_interval = min_interval
        self.retries = retries
        self.backoff = backoff
        self.timeout = timeout
        self.sleep = sleep
        self.user_agent = user_agent
        self._lock = threading.Lock()
        self._last = 0.0

    def _throttle(self):
        if self.min_interval <= 0:
            return
        with self._lock:
            wait = self._last + self.min_interval - time.monotonic()
            if wait > 0:
                self.sleep(wait)
            self._last = time.monotonic()

    def request(self, method, url, params=None, json_body=None, headers=None, ok_status=(304,)):
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        hdrs = {"User-Agent": self.user_agent, "Accept": "application/json"}
        hdrs.update(headers or {})
        body = None
        if json_body is not None:
            body = json.dumps(json_body).encode()
            hdrs["Content-Type"] = "application/json"
        last_err = None
        for attempt in range(self.retries + 1):
            self._throttle()
            try:
                status, rh, raw = self.transport(method, url, hdrs, body, self.timeout)
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                last_err = HttpError(f"jaringan: {e}")
                status = None
            if status is not None:
                if 200 <= status < 300 or status in ok_status:
                    text = raw.decode("utf-8", "replace") if raw else ""
                    data = None
                    if text:
                        try:
                            data = json.loads(text)
                        except ValueError:
                            data = None
                    return Response(status, rh, data, text)
                last_err = HttpError(f"HTTP {status} {method} {url.split('?')[0]}", status, raw[:300] if raw else None)
                if status not in (429, 500, 502, 503, 504):
                    raise last_err
                ra = rh.get("retry-after")
                if ra and ra.isdigit() and attempt < self.retries:
                    self.sleep(min(int(ra), 60))
                    continue
            if attempt < self.retries:
                self.sleep(self.backoff * (2 ** attempt))
        raise last_err

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def post(self, url, **kw):
        return self.request("POST", url, **kw)
