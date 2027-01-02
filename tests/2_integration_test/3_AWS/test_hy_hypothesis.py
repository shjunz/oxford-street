"""
test_hy_hypothesis.py - Integration tests of oxs.agent_hypothesis.workflow_hy: research_hypothesis (HY1–HY3) with the three agents.
"""

# %%
# Imports
import json
import re
from datetime import date, datetime, timezone

import pytest

pytest.importorskip("langgraph", reason="needs the agent extra")

from oxs.agent_hypothesis import review, workflow_hy
from oxs.agent_hypothesis.common import llm
from oxs.etl import paths
from oxs.etl.extraction.news import extract_news
from oxs.etl.extraction.news.fed.extract_fed import FedNews
from tests.fakes import FakeBedrock
from tests.schema_check import schema_errors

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

A1, A2 = _article("a1"), _article("a2", "New board member appointed.")

# Run ids 20261228T230001Z, 20261228T230002Z, ... so that runs in the same second do not share one
@pytest.fixture(autouse=True)
def run_ids(monkeypatch):
    """
    Give every run its own id.
    """

    numbers = iter(range(1, 60))
    monkeypatch.setattr(workflow_hy, "run_id", lambda: f"20261228T2300{next(numbers):02d}Z")

# The day's news downloaded by data_update_fed
@pytest.fixture
def downloaded(data_dir):
    """
    A1 and A2 saved as the news of TODAY.
    """

    extract_news.save(FedNews(), TODAY, {"press_all": [A1, A2], "speeches": []}, False)

# Summary answer for the articles of the request, by their ref: a1 relevant, a2 not
def _summaries(request):
    """
    Summaries that mark the article titled a1 as relevant.
    """

    blocks = request["messages"][0]["content"][0]["text"].split("\n---\n")
    items = []
    for block in blocks:
        ref, title = block.split("\n")[0][len("ref: "):], block.split("\n")[1]
        relevant = title.endswith(" a1")
        items.append({"ref": ref, "relevant": relevant, "summary": "The FOMC held rates at 4%." if relevant else ""})
    return {"summaries": items}

# One hypothesis item as the model gives it, citing articles by ref
def _hypothesis(cited=("N1",), instruments=("MES",)):
    """
    Hypothesis the model gives, without an id.
    """

    return {"economic_logic": "Held rates support equities.", "mechanism": "Lower discount rate, higher valuations.",
            "instruments": list(instruments), "expected_direction": "up", "horizon_days": 5,
            "cited_news_ids": list(cited)}

# Tools offered by one request
def _offered(request):
    """
    Names of the tools one request offers.
    """

    return [t["toolSpec"]["name"] for t in request["toolConfig"]["tools"]]

# Fake Bedrock: summary batches get _summaries (or `summaries`); the supervisor proposes, criticises and finishes;
# the critic accepts every hypothesis; the hypothesis agent records `hypotheses` at once (or answers with `agent`,
# a list of turns, round by round)
def _client(hypotheses=None, summaries=_summaries, agent=None):
    """
    Fake client that answers the summary requests and the three agents.
    """

    rounds = iter(agent or [[("record_hypotheses", {"hypotheses": [_hypothesis()] if hypotheses is None else hypotheses})]])
    moves = iter(["propose", "criticise", "finish"])

    # The next turn of whoever asks, known from the tools the request offers
    def answer(request):
        offered = _offered(request)
        if offered == ["record_summaries"]:
            return [("record_summaries", summaries(request))]
        if "next_move" in offered:
            return [("next_move", {"move": next(moves), "instructions": ""})]
        if "record_critiques" in offered:
            ids = re.findall(r'"hypothesis_id": "([^"]+)"', request["messages"][0]["content"][0]["text"])
            return [("record_critiques", {"critiques": [{"hypothesis_id": i, "verdict": "accept", "reason": "sound"}
                                                        for i in ids]})]
        turn = next(rounds, [])
        if isinstance(turn, Exception):
            raise turn
        return turn
    return FakeBedrock([answer] * 30)

# Tools offered by each request
def _tools(client):
    """
    Names of the tools each request offers.
    """

    return [_offered(r) for r in client.requests]

# Run files of one day, oldest first
def _runs(day=TODAY):
    """
    Run files of a day, oldest first.
    """

    return [json.loads(p.read_text()) for p in sorted((paths.HYPOTHESIS_DIR / f"date={day}").glob("*.json"))]

# Summary rows of the day
def _summary_rows():
    """
    NewsSummary rows of TODAY.
    """

    return [json.loads(line) for line in paths.news_summary_path(TODAY).read_text().splitlines()]

# Requests of the hypothesis agent
def _asked(client):
    """
    Requests that offer record_hypotheses.
    """

    return [r for r in client.requests if "record_hypotheses" in _offered(r)]

