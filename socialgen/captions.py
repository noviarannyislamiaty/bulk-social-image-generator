"""Caption writer: deterministic offline mode (default, tested) plus an
optional OpenAI-compatible chat-completions adapter (not exercised in tests
against a real provider)."""
from __future__ import annotations

import hashlib
import os

OPENERS = [
    "Fresh out of the oven:",
    "Your new favourite:",
    "Baked this morning:",
    "Treat yourself:",
    "Weekend plans sorted:",
]
CLOSERS = [
    "Grab yours before it's gone.",
    "Available at every branch today.",
    "Pre-order online, pick up warm.",
    "Pairs perfectly with a flat white.",
]
TAGS = {
    "bread": ["#RealBread", "#Sourdough"],
    "pastry": ["#Pastry", "#Croissant"],
    "cake": ["#CakeDay", "#Celebration"],
    "cookie": ["#CookieJar", "#SweetTooth"],
    "seasonal": ["#Seasonal", "#LimitedEdition"],
}
MAX_LEN = 220


def _pick(seq, key: str, salt: str):
    h = int(hashlib.sha256((salt + "|" + key).encode()).hexdigest(), 16)
    return seq[h % len(seq)]


def offline_caption(row: dict, brand: str = "Crumb & Kettle") -> str:
    """Deterministic caption from row fields; same row -> same caption."""
    key = str(row.get("id", "")) + str(row.get("name", ""))
    name = str(row.get("name", "our special")).strip()
    parts = [_pick(OPENERS, key, "o"), f"{name}."]
    try:
        disc = float(row.get("discount_pct") or 0)
    except (TypeError, ValueError):
        disc = 0.0
    if disc > 0:
        parts.append(f"Now {int(round(disc))}% off.")
    price = row.get("price")
    if price not in (None, ""):
        try:
            parts.append(f"Just ${float(price):.2f}.")
        except (TypeError, ValueError):
            pass
    parts.append(_pick(CLOSERS, key, "c"))
    tags = TAGS.get(str(row.get("category", "")).lower(), []) + ["#" + brand.replace(" ", "").replace("&", "And")]
    text = " ".join(parts) + " " + " ".join(tags)
    if len(text) > MAX_LEN:
        text = text[: MAX_LEN - 1].rstrip() + "…"
    return text


class OpenAICompatibleCaptioner:
    """Optional adapter for any OpenAI-compatible /chat/completions endpoint.
    Requires CAPTION_API_KEY (and optionally CAPTION_API_BASE, CAPTION_MODEL).
    Falls back to the offline writer on any error."""

    def __init__(self, api_key=None, base_url=None, model=None, client=None, timeout=20.0):
        self.api_key = api_key or os.environ.get("CAPTION_API_KEY")
        self.base_url = (base_url or os.environ.get("CAPTION_API_BASE") or "https://api.openai.com/v1").rstrip("/")
        self.model = model or os.environ.get("CAPTION_MODEL", "gpt-4o-mini")
        self.client = client
        self.timeout = timeout

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def prompt(self, row: dict) -> str:
        return ("Write one upbeat Instagram caption (max 200 characters, 1-2 hashtags) for a bakery product. "
                f"Product: {row.get('name')}. Price: {row.get('price')}. Discount: {row.get('discount_pct', 0)}%. "
                "Do not invent facts beyond these.")

    def caption(self, row: dict) -> str:
        if not self.available:
            return offline_caption(row)
        try:
            import httpx
            client = self.client or httpx.Client(timeout=self.timeout)
            r = client.post(f"{self.base_url}/chat/completions",
                            headers={"Authorization": f"Bearer {self.api_key}"},
                            json={"model": self.model, "messages": [{"role": "user", "content": self.prompt(row)}],
                                  "temperature": 0.7, "max_tokens": 120})
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"].strip()
            return text[:MAX_LEN] if text else offline_caption(row)
        except Exception:  # noqa: BLE001 - any provider failure -> offline
            return offline_caption(row)


def get_captioner(mode: str = "offline"):
    if mode == "offline":
        return offline_caption
    if mode == "llm":
        return OpenAICompatibleCaptioner().caption
    raise ValueError("caption mode must be 'offline' or 'llm'")
