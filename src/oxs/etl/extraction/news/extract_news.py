'''
extract_news.py - News extraction (steps FN1, FN2) through the NewsSource of
one news provider (fed/extract_fed.py FedNews), run in order by
oxs.etl.workflow.workflow_fn.

    FN1 download  the source's RSS feeds, then the page of every article not
                  downloaded before, taking its text; stop for the day at
                  DAILY_LIMIT bytes
    FN2 save      the articles with their text into
                  providers/{provider}/bronze/news/ (deleted after 15 days,
                  AD-62), one file per feed and download date with its
                  DownloadRecord; every field but the text into the news index
                  research/news/date={YYYY-MM-DD}/index.jsonl (kept)

No IB Gateway. An article whose page cannot be read is left for the next run;
a feed that cannot be read stops the run.
'''

# %%
# Imports
import json
import time
import urllib.request
from datetime import date, datetime, timezone
from typing import Protocol
from zoneinfo import ZoneInfo

from oxs.etl.paths import NEWS_DIR, bronze_path, news_index_path
from oxs.runtime import storage

# %%
# Constants

# The one dataset of a news provider
DATASET = "news"

# Most UTF-8 bytes of article text downloaded per day (AD-62)
DAILY_LIMIT = 1_000_000

# The download date is the date in Chicago, where the schedule runs
TIMEZONE = ZoneInfo("America/Chicago")

# HTTP: who is asking, how long to wait, and the pause before each article page
USER_AGENT = "oxs-news/1.0"
REQUEST_TIMEOUT = 30
PAUSE_SECONDS = 0.5

# Fields of a news index line: every NewsArticle field but the text (RES-1)
INDEX_FIELDS = ("provider", "news_id", "feed", "title", "link", "category", "published_at", "body_bytes",
                "downloaded_at")

# Module that writes the files
PRODUCER = "oxs.etl.extraction.news.extract_news"

# %%
# News Source

# What the download steps need from one news provider
class NewsSource(Protocol):
    """
    Feeds and article pages of one news provider. FedNews implements it; see
    it for the full docstrings.
    """

    provider: str
    feeds: dict[str, str]

    def parse_feed(self, feed: str, xml: bytes) -> list[dict]:
        """
        Articles of one feed, without their text, in the feed's order.
        """

    def article_text(self, html: str) -> str:
        """
        Text of one article page.
        """

# %%
# HTTP

# One HTTP GET
def http_get(url):
    """
    Body of one HTTP GET.

    Parameters
    ----------
    url : str
        Address.

    Returns
    -------
    body : bytes
        Response body.

    Raises
    ------
    OSError
        If the request failed or the answer is not 2xx (urllib.error.URLError).
    """

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
        return response.read()

# %%
# Saved News

# Rows of a JSON Lines file
def _read_lines(path):
    """
    Rows of a JSON Lines file; empty if it does not exist.

    Parameters
    ----------
    path : Path
        File.

    Returns
    -------
    rows : list of dict
        One per line.
    """

    body, _ = storage.read(path)

    return [json.loads(line) for line in (body or b"").decode().splitlines() if line.strip()]

# Rows as JSON Lines
def _lines(rows):
    """
    Rows as JSON Lines text.

    Parameters
    ----------
    rows : list of dict
        Rows.

    Returns
    -------
    text : str
        One JSON object per line.
    """

    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)

# Articles in the news indexes of earlier downloads
def known_ids(since):
    """
    news_id of every article in the news indexes from a download date on.

    Parameters
    ----------
    since : datetime.date
        First download date to read: an item of the feeds can only have been
        downloaded on or after the day it was published.

    Returns
    -------
    ids : set of str
        news_id already downloaded.
    """

    files = [f for f in storage.list_files(NEWS_DIR, "date=*/index.jsonl")
             if f.parent.name >= f"date={since:%Y-%m-%d}"]
    ids = set()
    for body, _ in storage.read_many(files):
        ids |= {json.loads(line)["news_id"] for line in (body or b"").decode().splitlines() if line.strip()}

    return ids

