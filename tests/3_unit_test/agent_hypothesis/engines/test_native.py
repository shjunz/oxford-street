"""
test_native.py - Unit tests of the native engine and the desk: the hypothesis agent of HY2 and its tools.
"""

# %%
# Imports
from datetime import date

import pandas as pd
import pytest

from oxs.agent_hypothesis import workflow_hy
from oxs.agent_hypothesis.common import desk, llm
from oxs.agent_hypothesis.engines import native
from oxs.etl import gold
from oxs.etl.extraction.news import extract_news
from oxs.etl.extraction.news.fed.extract_fed import FedNews
from tests.fakes import FakeBedrock

# %%
# Helpers

TODAY = date(2026, 12, 28)
EARLIER = date(2026, 12, 23)

# One article of the Fed press_all feed
def _article(guid, body="Rates are unchanged."):
    """
    NewsArticle of 2026-12-28 as the bronze file has it.
    """

    return {"provider": "fed", "news_id": f"https://fed.test/{guid}.htm", "feed": "press_all", "title": f"T {guid}",
            "link": f"https://fed.test/{guid}.htm", "category": "Monetary Policy",
            "published_at": "2026-12-28T19:00:00Z", "body": body, "body_bytes": len(body.encode()),
            "downloaded_at": "2026-12-28T22:45:00Z"}

A1, A2 = _article("a1"), _article("a2", "Balance sheet runoff ends.")

# Relevant summary row of one article
def _summary(article, text):
    """
    NewsSummary row of a relevant article.
    """

    return {"provider": "fed", "news_id": article["news_id"], "run_id": "20261228T230000Z", "relevant": True,
            "summary": text, "model": "amazon.nova-micro-v1:0", "prompt_version": "v3"}

S1, S2 = _summary(A1, "The FOMC held rates at 4%."), _summary(A2, "QT ends in March.")

# One hypothesis item as the model gives it, citing articles by ref
def _hypothesis(cited=("N1",), instruments=("MES",)):
    """
    Hypothesis the model gives, without an id.
    """

    return {"economic_logic": "Held rates support equities.", "mechanism": "Lower discount rate, higher valuations.",
            "instruments": list(instruments), "expected_direction": "up", "horizon_days": 5,
            "cited_news_ids": list(cited)}

# An agent over S1 and S2 answered by a script of turns
def _agent(turns, config=None, past=(), first_number=1):
    """
    The agent and its fake client, answered by a script of turns.
    """

    client = FakeBedrock(turns)
    calls = llm.Llm(config or llm.load_config(), TODAY, 0.0, client, "20261228T230001Z")
    bot = native.Agent(calls, TODAY, [S1, S2], {A1["news_id"]: A1, A2["news_id"]: A2}, list(past), first_number,
                      "20261228T230001Z")
    return bot, client

# Tool results the model got before request i
def _results(client, i):
    """
    Tool results in the last message of request i.
    """

    return [c["toolResult"] for c in client.requests[i]["messages"][-1]["content"]]

# Turn that ends the agent at once
DONE = [("record_hypotheses", {"hypotheses": []})]

# %%
# Rounds

def test_agent_starts_from_the_summaries_and_records(data_dir):
    """
    The first message lists today's relevant articles by ref with their
    summaries; after reading N1 the agent records a hypothesis that cites
    the article's news_id and gets the next id of the day.
    """

    bot, client = _agent([[("read_articles", {"refs": ["N1"]})], [("record_hypotheses", {"hypotheses": [_hypothesis()]})]],
                         first_number=3)
    hypotheses = bot.work()
    opening = client.requests[0]["messages"][0]["content"][0]["text"]
    assert "ref: N1\ntitle: T a1" in opening and "summary: QT ends in March." in opening
    assert [h["hypothesis_id"] for h in hypotheses] == ["2026-12-28-03"]
    assert hypotheses[0]["cited_news_ids"] == [A1["news_id"]]
    read, = _results(client, 1)
    assert read["content"][0]["json"] == {"articles": [{"ref": "N1", "title": "T a1", "text": A1["body"]}], "not_read": []}
    assert (bot.rounds, bot.tool_calls) == (2, 2)

def test_bad_hypotheses_are_dropped(data_dir):
    """
    A hypothesis citing a ref that is not today's, or naming an instrument
    not in config.yaml, is dropped; the kept one is numbered 01.
    """

    bot, _ = _agent([[("record_hypotheses", {"hypotheses": [
        _hypothesis(cited=["N9"]), _hypothesis(instruments=["ES"]), _hypothesis(cited=["N2"])]})]])
    hypotheses = bot.work()
    assert [(h["hypothesis_id"], h["cited_news_ids"]) for h in hypotheses] == [("2026-12-28-01", [A2["news_id"]])]

def test_last_round_may_only_record_hypotheses(data_dir):
    """
    At max_rounds the request offers only record_hypotheses and names it in
    toolChoice.
    """

    config = {**llm.load_config(), "max_rounds": 2}
    bot, client = _agent([[("read_articles", {"refs": ["N1"]})], DONE], config)
    assert bot.work() == [] and bot.rounds == 2
    assert client.choices() == [{"any": {}}, {"tool": {"name": "record_hypotheses"}}]
    assert [t["toolSpec"]["name"] for t in client.requests[1]["toolConfig"]["tools"]] == ["record_hypotheses"]

def test_daily_limit_stops_the_agent(data_dir):
    """
    When the day's limit is reached before record_hypotheses, work returns
    None and the run is capped.
    """

    config = {**llm.load_config(), "daily_limit_usd": 0.0}
    bot, client = _agent([DONE], config)
    assert bot.work() is None and bot.llm.capped and client.requests == []

