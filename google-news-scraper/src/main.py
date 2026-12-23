"""Google News Scraper: search terms and topic feeds from Google News, with real publisher links and
optional full article text."""
from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta, timezone

import httpx
import trafilatura
from apify import Actor

from .gnews import EDITIONS, UA, Decoder, feed_url, fetch, filter_by_title, parse_feed, same_site

EVENT = "article"
WHEN = {"1h": "1h", "1d": "1d", "7d": "7d", "30d": "30d", "1y": "1y"}
SPAN = {"1h": timedelta(hours=1), "1d": timedelta(days=1), "7d": timedelta(days=7), "30d": timedelta(days=30), "1y": timedelta(days=365)}


def norm(v) -> list[str]:
    if not v:
        return []
    if isinstance(v, str):
        v = re.split(r"[\n]", v)
    return [str(x).strip() for x in v if str(x).strip()]


async def article_text(http: httpx.AsyncClient, url: str) -> dict:
    r = await fetch(http, url, tries=2, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"}, timeout=25)
    if r is None or r.status_code != 200 or "html" not in r.headers.get("content-type", "html"):
        return {"articleTextError": f"publisher page not available ({r.status_code if r is not None else 'no response'})"}
    doc = r.text
    text = await asyncio.to_thread(trafilatura.extract, doc, include_comments=False, include_tables=False, favor_precision=True)
    meta = await asyncio.to_thread(trafilatura.extract_metadata, doc)
    out = {"articleText": text or None}
    if meta is not None:
        out.update({"author": meta.author or None, "image": meta.image or None, "articleDescription": meta.description or None})
    if not text:
        out["articleTextError"] = "no article text found (paywall, video or script-only page)"
    return out


async def main() -> None:
    async with Actor:
        inp = await Actor.get_input() or {}
        queries = norm(inp.get("queries"))
        topics = [t.upper() for t in norm(inp.get("topics"))]
        feeds = norm(inp.get("rssUrls"))
        if not (queries or topics or feeds):
            await Actor.fail(status_message="Add at least one search term, topic or Google News RSS URL.")
            return
        editions = norm(inp.get("editions")) or ["US:en"]
        editions = [e for e in editions if e in EDITIONS] or ["US:en"]
        when = WHEN.get(inp.get("timeRange") or "", None)
        per_feed = int(inp.get("maxArticlesPerQuery") or 100)
        decode = inp.get("decodeUrls", True)
        want_text = bool(inp.get("extractArticleText"))
        dedupe = inp.get("deduplicate", True)
        match_title = bool(inp.get("matchTitle"))
        exclude_sources = [s.lower() for s in norm(inp.get("excludeSources"))]
        since = datetime.now(timezone.utc) - SPAN[when] if when else None

        jobs = [("search", q, e) for q in queries for e in editions] + [("topic", t, e) for t in topics for e in editions] \
            + [("rss", u, "US:en") for u in feeds]
        seen, total, stop = set(), 0, False
        async with httpx.AsyncClient(follow_redirects=True, timeout=30, headers={"User-Agent": UA},
                                     limits=httpx.Limits(max_connections=12)) as http:
            decoder = Decoder(http)
            for n, (kind, value, ed) in enumerate(jobs, 1):
                if stop:
                    break
                url = feed_url(kind, value, ed, when)
                r = await fetch(http, url)
                if r is None or r.status_code != 200:
                    Actor.log.warning(f"[{n}/{len(jobs)}] {kind} '{value}' ({ed}): feed not available "
                                      f"({r.status_code if r is not None else 'no response'})")
                    continue
                try:
                    items = parse_feed(r.text)
                except Exception as e:  # noqa: BLE001 - a broken feed should not stop the run
                    Actor.log.warning(f"[{n}/{len(jobs)}] could not read feed {url}: {e}")
                    continue
                found = len(items)
                off_title = 0
                if match_title and kind == "search":
                    items, off_title = filter_by_title(items, value)
                if since:
                    items = [i for i in items if not i["publishedAt"] or datetime.fromisoformat(i["publishedAt"]) >= since]
                if exclude_sources:
                    items = [i for i in items if not any(s in (i["source"] or "").lower() or s in (i["sourceUrl"] or "").lower()
                                                         for s in exclude_sources)]
                items.sort(key=lambda i: i["publishedAt"] or "", reverse=True)
                if dedupe:
                    items = [i for i in items if (i["guid"] or i["googleNewsUrl"]) not in seen]
                items = items[:per_feed]
                if decode and items:
                    urls = await decoder.decode_many([i["googleNewsUrl"] for i in items])
                    bad = 0
                    for i in items:
                        u = urls.get(i["googleNewsUrl"])
                        if u and not same_site(u, i["sourceUrl"]):
                            bad += 1
                            u = None
                        i["url"] = u
                    if bad:
                        Actor.log.warning(f"{bad} decoded links did not match their publisher and were left empty")
                if want_text and items:
                    sem = asyncio.Semaphore(6)

                    async def one(i):
                        if not i.get("url"):
                            i["articleTextError"] = "publisher link not decoded"
                            return
                        async with sem:
                            i.update(await article_text(http, i["url"]))
                    await asyncio.gather(*(one(i) for i in items))
                ed_hl, ed_gl, _ = EDITIONS[ed]
                now = datetime.now(timezone.utc).isoformat()
                rows = []
                for i in items:
                    seen.add(i["guid"] or i["googleNewsUrl"])
                    rows.append({"title": i["title"], "source": i["source"], "sourceUrl": i["sourceUrl"],
                                 "url": i.get("url"), "publishedAt": i["publishedAt"],
                                 "query": value if kind == "search" else None, "topic": value if kind == "topic" else None,
                                 "feedUrl": url if kind == "rss" else None, "language": ed_hl, "country": ed_gl,
                                 "googleNewsUrl": i["googleNewsUrl"], "relatedArticles": i["relatedArticles"],
                                 **({k: i.get(k) for k in ("articleText", "articleDescription", "author", "image", "articleTextError")}
                                    if want_text else {}),
                                 "scrapedAt": now})
                pushed = 0
                for k in range(0, len(rows), 50):
                    res = await Actor.push_data(rows[k:k + 50], charged_event_name=EVENT)
                    pushed += len(rows[k:k + 50])
                    if getattr(res, "event_charge_limit_reached", False):
                        Actor.log.warning("Your maximum cost per run was reached, so the run stops here.")
                        stop = True
                        break
                total += pushed
                decoded = sum(1 for x in rows if x["url"])
                Actor.log.info(f"[{n}/{len(jobs)}] {kind} '{value}' ({ed}): {found} in feed, {pushed} saved"
                               + (f", {decoded} publisher links" if decode else "")
                               + (f", {off_title} left out (search words not in the headline)" if off_title else ""))
        await Actor.set_status_message(f"Saved {total} articles.", is_terminal=True)
