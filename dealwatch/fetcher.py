"""Tolerant RSS/Atom, V2EX, and Discourse public-feed adapters."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html.parser import HTMLParser
import json
import logging
from urllib.parse import quote, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

logger = logging.getLogger(__name__)
TIMEOUT = 10
USER_AGENT = "Mozilla/5.0 (compatible; dealwatch/0.1; public feed reader)"


class _PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def _text(value):
    if not isinstance(value, str):
        return ""
    parser = _PlainText()
    parser.feed(value)
    return " ".join(" ".join(parser.parts).split())


def _timestamp(value):
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)):
            parsed = datetime.fromtimestamp(value, timezone.utc)
        elif isinstance(value, str):
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                parsed = parsedate_to_datetime(value)
        else:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def _post(identifier, title, url, forum, snippet="", published_at=None):
    if not isinstance(title, str) or not title.strip() or not isinstance(url, str):
        return None
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return {
        "id": str(identifier),
        "title": title.strip(),
        "url": url,
        "source": forum["name"],
        "snippet": _text(snippet),
        "published_at": _timestamp(published_at),
    }


def _child_text(element, names):
    for name in names:
        for child in element:
            if child.tag.rsplit("}", 1)[-1] == name:
                return "".join(child.itertext()).strip()
    return ""


def parse_rss(payload, forum):
    root = ET.fromstring(payload)
    if root.tag.rsplit("}", 1)[-1] not in {"rss", "feed", "RDF"}:
        raise ValueError("Not an RSS or Atom feed")
    posts = []
    host = urlsplit(forum["url"]).netloc
    for item in root.iter():
        if item.tag.rsplit("}", 1)[-1] not in {"item", "entry"}:
            continue
        link = ""
        for child in item:
            if child.tag.rsplit("}", 1)[-1] == "link":
                if child.get("rel", "alternate") == "alternate":
                    link = child.get("href") or (child.text or "").strip()
                    if link:
                        break
        link = urljoin(forum["url"], link) if link else ""
        identifier = _child_text(item, ["guid", "id"]) or link
        if not identifier:
            continue
        post = _post(
            f"rss:{host}:" + sha256(identifier.encode("utf-8")).hexdigest(),
            _child_text(item, ["title"]),
            link,
            forum,
            _child_text(item, ["encoded", "description", "content", "summary"]),
            _child_text(item, ["pubDate", "published", "date", "updated"]),
        )
        if post:
            posts.append(post)
    return posts


def parse_v2ex(payload, forum):
    topics = json.loads(payload)
    if not isinstance(topics, list):
        raise ValueError("Expected a V2EX topic list")
    origin = urlsplit(forum["url"])
    posts = []
    for topic in topics:
        if not isinstance(topic, dict) or not isinstance(topic.get("id"), (int, str)):
            continue
        identifier = str(topic["id"])
        post = _post(
            f"v2ex:{origin.netloc}:{identifier}",
            topic.get("title"),
            topic.get("url") or urljoin(forum["url"], "/t/" + quote(identifier, safe="")),
            forum,
            topic.get("content") or topic.get("content_rendered") or "",
            topic.get("created"),
        )
        if post:
            posts.append(post)
    return posts


def parse_linuxdo(payload, forum):
    data = json.loads(payload)
    topic_list = data.get("topic_list") if isinstance(data, dict) else None
    topics = topic_list.get("topics") if isinstance(topic_list, dict) else None
    if not isinstance(topics, list):
        raise ValueError("Expected a Discourse topic_list.topics list")
    origin = urlsplit(forum["url"])
    posts = []
    for topic in topics:
        if not isinstance(topic, dict) or not isinstance(topic.get("id"), (int, str)):
            continue
        category = forum.get("category_id")
        if category is not None and str(topic.get("category_id")) != str(category):
            continue
        identifier = quote(str(topic["id"]), safe="")
        slug = quote(str(topic.get("slug") or "topic"), safe="")
        post = _post(
            f"linuxdo:{origin.netloc}:{topic['id']}",
            topic.get("title"),
            urljoin(forum["url"], f"/t/{slug}/{identifier}"),
            forum,
            topic.get("excerpt") or topic.get("description") or "",
            topic.get("created_at"),
        )
        if post:
            posts.append(post)
    return posts


def _fetch(forum, parser, url=None):
    try:
        request = Request(
            url or forum["url"],
            headers={"User-Agent": USER_AGENT, "Accept": "application/json, application/xml, text/xml, */*"},
        )
        with urlopen(request, timeout=TIMEOUT) as response:
            if response.status != 200:
                raise ValueError("Non-200 feed response")
            payload = response.read()
        return parser(payload, forum)
    except Exception as error:
        logger.warning("Could not fetch %s (%s); skipping source", forum.get("name", "source"), type(error).__name__)
        return []


def fetch_rss(forum):
    return _fetch(forum, parse_rss)


def fetch_v2ex(forum):
    return _fetch(forum, parse_v2ex)


def fetch_linuxdo(forum):
    try:
        category_id = forum.get("category_id")
        category_slug = forum.get("category_slug")
        url = forum["url"]
        if category_id is not None or category_slug:
            parsed = urlsplit(url)
            category = "/".join(
                quote(str(value), safe="")
                for value in (category_slug, category_id)
                if value is not None and str(value)
            )
            listing = "top" if parsed.path.rstrip("/").endswith("top.json") else "latest"
            url = urlunsplit((parsed.scheme, parsed.netloc, f"/c/{category}/l/{listing}.json", parsed.query, ""))
        return _fetch(forum, parse_linuxdo, url)
    except Exception as error:
        logger.warning("Could not fetch Linux Do (%s); skipping source", type(error).__name__)
        return []


def fetch_source(forum):
    fetchers = {"rss": fetch_rss, "v2ex": fetch_v2ex, "linuxdo": fetch_linuxdo}
    fetch = fetchers.get(forum.get("type"))
    if fetch is None:
        logger.warning("Unsupported source type; skipping source")
        return []
    return fetch(forum)