def test_texts_are_dropped_near_the_input_limit(data_dir):
    """
    When the conversation would pass max_input_tokens, the texts read so far
    are replaced by DROPPED before the next round.
    """

    articles = {A1["news_id"]: {**A1, "body": "x" * 14000}, A2["news_id"]: A2}
    client = FakeBedrock([[("read_articles", {"refs": ["N1"]})], DONE])
    config = {**llm.load_config(), "max_input_tokens": 6000}
    bot = native.Agent(llm.Llm(config, TODAY, 0.0, client), TODAY, [S1, S2], articles, [])
    bot.work()
    read, = _results(client, 1)
    assert read["content"][0]["json"]["articles"][0]["text"] == desk.DROPPED

def test_tool_errors_go_back_to_the_model(data_dir):
    """
    A call to an unknown article, tool or instrument comes back as an error
    result and the run goes on.
    """

    bot, client = _agent([[("read_articles", {"refs": ["N9"]}), ("delete_everything", {}),
                           ("price_history", {"instrument": "ES", "days": 30})], DONE])
    bot.work()
    unknown, missing, instrument = _results(client, 1)
    assert all(r["status"] == "error" for r in (unknown, missing, instrument))
    assert "N9" in unknown["content"][0]["text"] and "no tool" in missing["content"][0]["text"]
    assert [r["toolUseId"] for r in (unknown, missing, instrument)] == ["t1-0", "t1-1", "t1-2"]

def test_too_many_articles_in_one_read(data_dir):
    """
    Refs past max_read_articles are not read and come back as not_read.
    """

    config = {**llm.load_config(), "max_read_articles": 1}
    bot, client = _agent([[("read_articles", {"refs": ["N1", "N2"]})], DONE], config)
    bot.work()
    result, = _results(client, 1)
    assert [a["ref"] for a in result["content"][0]["json"]["articles"]] == ["N1"]
    assert result["content"][0]["json"]["not_read"] == ["N2"]

def test_model_without_a_tool_fails(data_dir):
    """
    A round answered with text only raises LlmError.
    """

    bot, _ = _agent([[]])
    with pytest.raises(llm.LlmError, match="without a tool"):
        bot.work()

# %%
# Tools

def test_past_hypotheses_filters_by_status(data_dir):
    """
    past_hypotheses gives the earlier hypotheses with their review, only of
    the status asked for.
    """

    past = [{**_hypothesis(), "hypothesis_id": "2026-12-23-01", "trading_day": "2026-12-23", "status": "rejected",
             "reason": "already priced in"},
            {**_hypothesis(), "hypothesis_id": "2026-12-23-02", "trading_day": "2026-12-23", "status": "pending",
             "reason": ""}]
    bot, client = _agent([[("past_hypotheses", {"status": "rejected"})], DONE], past=past)
    bot.work()
    found, = _results(client, 1)
    item, = found["content"][0]["json"]["hypotheses"]
    assert (item["hypothesis_id"], item["reason"]) == ("2026-12-23-01", "already priced in")

def test_search_news_finds_earlier_summaries(data_dir, monkeypatch):
    """
    search_news returns the relevant summaries of the days before, filtered
    by keyword.
    """

    monkeypatch.setattr(workflow_hy, "run_id", lambda: "20261223T230000Z")
    monkeypatch.setattr(workflow_hy, "load_config", lambda: {**llm.load_config(), "engine": "native"})
    extract_news.save(FedNews(), EARLIER, {"press_all": [A1], "speeches": []}, False)
    workflow_hy.research_hypothesis(EARLIER, FakeBedrock([
        [("record_summaries", {"summaries": [{"ref": "N1", "relevant": True, "summary": "The FOMC held rates."}]})], DONE]))
    bot, client = _agent([[("search_news", {"days": 10, "keyword": "fomc"}),
                           ("search_news", {"days": 10, "keyword": "oil"})], DONE])
    bot.work()
    hit, miss = _results(client, 1)
    assert hit["content"][0]["json"]["news"] == [{"date": "2026-12-23", "title": "T a1",
                                                   "published_at": "2026-12-28T19:00:00Z",
                                                   "summary": "The FOMC held rates."}]
    assert miss["content"][0]["json"]["news"] == []

def test_price_history_reads_gold(data_dir):
    """
    price_history reads the continuous contract's daily closes from the gold
    and their change.
    """

    instrument = {"instrument_id": "CONTFUT:MES:CME", "sec_type": "CONTFUT", "symbol": "MES", "exchange": "CME"}
    days = pd.to_datetime(["2026-12-23", "2026-12-24"]).tz_localize("UTC") + pd.Timedelta(hours=22)
    bars = pd.DataFrame([{"instrument_id": "CONTFUT:MES:CME", "timestamp": d, "provider": "test", "close": c,
                          "volume": 1.0} for d, c in zip(days, (100.0, 102.0))]).assign(
        known_from=pd.Timestamp("2026-12-25", tz="UTC"),
        **{f: 1.0 for f in ("open", "high", "low", "close_raw", "close_adj")})
    with gold.gold_lock("test"):
        gold.update_table("instrument", pd.DataFrame([instrument]), [])
        gold.update_table("daily_bar", bars, [])
    bot, client = _agent([[("price_history", {"instrument": "MES", "days": 30})], DONE])
    bot.work()
    mes, = _results(client, 1)
    assert mes["content"][0]["json"] == {"instrument": "MES", "change_pct": 2.0, "closes": [
        {"date": "2026-12-23", "close": 100.0}, {"date": "2026-12-24", "close": 102.0}]}
