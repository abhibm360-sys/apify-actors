"""Google News RSS search and topic feeds, plus decoding of news.google.com article links to publisher URLs."""
from __future__ import annotations

import asyncio
import base64
import html
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote, quote_plus

import httpx
from bs4 import BeautifulSoup

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
EDITIONS = {  # code: (hl, gl, ceid)
    "US:en": ("en-US", "US", "US:en"), "GB:en": ("en-GB", "GB", "GB:en"), "IN:en": ("en-IN", "IN", "IN:en"),
    "CA:en": ("en-CA", "CA", "CA:en"), "AU:en": ("en-AU", "AU", "AU:en"), "IE:en": ("en-IE", "IE", "IE:en"),
    "NZ:en": ("en-NZ", "NZ", "NZ:en"), "SG:en": ("en-SG", "SG", "SG:en"), "ZA:en": ("en-ZA", "ZA", "ZA:en"),
    "NG:en": ("en-NG", "NG", "NG:en"), "PH:en": ("en-PH", "PH", "PH:en"), "PK:en": ("en-PK", "PK", "PK:en"),
    "DE:de": ("de", "DE", "DE:de"), "AT:de": ("de-AT", "AT", "AT:de"), "CH:de": ("de-CH", "CH", "CH:de"),
    "FR:fr": ("fr", "FR", "FR:fr"), "CA:fr": ("fr-CA", "CA", "CA:fr"), "BE:fr": ("fr-BE", "BE", "BE:fr"),
    "ES:es": ("es", "ES", "ES:es"), "MX:es-419": ("es-419", "MX", "MX:es-419"), "AR:es-419": ("es-419", "AR", "AR:es-419"),
    "CO:es-419": ("es-419", "CO", "CO:es-419"), "US:es-419": ("es-419", "US", "US:es-419"),
    "BR:pt-419": ("pt-BR", "BR", "BR:pt-419"), "PT:pt-150": ("pt-PT", "PT", "PT:pt-150"),
    "IT:it": ("it", "IT", "IT:it"), "NL:nl": ("nl", "NL", "NL:nl"), "BE:nl": ("nl", "BE", "BE:nl"),
    "PL:pl": ("pl", "PL", "PL:pl"), "SE:sv": ("sv", "SE", "SE:sv"), "NO:no": ("no", "NO", "NO:no"),
    "DK:da": ("da", "DK", "DK:da"), "FI:fi": ("fi", "FI", "FI:fi"), "CZ:cs": ("cs", "CZ", "CZ:cs"),
    "RO:ro": ("ro", "RO", "RO:ro"), "HU:hu": ("hu", "HU", "HU:hu"), "GR:el": ("el", "GR", "GR:el"),
    "TR:tr": ("tr", "TR", "TR:tr"), "UA:uk": ("uk", "UA", "UA:uk"), "RU:ru": ("ru", "RU", "RU:ru"),
    "IL:he": ("he", "IL", "IL:he"), "AE:ar": ("ar", "AE", "AE:ar"), "SA:ar": ("ar", "SA", "SA:ar"),
    "EG:ar": ("ar", "EG", "EG:ar"), "IN:hi": ("hi", "IN", "IN:hi"), "IN:ta": ("ta", "IN", "IN:ta"),
    "IN:bn": ("bn", "IN", "IN:bn"), "IN:te": ("te", "IN", "IN:te"), "IN:mr": ("mr", "IN", "IN:mr"),
    "IN:ml": ("ml", "IN", "IN:ml"), "ID:id": ("id", "ID", "ID:id"), "MY:en": ("en-MY", "MY", "MY:en"),
    "TH:th": ("th", "TH", "TH:th"), "VN:vi": ("vi", "VN", "VN:vi"), "JP:ja": ("ja", "JP", "JP:ja"),
    "KR:ko": ("ko", "KR", "KR:ko"), "TW:zh-Hant": ("zh-TW", "TW", "TW:zh-Hant"), "HK:zh-Hant": ("zh-HK", "HK", "HK:zh-Hant"),
    "CN:zh-Hans": ("zh-CN", "CN", "CN:zh-Hans"),
}
TOPICS = ["WORLD", "NATION", "BUSINESS", "TECHNOLOGY", "ENTERTAINMENT", "SPORTS", "SCIENCE", "HEALTH"]


def params(edition: str) -> dict:
    hl, gl, ceid = EDITIONS.get(edition, EDITIONS["US:en"])
    return {"hl": hl, "gl": gl, "ceid": ceid}


