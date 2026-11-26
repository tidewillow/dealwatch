# dealwatch

A small, self-hosted deal watcher for public forum feeds. It polls V2EX, Linux Do,
and RSS/Atom feeds, matches keywords in titles and available snippets, deduplicates
posts in SQLite, and serves a plain HTML dashboard. Optional Bark and Telegram
push notifications announce newly stored matches.

The UI has no frontend build step, JavaScript requirement, or CDN dependencies.
Stored results remain available when upstream forums are offline. Fetching new
posts and sending push notifications require network access.

## Install and run

Requires Python 3.10 or newer. From this directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config.yaml
python -m dealwatch
```

Open **http://127.0.0.1:8000**. This one command starts a polling thread and serves
the web UI in the foreground. The first poll starts immediately; subsequent polls
start 600 seconds after the previous poll finishes by default. Stop with Ctrl+C.

On systems where `python` already refers to Python 3, it can also create the
virtual environment. The example configuration has push disabled.

## Configuration

The default path is `config.yaml` in the current working directory. Missing files
produce a warning and use built-in defaults. Relative database paths are also
relative to the current working directory. Use `--config PATH` to select a file.

```yaml
forums:
  - name: V2EX Hot
    type: v2ex
    url: https://www.v2ex.com/api/topics/hot.json
  - name: Linux Do Latest
    type: linuxdo
    url: https://linux.do/latest.json
    category_id: null
  - name: V2EX All RSS
    type: rss
    url: https://www.v2ex.com/feed/tab/all.xml
keywords: [Google AI, Gemini, free, 免费, 羊毛, Pro, Ultra]
poll_interval_seconds: 600
database: dealwatch.db
push:
  bark_url: ""
  telegram_bot_token: ""
  telegram_chat_id: ""
```

`config.example.yaml` is ready to copy; its optional RSS source is commented out.
The built-in sources are V2EX Hot and Linux Do Latest. Add any public RSS/Atom
feed as `type: rss`, including V2EX node RSS feeds.

For Linux Do, use `https://linux.do/top.json` for top topics, or set
`category_id` and/or `category_slug` to the public welfare/freebie category you
want. Category identifiers vary by site: look up the correct value instead of
assuming the example category from a test fixture is real. The adapter requests
`/c/<category_slug>/<category_id>/l/latest.json` (or `top.json`), omitting whichever
category component is not configured. A configured ID is also checked against
each returned topic.

Matching uses Unicode case folding and literal substring searches in each title
and snippet. For example, `Gemini` matches `GEMINI`, and Chinese keywords work
without extra libraries. Broad terms such as `Pro` may match parts of unrelated
words; narrow the keyword list if needed. Latest-topic payloads do not always
include snippets, so matching falls back to titles. The watcher only considers
items returned by the selected feed; it does not crawl historical pages.

Source adapters namespace stable IDs by service/site (RSS uses a stable GUID or
link hash), so unrelated forums' numeric IDs cannot collide. Repeated IDs are
ignored atomically, even across restarts; existing rows are not overwritten.
RSS and JSON representations may have different IDs. Keyword changes apply to
future polls rather than removing existing matches.

## Web UI

```text
dealwatch
12 total matches | 12 shown | Last poll: 2026-11-26T12:00:00+00:00

Keyword [Gemini              ] Source [All sources v] [Filter] [Refresh now]

Post                       Source       Matched keywords   First seen   Published
Gemini Pro free trial  ->   V2EX Hot     Gemini,free,Pro     ... UTC      ... UTC
  Free Google AI offer.
```

Each row links to the original post and shows its source, matched keywords,
first-seen time, and publication time when available. For example:

> **Gemini Pro free trial** · V2EX Hot · `Gemini,free,Pro` · first seen
> `2026-11-26T12:00:00+00:00` · published `2026-11-25T09:00:00+00:00`

Results are newest first by first-seen time. The keyword filter searches titles,
stored keywords, and snippets; the source dropdown selects an exact source.
The page shows up to 200 results. **Refresh now** sends `POST /refresh`, waits for
a fresh poll, and redirects back with the same filters. The last-poll timestamp
is for this running process and resets on restart. Reload the page to see changes
from automatic polls.

`GET /api/matches` returns a JSON array with the same filters:

```text
/api/matches?keyword=Gemini&source=V2EX%20Hot&limit=200
```

The API supports `limit` values from 1 to 1000. All stored timestamps are UTC.

## CLI modes

```bash
python -m dealwatch                          # Watcher thread plus web UI
python -m dealwatch --once                   # One poll, then exit
python -m dealwatch --config config.example.yaml --once
python -m dealwatch --interval 120           # Watcher loop only; no web server
python -m dealwatch --ui-only                # UI only; manual refresh still works
python -m dealwatch --host 127.0.0.1 --port 8080
```

`--once`, `--interval`, and `--ui-only` are mutually exclusive. Logs go to stdout
with timestamps. Each HTTP request has a 10-second timeout; network failures,
blocked/login-required responses, and malformed feeds log warnings and are
skipped. A poll can take longer than 10 seconds because sources and pushes run
sequentially. Manual and automatic polls are serialized within one process.
Run one watcher process to avoid unnecessary duplicate upstream requests.

The UI binds to localhost by default and has no authentication. If exposing it
to other machines, put it behind an authenticated reverse proxy. Keep database
backups if the stored matches matter to you.

## Optional push notifications

Leave all push values empty to disable notifications. A Bark endpoint can be
configured alone; Telegram requires both a bot token and chat ID. Environment
variables override YAML values, including empty environment values that disable
a configured service:

```bash
export DEALWATCH_BARK_URL='https://api.day.app/YOUR_KEY/'
export DEALWATCH_TELEGRAM_BOT_TOKEN='YOUR_BOT_TOKEN'
export DEALWATCH_TELEGRAM_CHAT_ID='YOUR_CHAT_ID'
python -m dealwatch
```

These are deliberately inert placeholders: values containing `YOUR_` are treated
as disabled. Supply your own values locally through the environment. The app
reads environment variables directly; it does not automatically load `.env`
files. Keep actual credentials out of shared configuration and source control.

Bark uses an HTTP JSON POST to the configured webhook URL. Telegram uses the bot
token and chat ID to construct its Bot API `sendMessage` endpoint, then posts the
title, matching keywords, snippet, and original link. Neither requires an inbound
webhook server. Push failures log a credential-free warning and do not stop
polling. Notifications are attempted only after a new match is committed; failed
notifications are not retried, and an already stored match is not pushed again.

## Tests

```bash
python -m pytest -q
```

The pytest suite uses synthetic RSS, V2EX, and Linux Do fixtures in
`tests/fixtures/`. All feed and push HTTP requests are mocked; tests run offline.
It covers Unicode keyword matching, deduplication and persistence, parser failure
handling, watcher notifications, configuration, CLI modes, and HTML/API routes.
`httpx` is included for FastAPI's in-process test client; production fetching uses
only Python's standard library.

## License

MIT; see [LICENSE](LICENSE).
