"""Job feed adapters.

Only sources whose terms allow showing listings with a link back are supported.
Arbeitnow publishes a free public API; its listings are mostly in Germany and Europe,
so an India-focused deployment would add a regional source here.
"""
import re
from html.parser import HTMLParser

FEED_SOURCE_LABEL = "Arbeitnow (arbeitnow.com)"
FEED_SOURCE_URL = "https://www.arbeitnow.com"

_BLOCK_TAGS = {"p", "div", "br", "ul", "ol", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "li":
            self.parts.append("\n- ")
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)
        elif tag in _BLOCK_TAGS or tag == "li":
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(raw: str | None) -> str:
    """Plain text from a job description's HTML. Scripts and styles are dropped, never executed or kept."""
    parser = _TextExtractor()
    parser.feed(raw or "")
    parser.close()
    text = "".join(parser.parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def map_arbeitnow(item: dict, max_chars: int = 8000) -> dict | None:
    """Map one Arbeitnow listing onto our job fields, or None if it is unusable."""
    slug = str(item.get("slug") or "").strip()
    title = str(item.get("title") or "").strip()
    company = str(item.get("company_name") or "").strip()
    url = str(item.get("url") or "").strip()
    if not (slug and title and company) or not url.lower().startswith(("https://", "http://")):
        return None
    description = html_to_text(item.get("description"))[:max_chars]
    if len(description) < 40:
        return None
    location = str(item.get("location") or "").strip() or "Not stated"
    if item.get("remote"):
        location = "Remote" if location == "Not stated" else f"{location} · Remote"
    job_types = item.get("job_types") or []
    job_type = str(job_types[0]).strip() if job_types else ""
    tags = [str(t).strip() for t in (item.get("tags") or []) if str(t).strip()][:8]
    safe_slug = re.sub(r"[^a-z0-9-]", "-", slug.lower())
    return {
        "id": f"feed-arbeitnow-{safe_slug}"[:100],
        "title": title[:300],
        "company": company[:300],
        "location": location[:300],
        "type": (job_type or "Not stated")[:100],
        "description": description,
        "original_text": f"{title} — {company}\n\n{description}",
        "skills": tags,
        "apply_url": url[:1000],
    }


async def fetch_arbeitnow(url: str, limit: int) -> list[dict]:
    import httpx  # imported here so the pure helpers above work without the HTTP stack

    headers = {"User-Agent": "ApplyEase/1.0 (accessibility-first job assistant)"}
    async with httpx.AsyncClient(timeout=20, headers=headers) as client:
        response = await client.get(url)
        response.raise_for_status()
        data = response.json()
    items = data.get("data", []) if isinstance(data, dict) else []
    return [i for i in items if isinstance(i, dict)][:limit]