# User message of the hypothesis agent's first request
def _message(client):
    """
    Text of the first message the hypothesis agent got.
    """

    return _asked(client)[0]["messages"][0]["content"][0]["text"]

# %%
# Workflow

def test_run_summarises_and_proposes(downloaded):
    """
    One run asks for the summaries, then the three agents take turns; both
    files match their schemas, the hypothesis gets the day's first id and the
    critic's verdict, and the run file counts every agent's rounds.
    """

    client = _client()
    hypotheses = workflow_hy.research_hypothesis(TODAY, client)
    last = [tools[-1] for tools in _tools(client)]
    assert last == ["record_summaries", "next_move", "record_hypotheses", "next_move", "record_critiques", "next_move"]
    assert [(h["hypothesis_id"], h["critique"]["verdict"]) for h in hypotheses] == [("2026-12-28-01", "accept")]
    rows = _summary_rows()
    assert [(r["news_id"], r["relevant"]) for r in rows] == [(A1["news_id"], True), (A2["news_id"], False)]
    assert all(schema_errors("news-summary", r) == [] for r in rows)
    run, = _runs()
    assert schema_errors("economic-hypothesis", run) == []
    assert run["proposed"] and not run["capped"] and run["cost_usd"] > 0 and run["hypotheses"] == hypotheses
    assert run["engine"] == "langgraph" and run["rounds"] == 5

def test_hypothesis_message_has_only_relevant_news(downloaded):
    """
    The agent's first message lists the relevant summaries, not the others.
    """

    client = _client()
    workflow_hy.research_hypothesis(TODAY, client)
    assert "title: T a1" in _message(client) and "T a2" not in _message(client)

def test_bad_hypotheses_are_dropped(downloaded):
    """
    A hypothesis citing an article that is not relevant today, or naming an
    instrument not in config.yaml, is dropped; the kept one is numbered 01.
    """

    hypotheses = workflow_hy.research_hypothesis(TODAY, _client([
        _hypothesis(cited=["S2"]), _hypothesis(instruments=["ES"]), _hypothesis()]))
    assert [h["hypothesis_id"] for h in hypotheses] == ["2026-12-28-01"]
    assert hypotheses[0]["cited_news_ids"] == [A1["news_id"]]

def test_second_run_only_fills_gaps(downloaded):
    """
    Run again on the same day: the articles already summarised and the
    hypotheses already proposed are not asked again.
    """

    workflow_hy.research_hypothesis(TODAY, _client())
    again = _client()
    assert workflow_hy.research_hypothesis(TODAY, again) == [] and again.requests == []
    assert len(_runs()) == 2 and len(_summary_rows()) == 2

def test_new_relevant_news_is_proposed_again(downloaded):
    """
    News that arrives after the day's hypotheses are proposed gets its own
    request with only the new summaries; the ids go on from the earlier ones.
    """

    workflow_hy.research_hypothesis(TODAY, _client())
    extract_news.save(FedNews(), TODAY, {"press_all": [_article("a3")], "speeches": []}, False)
    client = _client(summaries=lambda r: {"summaries": [{"ref": "N1", "relevant": True, "summary": "QT ends."}]})
    hypotheses = workflow_hy.research_hypothesis(TODAY, client)
    assert [h["hypothesis_id"] for h in hypotheses] == ["2026-12-28-02"]
    assert hypotheses[0]["cited_news_ids"] == ["https://fed.test/a3.htm"]
    assert "T a3" in _message(client) and "T a1" not in _message(client)

def test_daily_limit_counts_earlier_runs(downloaded):
    """
    With the day's limit already spent by an earlier run, nothing is asked
    and the run file says capped.
    """

    folder = paths.HYPOTHESIS_DIR / "date=2026-12-28"
    folder.mkdir(parents=True)
    (folder / "20261228T200000Z.json").write_text(json.dumps({
        "run_id": "20261228T200000Z", "trading_day": "2026-12-28", "created_at": "2026-12-28T20:00:00Z",
        "model": "amazon.nova-micro-v1:0", "prompt_version": "v1", "cost_usd": llm.load_config()["daily_limit_usd"],
        "capped": True, "proposed": False, "hypotheses": []}))
    client = _client()
    assert workflow_hy.research_hypothesis(TODAY, client) == [] and client.requests == []
    run, = [r for r in _runs() if r["run_id"] != "20261228T200000Z"]
    assert run["capped"] and not run["proposed"] and run["cost_usd"] == 0

def test_no_relevant_news_asks_no_hypotheses(data_dir):
    """
    Without relevant news no agent is started; the run counts as
    proposed so a later run does not ask either.
    """

    extract_news.save(FedNews(), TODAY, {"press_all": [A2], "speeches": []}, False)
    client = _client()
    assert workflow_hy.research_hypothesis(TODAY, client) == []
    assert _tools(client) == [["record_summaries"]] and _runs()[0]["proposed"] and _runs()[0]["rounds"] == 0

