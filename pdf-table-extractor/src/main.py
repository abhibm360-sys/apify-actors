"""PDF Table Extractor: pulls every table out of PDFs into Excel, CSV and JSON."""
from __future__ import annotations

import re

import httpx
from apify import Actor

from .extract import extract, to_csv, to_xlsx

MAX_BYTES = 50 * 1024 * 1024


def slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")[:60] or "file"


async def main() -> None:
    async with Actor:
        inp = await Actor.get_input() or {}
        sources = [s.get("url") if isinstance(s, dict) else s for s in inp.get("pdfUrls") or []]
        sources = [s for s in sources if s]
        if not sources:
            await Actor.fail(status_message="Add at least one PDF URL in the input (pdfUrls).")
            return
        pages = inp.get("pages") or ""
        strategy = inp.get("strategy") or "auto"
        min_rows = int(inp.get("minRows") or 2)
        want_xlsx = inp.get("excelFile", True)
        want_csv = inp.get("csvFiles", False)
        password = inp.get("password") or None
        store = await Actor.open_key_value_store()
        summary = []
        async with httpx.AsyncClient(follow_redirects=True, timeout=60) as http:
            for n, url in enumerate(sources, 1):
                Actor.log.info(f"[{n}/{len(sources)}] {url}")
                try:
                    r = await http.get(url)
                    r.raise_for_status()
                    data = r.content
                    if len(data) > MAX_BYTES:
                        raise ValueError("the file is larger than 50 MB")
                    if not data.startswith(b"%PDF"):
                        raise ValueError("the URL did not return a PDF file")
                    result = extract(data, pages, strategy, min_rows, password)
                except Exception as exc:  # report the problem for this file and go on with the rest
                    Actor.log.warning(f"{url}: {exc}")
                    await Actor.push_data({"sourceUrl": url, "error": str(exc)})
                    summary.append({"sourceUrl": url, "error": str(exc)})
                    continue
                base = f"{n:03d}-{slug(url.rsplit('/', 1)[-1].removesuffix('.pdf'))}"
                files = {}
                if want_xlsx:
                    key = f"{base}.xlsx"
                    await store.set_value(key, to_xlsx(result.tables),
                                          content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                    files["excel"] = await store.get_public_url(key)
                for t in result.tables:
                    item = {"sourceUrl": url, "page": t.page, "table": t.index, "rows": t.n_rows, "columns": t.n_cols,
                            "detectedBy": t.strategy, "header": t.rows[0] if t.rows else [], "data": t.rows}
                    if want_csv:
                        key = f"{base}-p{t.page}-t{t.index}.csv"
                        await store.set_value(key, to_csv(t), content_type="text/csv")
                        item["csvUrl"] = await store.get_public_url(key)
                    if files.get("excel"):
                        item["excelUrl"] = files["excel"]
                    await Actor.push_data(item)
                # one charge per PDF page read (pay-per-event pricing; free when no pricing is set)
                if result.pages:
                    await Actor.charge(event_name="page-processed", count=result.pages)
                summary.append({"sourceUrl": url, "pages": result.pages, "tables": len(result.tables), **files})
                Actor.log.info(f"{url}: {len(result.tables)} tables on {result.pages} pages")
        await store.set_value("OUTPUT", {"files": summary})
        found = sum(s.get("tables", 0) for s in summary)
        await Actor.set_status_message(f"Done: {found} tables from {len(sources)} PDFs")
