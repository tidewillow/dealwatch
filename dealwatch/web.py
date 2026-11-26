"""An offline-friendly HTML interface and JSON endpoint."""

from contextlib import asynccontextmanager
from html import escape
import re
from urllib.parse import urlencode, urlsplit

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, RedirectResponse

from . import watcher
from .store import Store

PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>dealwatch</title>
  <style>
    * { box-sizing: border-box; }
    body { margin: 0; background: #f5f7f8; color: #1c2d34; font: 15px/1.5 system-ui, sans-serif; }
    main { max-width: 1200px; margin: 40px auto; padding: 0 20px; }
    h1 { margin-bottom: 4px; color: #096b62; }
    .muted { color: #53656f; font-size: 13px; }
    .toolbar { display: flex; flex-wrap: wrap; gap: 12px; align-items: end; margin: 24px 0; }
    form.filters { display: flex; flex-wrap: wrap; gap: 12px; align-items: end; }
    label { display: block; font-size: 13px; }
    input, select, button { padding: 9px 12px; border: 1px solid #bac8cc; border-radius: 5px; font: inherit; }
    button { background: #096b62; color: white; cursor: pointer; }
    a { color: #075f81; overflow-wrap: anywhere; }
    .table-wrap { overflow-x: auto; background: white; border: 1px solid #dce3e6; border-radius: 7px; }
    table { width: 100%; border-collapse: collapse; text-align: left; }
    th, td { padding: 14px; border-bottom: 1px solid #e6ecee; vertical-align: top; }
    th { background: #edf3f4; white-space: nowrap; }
    td:first-child { min-width: 240px; }
    time { white-space: nowrap; font-size: 13px; }
    .empty { padding: 30px; text-align: center; }
  </style>
</head>
<body><main>
  <h1>dealwatch</h1>
  <p class="muted">Forum deals and freebies, collected in one place. Times are UTC.</p>
  <p><strong>__TOTAL__</strong> total matches · __SHOWN__ shown · Last poll: __LAST_POLL__</p>
  <div class="toolbar">
    <form class="filters" method="get" action="/">
      <label>Keyword<input type="search" name="keyword" value="__KEYWORD__" placeholder="Title, snippet, or keyword"></label>
      <label>Source<select name="source">__SOURCES__</select></label>
      <button type="submit">Filter</button>
      <a href="/">Clear</a>
    </form>
    <form method="post" action="__REFRESH_URL__"><button type="submit">Refresh now</button></form>
  </div>
  <div class="table-wrap"><table>
    <thead><tr><th>Post</th><th>Source</th><th>Matched keywords</th><th>First seen</th><th>Published</th></tr></thead>
    <tbody>__ROWS__</tbody>
  </table></div>
</main></body></html>
"""


def _time(value):
    if not value:
        return "Unknown"
    return f'<time datetime="{escape(value, quote=True)}">{escape(value)}</time>'


def _row(post):
    url = post["url"]
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        url = "#"
    title = f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{escape(post["title"])}</a>'
    snippet = f'<div class="muted">{escape(post["snippet"][:240])}</div>' if post["snippet"] else ""
    return (
        f"<tr><td>{title}{snippet}</td><td>{escape(post['source'])}</td>"
        f"<td>{escape(post['keywords'])}</td><td>{_time(post['first_seen_at'])}</td>"
        f"<td>{_time(post['published_at'])}</td></tr>"
    )


def create_app(config):
    store = Store(config.get("database", "dealwatch.db"))

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            store.close()

    app = FastAPI(title="dealwatch", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.store = store

    @app.get("/", response_class=HTMLResponse)
    def index(keyword: str | None = None, source: str | None = None):
        posts = store.list_matches(keyword=keyword, source=source)
        sources = {forum["name"] for forum in config.get("forums", [])}
        sources.update(store.list_sources())
        options = ['<option value="">All sources</option>']
        for name in sorted(sources):
            selected = " selected" if name == source else ""
            options.append(f'<option value="{escape(name, quote=True)}"{selected}>{escape(name)}</option>')
        query = urlencode({key: value for key, value in {"keyword": keyword, "source": source}.items() if value})
        replacements = {
            "__TOTAL__": str(store.count()),
            "__SHOWN__": str(len(posts)),
            "__LAST_POLL__": _time(watcher.get_last_poll_time()) if watcher.get_last_poll_time() else "Never",
            "__KEYWORD__": escape(keyword or "", quote=True),
            "__SOURCES__": "".join(options),
            "__REFRESH_URL__": escape("/refresh" + ("?" + query if query else ""), quote=True),
            "__ROWS__": "".join(_row(post) for post in posts) or '<tr><td colspan="5" class="empty">No matches yet. Try a refresh or change your filters.</td></tr>',
        }
        page = re.sub(r"__[A-Z_]+__", lambda match: replacements[match.group(0)], PAGE)
        return HTMLResponse(page)

    @app.get("/api/matches")
    def matches(keyword: str | None = None, source: str | None = None, limit: int = Query(200, ge=1, le=1000)):
        return store.list_matches(keyword=keyword, source=source, limit=limit)

    @app.post("/refresh")
    def refresh(keyword: str | None = None, source: str | None = None):
        watcher.run_once(config)
        query = urlencode({key: value for key, value in {"keyword": keyword, "source": source}.items() if value})
        return RedirectResponse("/" + ("?" + query if query else ""), status_code=303)

    return app
