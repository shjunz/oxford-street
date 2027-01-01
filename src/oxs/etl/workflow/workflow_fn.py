'''
workflow_fn.py - Workflow_FN: the Federal Reserve Board news data update
(data_update_fed), steps FN1, FN2. The steps themselves are in
oxs.etl.extraction.news.extract_news, through FedNews
(oxs.etl.extraction.news.fed.extract_fed):

    FN1 download  extract_news.download: the RSS feeds press_all and
                  speeches, then the page of every article not downloaded
                  before; stop for the day at extract_news.DAILY_LIMIT bytes
    FN2 save      extract_news.save: the articles with their text into
                  providers/fed/bronze/news/ (deleted after 15 days, AD-62),
                  every field but the text into the news index
                  research/news/date={YYYY-MM-DD}/index.jsonl (kept)

No login, no API key and no IB Gateway.

Run:
    python -m oxs.etl.workflow.workflow_fn
'''

# %%
# Imports
import argparse
import sys
from datetime import datetime

from oxs.etl.extraction.news import extract_news
from oxs.etl.extraction.news.fed.extract_fed import PROVIDER, FedNews
from oxs.runtime.task import print_event, print_provider_metric, run_task
from oxs.runtime.timing import timed

# %%
# Data Update

# Nightly news data update entry point
def data_update_fed(today=None, get=extract_news.http_get, pause=extract_news.PAUSE_SECONDS):
    """
    The nightly Fed news update: steps FN1, FN2, then the day's text size and
    whether it hit the limit as the metrics NewsBytes and NewsCapped.

    Parameters
    ----------
    today : datetime.date or None
        Download date; the date in Chicago if None.
    get : callable
        url -> response body.
    pause : float
        Seconds to wait before each article page.

    Returns
    -------
    count : int
        New articles saved.

    Raises
    ------
    OSError
        If a feed cannot be read.
    """

    source = FedNews()
    today = today or datetime.now(extract_news.TIMEZONE).date()
    with timed("FN1 download"):
        articles, used, capped = extract_news.download(source, today, get, pause)
    with timed("FN2 save"):
        count = extract_news.save(source, today, articles, capped)
    print(f"FN1–FN2 {count} new articles, {used} bytes of text today{' (daily limit reached)' if capped else ''}")

    print_provider_metric(PROVIDER, "NewsBytes", used)
    print_provider_metric(PROVIDER, "NewsCapped", int(capped))
    print_event("news", {"provider": PROVIDER, "download_date": today.isoformat(), "new_articles": count,
                         **{f"{feed}_articles": len(articles[feed]) for feed in source.feeds},
                         "body_bytes": used, "capped": capped})

    return count

# Command line
def main(argv=None):
    """
    Run data_update_fed from the command line.

    Parameters
    ----------
    argv : list of str
        Arguments. sys.argv[1:] if None.

    Returns
    -------
    code : int
        Process exit code: 0 on success.
    """

    parser = argparse.ArgumentParser(description="Federal Reserve Board news data update (steps FN1, FN2)")
    argv = sys.argv[1:] if argv is None else argv
    parser.parse_args(argv)

    # Command the task runs
    def run():
        data_update_fed()

    return run_task(run, " ".join(["python -m oxs.etl.workflow.workflow_fn", *argv]), provider=PROVIDER)

if __name__ == "__main__":
    sys.exit(main())