def test_failed_call_still_records_the_cost(downloaded):
    """
    When an agent round fails the error goes up, but the summaries and the
    run file with the cost already spent are saved.
    """

    client = _client(agent=[RuntimeError("ThrottlingException")])
    with pytest.raises(llm.LlmError, match="ThrottlingException"):
        workflow_hy.research_hypothesis(TODAY, client)
    run, = _runs()
    assert not run["proposed"] and run["cost_usd"] > 0 and len(_summary_rows()) == 2

def test_run_event_counts_checks_and_reviews(downloaded, monkeypatch):
    """
    The run's hypothesis event counts the model's answers checked and dropped (a summary with a ref not in the
    request, hypotheses that fail their checks) and the reviews of the earlier hypotheses read in HY1.
    """

    extract_news.save(FedNews(), EARLIER, {"press_all": [A1], "speeches": []}, False)
    earlier, = workflow_hy.research_hypothesis(EARLIER, _client())
    review.review(earlier["hypothesis_id"], "adopted", None, "qr", datetime(2026, 12, 24, 9, tzinfo=timezone.utc))
    events = []
    monkeypatch.setattr(workflow_hy, "print_event", lambda kind, fields: events.append((kind, fields)))

    # Summaries with one ref that was not in the request
    def summaries(request):
        answer = _summaries(request)
        return {"summaries": [*answer["summaries"], {"ref": "N9", "relevant": True, "summary": "Not asked."}]}

    workflow_hy.research_hypothesis(TODAY, _client([_hypothesis(cited=["S2"]), _hypothesis()], summaries))
    (kind, event), = events
    assert kind == workflow_hy.RESEARCH
    assert (event["summaries_checked"], event["summaries_invalid"]) == (3, 1)
    assert (event["hypotheses_checked"], event["hypotheses_invalid"]) == (2, 1)
    assert (event["adopted"], event["rejected"], event["pending"]) == (1, 0, 0)

def test_earlier_hypotheses_and_reviews_are_shown(downloaded):
    """
    The agent's past_hypotheses tool gives the earlier hypotheses with their
    latest review, so a rejected one is not proposed again.
    """

    extract_news.save(FedNews(), EARLIER, {"press_all": [A1], "speeches": []}, False)
    earlier, = workflow_hy.research_hypothesis(EARLIER, _client())
    review.review(earlier["hypothesis_id"], "rejected", "already priced in", "qr",
                  datetime(2026, 12, 24, 9, tzinfo=timezone.utc))
    client = _client(agent=[[("past_hypotheses", {"status": "rejected"})],
                            [("record_hypotheses", {"hypotheses": []})]])
    workflow_hy.research_hypothesis(TODAY, client)
    result = json.loads(_asked(client)[1]["messages"][-1]["content"][0]["toolResult"]["content"][0]["text"])
    assert [(h["hypothesis_id"], h["reason"]) for h in result["hypotheses"]] == [(earlier["hypothesis_id"], "already priced in")]
    # Supervisor, two rounds of the hypothesis agent, supervisor; then the work finishes without a hypothesis to judge
    assert _runs()[-1]["rounds"] == 4

def test_left_out_articles_are_asked_again(data_dir):
    """
    Articles the model leaves out are asked again in the same run, in
    smaller requests; one it never answers is counted, and nothing more is
    sent once every article has a summary.
    """

    articles = [{**_article(f"b{i}"), "body": f"text {i}"} for i in range(12)]

    # Answers only the last article of a request with several, as Nova Micro did on 2026-12-28; never b0
    def answer(request):
        blocks = request["messages"][0]["content"][0]["text"].split("\n---\n")
        if len(blocks) == 1 and "text 0" in blocks[0]:
            return [("record_summaries", {"summaries": []})]
        return [("record_summaries", {"summaries": [{"ref": f"N{len(blocks)}", "relevant": False, "summary": ""}]})]

    client = FakeBedrock([answer] * 40)
    calls = llm.Llm(llm.load_config(), TODAY, 0.0, client)
    rows = workflow_hy.summarise(calls, articles, "20261228T230000Z")
    assert [r["news_id"] for r in rows] == [a["news_id"] for a in articles[1:]]
    # 12 articles: 2 requests of up to 10, 4 of up to 3 for the 10 left, 6 of 1 for the last
    assert len(client.requests) == 2 + 4 + 6
    done = FakeBedrock([[("record_summaries", {"summaries": [{"ref": "N1", "relevant": False, "summary": ""}]})]] * 5)
    workflow_hy.summarise(llm.Llm(llm.load_config(), TODAY, 0.0, done), articles[:1], "20261228T230000Z")
    assert len(done.requests) == 1