def feed_url(kind: str, value: str, edition: str, when: str | None) -> str:
    p = params(edition)
    qs = f"hl={p['hl']}&gl={p['gl']}&ceid={quote(p['ceid'], safe=':')}"
    if kind == "search":
        q = value.strip()
        if when and "when:" not in q:
            q += f" when:{when}"
        return f"https://news.google.com/rss/search?q={quote_plus(q)}&{qs}"
    if kind == "topic" and value.upper() == "TOP":
        return f"https://news.google.com/rss?{qs}"
    if kind == "topic":
        return f"https://news.google.com/rss/headlines/section/topic/{value.upper()}?{qs}"
    return value  # a Google News RSS URL given directly


async def fetch(http: httpx.AsyncClient, url: str, tries: int = 4, **kw) -> httpx.Response | None:
    for i in range(tries):
        try:
            r = await http.get(url, **kw)
        except httpx.HTTPError:
            await asyncio.sleep(1.5 * (i + 1))
            continue
        if r.status_code == 429 or r.status_code >= 500:
            await asyncio.sleep(3 * (i + 1))
            continue
        return r
    return None


def iso(text: str | None) -> str | None:
    if not text:
        return None
    try:
        return parsedate_to_datetime(text).astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError):
        return None


def parse_feed(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        src = it.find("source")
        source = (src.text or "").strip() if src is not None else None
        source_url = src.get("url") if src is not None else None
        if source and title.endswith(" - " + source):
            title = title[: -len(source) - 3].rstrip()
        desc = it.findtext("description") or ""
        related = []
        soup = BeautifulSoup(html.unescape(desc), "html.parser")
        for li in soup.find_all("li"):
            a = li.find("a")
            if a and a.get("href"):
                f = li.find("font")
                related.append({"title": a.get_text(" ", strip=True), "source": f.get_text(strip=True) if f else None,
                                "googleNewsUrl": a["href"]})
        out.append({"title": html.unescape(title), "source": source, "sourceUrl": source_url,
                    "publishedAt": iso(it.findtext("pubDate")), "googleNewsUrl": (it.findtext("link") or "").strip(),
                    "guid": it.findtext("guid"), "relatedArticles": related[1:] if len(related) > 1 else []})
    return out


# ------------------------------------------------------------ headline match (optional)
def _wordish(ch: str) -> bool:
    return ch.isalnum() or ch == "_" or unicodedata.category(ch).startswith("M")


def _has(term: str, text: str) -> bool:
    """term appears in text as a whole word or phrase (case-insensitive, any script)."""
    start = 0
    while (k := text.find(term, start)) != -1:
        end = k + len(term)
        if (k == 0 or not _wordish(text[k - 1])) and (end == len(text) or not _wordish(text[end])):
            return True
        start = k + 1
    return False


def query_terms(query: str) -> list[list[str]]:
    """Plain words and "quoted phrases" of a search, grouped by OR. Operators (site:, source:, when:, -word...)
    are left to Google; intitle:word counts as a word."""
    groups, cur = [], []
    for quoted, bare in re.findall(r'"([^"]+)"|(\S+)', query or ""):
        if quoted:
            cur.append(quoted.casefold().strip())
            continue
        tok = bare
        if tok in ("OR", "|"):
            groups.append(cur)
            cur = []
            continue
        if tok == "AND" or tok.startswith("-"):
            continue
        tok = tok.lstrip("+(").rstrip(")")
        if ":" in tok:
            op, _, rest = tok.partition(":")
            if op.lower() not in ("intitle", "allintitle") or not rest:
                continue
            tok = rest
        tok = tok.strip('"\'.,;!?').casefold()
        if tok:
            cur.append(tok)
    groups.append(cur)
    return [g for g in groups if g]


def title_matches(query: str, title: str | None, source: str | None) -> bool:
    groups = query_terms(query)
    if not groups:
        return True
    text = f"{title or ''} \n {source or ''}".casefold()
    return any(all(_has(t, text) for t in g) for g in groups)


def filter_by_title(items: list[dict], query: str) -> tuple[list[dict], int]:
    kept = [i for i in items if title_matches(query, i.get("title"), i.get("source"))]
    return kept, len(items) - len(kept)


# ------------------------------------------------------------ link decoding
def article_id(gn_url: str) -> str | None:
    m = re.search(r"/(?:rss/)?articles/([A-Za-z0-9_-]+)", gn_url or "")
    return m.group(1) if m else None


def decode_local(aid: str) -> str | None:
    """Older article IDs carry the URL inside the base64 payload."""
    try:
        raw = base64.urlsafe_b64decode(aid + "=" * (-len(aid) % 4))
    except (ValueError, TypeError):
        return None
    if b"AU_yqL" in raw:
        return None
    m = re.search(rb"https?://[\x21-\x7e]+", raw)
    return m.group(0).decode("ascii", "ignore") if m else None


async def signature(http: httpx.AsyncClient, aid: str) -> tuple[str, str] | None:
    for path in (f"https://news.google.com/articles/{aid}", f"https://news.google.com/rss/articles/{aid}"):
        r = await fetch(http, path, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
        if r is None or r.status_code != 200:
            continue
        m_sg = re.search(r'data-n-a-sg="([^"]+)"', r.text)
        m_ts = re.search(r'data-n-a-ts="([^"]+)"', r.text)
        if m_sg and m_ts:
            return m_sg.group(1), m_ts.group(1)
    return None


def same_site(url: str | None, source_url: str | None) -> bool:
    from urllib.parse import urlparse
    if not url or not source_url:
        return True
    a = (urlparse(url).hostname or "").lower().removeprefix("www.")
    b = (urlparse(source_url).hostname or "").lower().removeprefix("www.")
    return not a or not b or a == b or a.endswith("." + b) or b.endswith("." + a)


async def decode_batch(http: httpx.AsyncClient, items: list[tuple[str, str, str]]) -> dict[str, str]:
    """items: (article_id, timestamp, signature) -> {article_id: url}. Each request carries its own index, because
    batchexecute does not return answers in request order."""
    if not items:
        return {}
    reqs = [["Fbv4je", f'["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],'
                       f'"X","X",1,[1,1,1],1,1,null,0,0,null,0],"{aid}",{ts},"{sg}"]', None, str(k + 1)]
            for k, (aid, ts, sg) in enumerate(items)]
    payload = "f.req=" + quote(json.dumps([reqs]))
    for i in range(3):
        try:
            r = await http.post("https://news.google.com/_/DotsSplashUi/data/batchexecute",
                                headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8", "User-Agent": UA},
                                content=payload)
        except httpx.HTTPError:
            await asyncio.sleep(2 * (i + 1))
            continue
        if r.status_code == 429:
            await asyncio.sleep(5 * (i + 1))
            continue
        if r.status_code != 200:
            return {}
        out = {}
        for chunk in r.text.split("\n"):
            chunk = chunk.strip()
            if not chunk.startswith("[["):
                continue
            try:
                rows = json.loads(chunk)
            except ValueError:
                continue
            for row in rows:
                if not (isinstance(row, list) and len(row) > 6 and row[0] == "wrb.fr" and isinstance(row[2], str)):
                    continue
                try:
                    url = json.loads(row[2])[1]
                except (ValueError, IndexError, TypeError):
                    continue
                try:
                    idx = int(row[6]) - 1
                except (ValueError, TypeError):
                    idx = 0 if len(items) == 1 else -1
                if 0 <= idx < len(items) and isinstance(url, str) and url.startswith("http"):
                    out[items[idx][0]] = url
        return out
    return {}


class Decoder:
    def __init__(self, http: httpx.AsyncClient, concurrency: int = 4):
        self.http, self.sem, self.cache = http, asyncio.Semaphore(concurrency), {}

    async def decode_many(self, gn_urls: list[str]) -> dict[str, str]:
        ids = {u: article_id(u) for u in gn_urls}
        todo = []
        for u, aid in ids.items():
            if not aid:
                continue
            if aid in self.cache:
                continue
            local = decode_local(aid)
            if local:
                self.cache[aid] = local
            else:
                todo.append(aid)

        async def sig(aid):
            async with self.sem:
                s = await signature(self.http, aid)
                await asyncio.sleep(0.2)
                return (aid, s[1], s[0]) if s else None
        sigs = [s for s in await asyncio.gather(*(sig(a) for a in dict.fromkeys(todo))) if s]
        for i in range(0, len(sigs), 10):
            batch = sigs[i:i + 10]
            got = await decode_batch(self.http, batch)
            self.cache.update(got)
            for s in batch:  # anything the batch didn't answer: ask one at a time (unambiguous)
                if s[0] not in got:
                    self.cache.update(await decode_batch(self.http, [s]))
                    await asyncio.sleep(0.2)
        return {u: self.cache.get(aid) for u, aid in ids.items() if aid and self.cache.get(aid)}