# Bronze file of one feed and date
def bronze_file(provider, download_date, feed):
    """
    Bronze file of one feed's articles downloaded on one date.

    Parameters
    ----------
    provider : str
        News provider.
    download_date : datetime.date
        Download date.
    feed : str
        Feed name.

    Returns
    -------
    path : Path
        providers/{provider}/bronze/news/{YYYYMMDD}_feed={feed}.jsonl.
    """

    return bronze_path(provider, DATASET, download_date, {"feed": feed}, ".jsonl")

# %%
# Download

# Download the new articles of every feed
def download(source, today, get=http_get, pause=PAUSE_SECONDS):
    """
    FN1 The new articles of every feed with their text, in feed order, until
    the day's text reaches DAILY_LIMIT, counting the articles already
    downloaded today.

    Parameters
    ----------
    source : NewsSource
        News provider, e.g. FedNews.
    today : datetime.date
        Download date.
    get : callable
        url -> response body; http_get, or a fake in tests.
    pause : float
        Seconds to wait before each article page.

    Returns
    -------
    articles : dict
        Feed name -> new articles (NewsArticle rows with body).
    used : int
        Bytes of text downloaded today, earlier runs of the day included.
    capped : bool
        True if an article was left out because of DAILY_LIMIT.

    Raises
    ------
    OSError
        If a feed cannot be read.
    """

    items = {feed: source.parse_feed(feed, get(url)) for feed, url in source.feeds.items()}
    published = [a["published_at"][:10] for feed in items.values() for a in feed]
    seen = known_ids(min(date.fromisoformat(min(published)), today) if published else today)
    used = sum(r["body_bytes"] for feed in source.feeds for r in _read_lines(bronze_file(source.provider, today, feed)))

    articles = {feed: [] for feed in source.feeds}
    capped = False
    for feed, feed_items in items.items():
        for item in feed_items:
            if item["news_id"] in seen:
                continue
            if used >= DAILY_LIMIT:
                capped = True
                break
            time.sleep(pause)
            try:
                text = source.article_text(get(item["link"]).decode("utf-8", errors="replace"))
            except OSError as error:
                print(f"FN1 {item['link']}: not read ({error}); left for the next run")
                continue
            size = len(text.encode())
            if used + size > DAILY_LIMIT:
                capped = True
                break
            used += size
            seen.add(item["news_id"])
            downloaded_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            articles[feed].append({**item, "body": text, "body_bytes": size, "downloaded_at": downloaded_at})
        if capped:
            break

    return articles, used, capped

# Save the day's articles
def save(source, today, articles, capped):
    """
    FN2 Append the new articles to the day's bronze file of each feed, with
    its DownloadRecord, and to the day's news index.

    Parameters
    ----------
    source : NewsSource
        News provider the articles came from.
    today : datetime.date
        Download date.
    articles : dict
        Feed name -> new articles, as download returns them.
    capped : bool
        True if the day's downloads stopped at DAILY_LIMIT; written in the
        DownloadRecord of each feed saved.

    Returns
    -------
    count : int
        New articles saved.
    """

    new = [a for feed in source.feeds for a in articles[feed]]
    if not new:
        return 0

    for feed in source.feeds:
        if not articles[feed]:
            continue
        path = bronze_file(source.provider, today, feed)
        rows = _read_lines(path) + articles[feed]
        storage.save(path, _lines(rows), PRODUCER)
        record = {"provider": source.provider, "table": DATASET, "filters": {"feed": feed}, "columns": None,
                  "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "articles": len(rows), "body_bytes": sum(r["body_bytes"] for r in rows), "capped": capped}
        storage.save(path.with_suffix(".json"), json.dumps(record, indent=2), PRODUCER)

    index = news_index_path(today)
    rows = _read_lines(index) + [{k: a[k] for k in INDEX_FIELDS} for a in new]
    storage.save(index, _lines(rows), PRODUCER)

    return len(new)
