'''
extract_fed.py - The Federal Reserve Board as a news source: its RSS feeds
and how to read an article page. FedNews is the NewsSource that
oxs.etl.extraction.news.extract_news downloads through (steps FN1, FN2).

The Board's website content is in the public domain; the source is the Board.
No login and no API key.
'''

# %%
# Imports
import xml.etree.ElementTree as ET
from datetime import timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser

# %%
# Constants

# This provider
PROVIDER = "fed"

# RSS feeds, in download order: feed name -> address (AD-62)
FEEDS = {
    "press_all": "https://www.federalreserve.gov/feeds/press_all.xml",
    "speeches": "https://www.federalreserve.gov/feeds/speeches.xml",
}

# id of the HTML element that holds an article's text
ARTICLE_ID = "article"

# Elements without an end tag, which do not open a level
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

# %%
# Feeds

# Items of one RSS feed
def parse_feed(feed, xml):
    """
    Articles of one RSS feed, without their text, in the feed's order.

    Parameters
    ----------
    feed : str
        Feed name, a key of FEEDS.
    xml : bytes
        RSS document.

    Returns
    -------
    articles : list of dict
        provider, news_id (the guid, else the link), feed, title, link,
        category and published_at (UTC, ISO 8601) per item.

    Examples
    --------
    >>> rss = (b"<rss><channel><item><title>FOMC statement</title>"
    ...        b"<link>https://www.federalreserve.gov/a.htm</link><category>Monetary Policy</category>"
    ...        b"<pubDate>Wed, 09 Dec 2026 19:00:00 GMT</pubDate></item></channel></rss>")
    >>> item, = parse_feed("press_all", rss)
    >>> item["news_id"], item["published_at"]
    ('https://www.federalreserve.gov/a.htm', '2026-12-09T19:00:00Z')
    """

    articles = []
    for item in ET.fromstring(xml).iter("item"):
        link = (item.findtext("link") or "").strip()
        published = parsedate_to_datetime(item.findtext("pubDate")).astimezone(timezone.utc)
        articles.append({
            "provider": PROVIDER,
            "news_id": (item.findtext("guid") or link).strip(),
            "feed": feed,
            "title": (item.findtext("title") or "").strip(),
            "link": link,
            "category": (item.findtext("category") or "").strip(),
            "published_at": published.strftime("%Y-%m-%dT%H:%M:%SZ"),
        })

    return articles

# %%
# Article Text

# Text of the element with id="article"
class _ArticleText(HTMLParser):
    """
    Collects the text inside the element whose id is ARTICLE_ID.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        """
        Enter the article element, or go one level deeper inside it.

        Parameters
        ----------
        tag : str
            Tag name in lower case.
        attrs : list of tuple
            (name, value) of each attribute.

        Returns
        -------
        None
        """
        if self.depth:
            self.depth += tag not in VOID_TAGS
        elif dict(attrs).get("id") == ARTICLE_ID:
            self.depth = 1

    def handle_endtag(self, tag):
        """
        Go one level up inside the article element.

        Parameters
        ----------
        tag : str
            Tag name in lower case.

        Returns
        -------
        None
        """
        if self.depth and tag not in VOID_TAGS:
            self.depth -= 1

    def handle_data(self, data):
        """
        Keep the text inside the article element.

        Parameters
        ----------
        data : str
            Text between two tags.

        Returns
        -------
        None
        """
        if self.depth:
            self.parts.append(data)

# Text of one article page
def article_text(html):
    """
    Text of an article page's id="article" block, whitespace collapsed.

    Parameters
    ----------
    html : str
        Article page.

    Returns
    -------
    text : str
        The block's text; empty if the page has no such block.

    Examples
    --------
    >>> article_text('<div id="nav">Menu</div><div id="article"><p>Rates  are</p><br><p>unchanged.</p></div>')
    'Rates are unchanged.'
    """

    parser = _ArticleText()
    parser.feed(html)

    return " ".join(" ".join(parser.parts).split())

# %%
# News Source

# The Board as the news source of the download steps
class FedNews:
    """
    NewsSource of the Federal Reserve Board: the download steps of
    oxs.etl.extraction.news.extract_news call these, which call the
    functions of this module.
    """

    provider = PROVIDER
    feeds = FEEDS

    def parse_feed(self, feed, xml):
        """
        Articles of one RSS feed, without their text (parse_feed).
        """

        return parse_feed(feed, xml)

    def article_text(self, html):
        """
        Text of an article page's id="article" block (article_text).
        """

        return article_text(html)
