"""Provider-agnostic JSON LLM client with on-disk cache. Providers: gemini | groq | ollama | heuristic (no LLM)."""
import hashlib, json, os, re, time, urllib.request, urllib.error
from pathlib import Path


class LLM:
    def __init__(self, provider=None, cache_path=None, offline=None):
        self.provider = (provider or os.getenv("LLM_PROVIDER", "heuristic")).lower()
        self.offline = offline if offline is not None else os.getenv("LLM_OFFLINE", "0") == "1"
        self.cache_path = Path(cache_path or os.getenv("LLM_CACHE_PATH", "storage/llm_cache.json"))
        self.cache = json.loads(self.cache_path.read_text()) if self.cache_path.exists() else {}
        self.model = {"gemini": os.getenv("GEMINI_MODEL", "gemini-2.0-flash"),
                      "groq": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
                      "ollama": os.getenv("OLLAMA_MODEL", "llama3.1:8b")}.get(self.provider, "none")
        self.calls = self.cache_hits = 0
        self.last_error = ""

    @property
    def enabled(self) -> bool:
        return self.provider in ("gemini", "groq", "ollama")

    def info(self) -> dict:
        return {"provider": self.provider, "model": self.model, "enabled": self.enabled, "offline": self.offline,
                "last_error": self.last_error}

    def json(self, system: str, user: str) -> dict | None:
        """Return parsed JSON or None (caller must fall back to deterministic logic)."""
        if not self.enabled:
            return None
        key = hashlib.sha256(f"{self.provider}|{self.model}|{system}|{user}".encode()).hexdigest()
        if key in self.cache:
            self.cache_hits += 1
            return self.cache[key]
        if self.offline:
            return None
        for attempt in range(2):  # one retry on bad JSON
            try:
                text = self._call(system, user + ("\n\nReturn ONLY valid JSON." if attempt else ""))
                obj = _parse_json(text)
                self.cache[key] = obj
                self.cache_path.parent.mkdir(parents=True, exist_ok=True)
                self.cache_path.write_text(json.dumps(self.cache, indent=1))
                self.calls += 1
                return obj
            except Exception as e:  # network, quota, parse
                self.last_error = f"{type(e).__name__}: {e}"[:300]
        return None

    # -- providers -------------------------------------------------------
    def _post(self, url, body, headers=None):
        for n in range(4):  # backoff on 429 / 5xx
            req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **(headers or {})})
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503) and n < 3:
                    time.sleep(2 ** (n + 1)); continue
                body = e.read()
                if e.code == 403 and b"1010" in body:
                    raise RuntimeError(
                        "HTTP 403: the LLM provider rejected this request (Cloudflare error 1010). "
                        "Check provider access or configure a different LLM provider."
                    ) from e
                raise RuntimeError(f"HTTP {e.code}: {body[:200]!r}")

    def _call(self, system, user) -> str:
        if self.provider == "gemini":
            key = os.environ["GEMINI_API_KEY"]
            d = self._post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={key}",
                           {"systemInstruction": {"parts": [{"text": system}]},
                            "contents": [{"role": "user", "parts": [{"text": user}]}],
                            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}})
            return d["candidates"][0]["content"]["parts"][0]["text"]
        if self.provider == "groq":
            d = self._post("https://api.groq.com/openai/v1/chat/completions",
                           {"model": self.model, "temperature": 0, "response_format": {"type": "json_object"},
                            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
                           {"Authorization": "Bearer " + os.environ["GROQ_API_KEY"]})
            return d["choices"][0]["message"]["content"]
        if self.provider == "ollama":
            base = os.getenv("OLLAMA_URL", "http://localhost:11434")
            d = self._post(f"{base}/api/chat", {"model": self.model, "stream": False, "format": "json",
                                                "options": {"temperature": 0},
                                                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
            return d["message"]["content"]
        raise RuntimeError("no provider")


def _parse_json(text: str):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    return json.loads(text)
