"""
workflow_hy.py - The oxs_hypothesis workflow (research_hypothesis): steps HY1–HY3.
"""

#     HY1 read     the day's news (news index and bronze text of every
#                  provider), its summaries so far, the earlier runs of the
#                  day and the hypotheses of the last lookback_days with
#                  their latest review
#     HY2 ask      Amazon Bedrock, in batches, which articles matter for the
#                  futures traded and a summary of each; then let the
#                  hypothesis agent (engines/native.py) propose at most max_hypotheses
#                  economic hypotheses citing them, in at most max_rounds rounds;
#                  with engine langgraph in config.yaml, a supervisor, a hypothesis
#                  and a critic agent do it (engines/graph.py)
#     HY3 save     the new summaries into research/news/date={day}/summary.jsonl
#                  and the run into research/hypothesis/date={day}/{run_id}.json
#
# The summaries are fixed in code: every article of the day, in batches, so
# none is skipped, and those the model leaves out are asked again; only
# proposing is left to the agent, which chooses its tools. A run again on the
# same day only summarises the articles without a summary, and proposes again
# only from the relevant summaries written after the day's last proposal. Every record is checked against its D3 schema. The
# model sees each article of a summary request as a short ref (N1, N2, ...)
# and answers with it, since it shortens long ids; the code maps the refs back
# to news_id.

# %%
# Imports
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from oxs.agent_hypothesis.common.llm import CHARS_PER_TOKEN, REQUEST_OVERHEAD_TOKENS, Llm, load_config, schema_errors
from oxs.agent_hypothesis.common.tracing import traced
from oxs.agent_hypothesis.engines.native import Agent
from oxs.etl.paths import (HYPOTHESIS_DIR, HYPOTHESIS_REVIEW_DIR, bronze_path, hypothesis_path, news_index_path,
                           news_summary_path)
from oxs.runtime import storage
from oxs.runtime.task import print_event, print_research_metric
from oxs.runtime.timing import timed

# %%
# Constants

# Research task name: the audit log's research field and the metrics' Research dimension
RESEARCH = "hypothesis"

# The trading day is the date in Chicago, where the schedule runs
TIMEZONE = ZoneInfo("America/Chicago")

# Dataset of the news in each provider's bronze
NEWS_DATASET = "news"

# Most articles per summary request, so the answer stays under max_output_tokens: first every article, then
# the ones the model left out, in smaller requests, since it leaves out fewer of a short list
BATCH_ARTICLES = (10, 3, 1)

# Module that writes the files
PRODUCER = "oxs.agent_hypothesis"

# Prompts; change them only together with prompt_version in config.yaml
SUMMARY_SYSTEM = """\
You read press releases, FOMC statements and speeches of the Federal Reserve Board for a futures \
trading desk. It trades {instruments}: US equity index, gold and crude oil futures.
For every article decide whether it could move these markets within a few weeks: monetary policy, \
interest rates, the balance sheet, inflation, employment, growth, financial stability, bank \
regulation with a market-wide effect, energy or commodities. Notices about one bank, personnel, \
events, surveys of no market interest and technical releases are not relevant.
For a relevant article write a factual summary of 2 to 4 sentences in English with the concrete \
decisions and numbers. For an article that is not relevant leave the summary empty.
Answer with the tool: one entry per article, with the article's ref exactly as given (N1, N2, ...)."""

# Tool of the summary request
SUMMARY_TOOL_NAME = "record_summaries"
SUMMARY_TOOL = {
    "type": "object",
    "properties": {
        "summaries": {
            "type": "array",
            "description": "One entry per article of the request",
            "items": {
                "type": "object",
                "properties": {
                    "ref": {"type": "string", "description": "ref of the article, exactly as given, e.g. N1"},
                    "relevant": {"type": "boolean", "description": "true if the article could move the futures traded"},
                    "summary": {"type": "string", "description": "2 to 4 sentences; empty if not relevant"},
                },
                "required": ["ref", "relevant", "summary"],
            },
        },
    },
    "required": ["summaries"],
}

# %%
# Files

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

# Id of this run
def run_id():
    """
    Id of the running task: the audit log's run_id with the S3 backend, the
    current UTC time in the same form locally.

    Returns
    -------
    run_id : str
        YYYYMMDDTHHMMSSZ.
    """

    store = storage.s3_store()

    return store.run_id if store is not None else f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"

# %%
# Inputs

# HY1 The day's articles with their text
def todays_news(day):
    """
    HY1 Articles downloaded on one day, from the news index, with the text
    from each provider's bronze; an article whose text is gone is left out.

    Parameters
    ----------
    day : datetime.date
        Download date (Chicago).

    Returns
    -------
    articles : list of dict
        NewsArticle rows with body, in the order of the news index.
    """

    index = _read_lines(news_index_path(day))
    texts = {}
    for provider, feed in dict.fromkeys((r["provider"], r["feed"]) for r in index):
        path = bronze_path(provider, NEWS_DATASET, day, {"feed": feed}, ".jsonl")
        texts.update({(provider, r["news_id"]): r["body"] for r in _read_lines(path)})

    return [{**r, "body": texts[(r["provider"], r["news_id"])]} for r in index if (r["provider"], r["news_id"]) in texts]

# HY1 Earlier runs of the day
def earlier_runs(day):
    """
    HY1 Results of the earlier runs of one trading day.

    Parameters
    ----------
    day : datetime.date
        Trading day.

    Returns
    -------
    runs : list of dict
        EconomicHypothesis run files, oldest first.
    """

    files = storage.list_files(HYPOTHESIS_DIR / f"date={day:%Y-%m-%d}", "*.json")

    return [json.loads(body) for body, _ in storage.read_many(files) if body]

# HY1 Hypotheses of the last days and their status
def past_hypotheses(day, lookback_days):
    """
    HY1 Hypotheses proposed from day - lookback_days up to day, with the
    status and reason of their latest review (pending without one).

    Parameters
    ----------
    day : datetime.date
        Last trading day read.
    lookback_days : int
        Calendar days read before `day`.

    Returns
    -------
    hypotheses : list of dict
        Hypothesis items with trading_day, status and reason, oldest first.
    """

    first, last = f"date={day - timedelta(days=lookback_days):%Y-%m-%d}", f"date={day:%Y-%m-%d}"
    files = [f for f in storage.list_files(HYPOTHESIS_DIR, "date=*/*.json") if first <= f.parent.name <= last]
    hypotheses = []
    for body, _ in storage.read_many(files):
        run = json.loads(body) if body else {"hypotheses": []}
        hypotheses += [{**h, "trading_day": run["trading_day"]} for h in run["hypotheses"]]

    return attach_status(hypotheses)

# Latest review of each hypothesis
def attach_status(hypotheses):
    """
    The hypotheses with the status and reason of their latest review; pending
    and an empty reason without one.

    Parameters
    ----------
    hypotheses : list of dict
        Hypothesis items, each with hypothesis_id.

    Returns
    -------
    hypotheses : list of dict
        The same items with status and reason.
    """

    ids = {h["hypothesis_id"] for h in hypotheses}
    files = [f for f in storage.list_files(HYPOTHESIS_REVIEW_DIR, "*/*.json") if f.parent.name in ids]
    latest = {}
    for body, _ in storage.read_many(files):
        if body:
            review = json.loads(body)
            if review["reviewed_at"] >= latest.get(review["hypothesis_id"], {}).get("reviewed_at", ""):
                latest[review["hypothesis_id"]] = review

    return [{**h, "status": latest.get(h["hypothesis_id"], {}).get("status", "pending"),
             "reason": latest.get(h["hypothesis_id"], {}).get("reason", "")} for h in hypotheses]

# %%
# Summaries

# Articles in requests that fit the input limit
def batches(articles, config, most=BATCH_ARTICLES[0]):
    """
    The articles in groups of at most `most` whose text fits one
    request; a text longer than a whole request is cut.

    Parameters
    ----------
    articles : list of dict
        Articles with body.
    config : dict
        load_config.
    most : int
        Most articles per group.

    Returns
    -------
    groups : list of list of dict
        Articles per request, in order; the body may be shortened.

    Examples
    --------
    >>> config = {"max_input_tokens": 12000}
    >>> [len(g) for g in batches([{"body": "x" * 10000}] * 4, config)]
    [3, 1]
    """

    room = (config["max_input_tokens"] - 2 * REQUEST_OVERHEAD_TOKENS) * CHARS_PER_TOKEN
    groups, size = [], 0
    for article in articles:
        article = {**article, "body": article["body"][:room]}
        if not groups or size + len(article["body"]) > room or len(groups[-1]) >= most:
            groups.append([])
            size = 0
        groups[-1].append(article)
        size += len(article["body"])

    return groups

# One summary request's message
def _summary_message(articles):
    """
    User message listing some articles.

    Parameters
    ----------
    articles : list of dict
        Articles with body.

    Returns
    -------
    text : str
        One block per article, with the ref N1, N2, ... in order.
    """

    return "\n---\n".join(f"ref: N{i}\ntitle: {a['title']}\npublished_at: {a['published_at']}\n"
                          f"category: {a['category']}\ntext: {a['body']}" for i, a in enumerate(articles, 1))

# HY2 Relevance and summary of every article
def summarise(llm, articles, run, checks=None):
    """
    HY2 Ask, batch by batch, whether each article matters and its summary;
    stops when the day's cost limit is reached. An answer for an article not
    in the request, or that does not match the schema, is dropped. Articles
    left without a summary are asked again in smaller batches (BATCH_ARTICLES).

    Parameters
    ----------
    llm : Llm
        Calls of this run.
    articles : list of dict
        Articles with body and no summary yet.
    run : str
        Run id.
    checks : dict or None
        Counts of the answers checked and dropped, added to its keys checked
        and invalid; not counted if None.

    Returns
    -------
    rows : list of dict
        NewsSummary rows, in the order of `articles`.
    """

    config = llm.config
    system = SUMMARY_SYSTEM.format(instruments=", ".join(config["instruments"]))
    rows = {}
    checks = {"checked": 0, "invalid": 0} if checks is None else checks
    for most in BATCH_ARTICLES:
        todo = [a for a in articles if a["news_id"] not in rows]
        if not todo or llm.capped:
            break
        if most < BATCH_ARTICLES[0]:
            print(f"HY2 {len(todo)} articles without an answer, asked again {most} at a time")
        for group in batches(todo, config, most):
            messages = [{"role": "user", "content": [{"text": _summary_message(group)}]}]
            tool = {"toolSpec": {"name": SUMMARY_TOOL_NAME, "description": "Record whether each article is relevant and its summary",
                                 "inputSchema": {"json": SUMMARY_TOOL}}}
            message = llm.turn("HY2 filter and summarise", system, messages, [tool], SUMMARY_TOOL_NAME, "summary")
            if message is None:
                break
            answer = next(c["toolUse"].get("input") or {} for c in message["content"] if "toolUse" in c)
            asked = {f"N{i}": a for i, a in enumerate(group, 1)}
            for item in answer.get("summaries", []):
                # Every answer is checked: an unknown or repeated ref is dropped like one off its schema
                checks["checked"] += 1
                article = asked.get(str(item.get("ref", "")).strip())
                if article is None or article["news_id"] in rows:
                    checks["invalid"] += 1
                    continue
                relevant = item.get("relevant") is True
                row = {"provider": article["provider"], "news_id": article["news_id"], "run_id": run, "relevant": relevant,
                       "summary": (item.get("summary") or "").strip() if relevant else "", "model": config["model"],
                       "prompt_version": config["prompt_version"]}
                errors = schema_errors("news-summary", row)
                if errors:
                    checks["invalid"] += 1
                    print(f"HY2 {article['news_id']}: summary dropped ({'; '.join(errors)})")
                    continue
                rows[article["news_id"]] = row
    missing = [a["news_id"] for a in articles if a["news_id"] not in rows]
    if missing:
        print(f"HY2 {len(missing)} articles without a summary: {', '.join(missing)}")

    return [rows[a["news_id"]] for a in articles if a["news_id"] in rows]

# %%
# Workflow

# Number after the earlier runs' hypotheses of the day
def _next_number(runs):
    """
    Number of the next hypothesis_id of the day.

    Parameters
    ----------
    runs : list of dict
        Earlier runs of the day.

    Returns
    -------
    number : int
        1 + the highest number used.

    Examples
    --------
    >>> _next_number([{"hypotheses": [{"hypothesis_id": "2026-12-28-02"}]}])
    3
    """

    numbers = [int(h["hypothesis_id"].rsplit("-", 1)[1]) for r in runs for h in r["hypotheses"]]

    return max(numbers, default=0) + 1

# Agent or team that proposes
def make_proposer(engine, *args):
    """
    The engine that proposes the hypotheses of one run.

    Parameters
    ----------
    engine : str
        native (native.Agent) or langgraph (graph.Team; needs the agent extra).
    *args
        Arguments of desk.Desk.

    Returns
    -------
    proposer : Agent or Team
        work() and the counts rounds, tool_calls, checked and invalid.

    Raises
    ------
    ValueError
        If the engine is unknown.
    """

    if engine == "native":
        return Agent(*args)
    if engine == "langgraph":
        # Only here: LangChain and LangGraph are not in the oxs image
        from oxs.agent_hypothesis.engines.graph import Team

        return Team(*args)

    raise ValueError(f"config.yaml: engine {engine!r} is not native or langgraph")

# Nightly hypothesis workflow entry point
def research_hypothesis(day=None, client=None):
    """
    The nightly run: steps HY1–HY3, the hypotheses by the agent, then the day's LLM cost and whether
    it hit the limit as the metrics LlmCost and LlmCapped, and the answers that failed their checks and the
    review counts in the run's hypothesis event. The run file is written even when a step fails, so its
    cost counts for the day.

    Parameters
    ----------
    day : datetime.date or None
        Trading day; the date in Chicago if None.
    client : object or None
        bedrock-runtime client, or a fake in tests.

    Returns
    -------
    hypotheses : list of dict
        Hypotheses proposed by this run.

    Raises
    ------
    LlmError
        If Bedrock refused a request or the model did not answer with a tool.
    ValueError
        If the run file does not match its schema.
    """

    config = load_config()
    day = day or datetime.now(TIMEZONE).date()
    run = run_id()
    with timed("HY1 read news and hypotheses"):
        articles = todays_news(day)
        summaries = _read_lines(news_summary_path(day))
        runs = earlier_runs(day)
        past = past_hypotheses(day, config["lookback_days"])
    llm = Llm(config, day, sum(r["cost_usd"] for r in runs), client, run)
    done = {s["news_id"] for s in summaries}
    todo = [a for a in articles if a["news_id"] not in done]
    print(f"HY1 {len(articles)} articles on {day}, {len(todo)} without a summary; {len(runs)} earlier runs, "
          f"${llm.spent_before:.5f} spent today of ${config['daily_limit_usd']:.5f}")

    new, hypotheses, proposed, agent = [], [], False, None
    checks = {"checked": 0, "invalid": 0}
    try:
        with traced(RESEARCH, run, engine=config["engine"]):
            with timed("HY2 filter and summarise"):
                new = summarise(llm, todo, run, checks)
            if new:
                with timed("HY3 save summaries"):
                    storage.save(news_summary_path(day), _lines(summaries + new), PRODUCER)
            relevant = [s for s in summaries + new if s["relevant"]]
            print(f"HY2 {len(new)} new summaries, {len(relevant)} relevant articles today")

            last = max((r["run_id"] for r in runs if r["proposed"]), default="")
            fresh = [s for s in relevant if s["run_id"] > last]
            if llm.capped:
                print("HY2 daily LLM cost limit reached; no hypotheses asked")
            elif not fresh:
                proposed = not last
                print(f"HY2 no relevant news{' since run ' + last if last else ''}; no hypotheses asked")
            else:
                with timed("HY2 propose hypotheses"):
                    by_id = {a["news_id"]: a for a in articles}
                    agent = make_proposer(config["engine"], llm, day, fresh, by_id, past, _next_number(runs), run)
                    answer = agent.work()
                if answer is not None:
                    hypotheses, proposed = answer, True
    finally:
        # HY3 The run with its cost, also after an error
        with timed("HY3 save hypotheses"):
            document = {"run_id": run, "trading_day": day.isoformat(),
                        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "model": config["model"],
                        "prompt_version": config["prompt_version"], "cost_usd": round(llm.cost, 6), "capped": llm.capped,
                        "proposed": proposed, "rounds": agent.rounds if agent else 0,
                        "engine": config["engine"], "hypotheses": hypotheses}
            errors = schema_errors("economic-hypothesis", document)
            if errors:
                raise ValueError(f"HY3 run file does not match its schema: {'; '.join(errors)}")
            storage.save(hypothesis_path(day, run), json.dumps(document, indent=2, ensure_ascii=False), PRODUCER)

        spent = llm.spent_before + llm.cost
        print(f"HY1–HY3 {len(hypotheses)} hypotheses, {llm.calls} LLM calls, ${llm.cost:.5f} this run, "
              f"${spent:.5f} today{' (daily limit reached)' if llm.capped else ''}")
        print_research_metric(RESEARCH, "LlmCost", spent)
        print_research_metric(RESEARCH, "LlmCapped", int(llm.capped))
        # AI evaluation of the run: the model's answers checked and dropped, and the reviews of the hypotheses
        # of the last lookback_days as read in HY1
        statuses = [h["status"] for h in past]
        # Reviewed hypotheses with a critique; the critic agreed if it accepted an adopted one or did not accept
        # a rejected one
        judged = [h for h in past if "critique" in h and h["status"] != "pending"]
        agreed = [h for h in judged if (h["critique"]["verdict"] == "accept") == (h["status"] == "adopted")]
        print_event(RESEARCH, {"run_id": run, "trading_day": day.isoformat(), "articles": len(articles),
                               "new_summaries": len(new), "summaries_missing": len(todo) - len(new),
                               "hypotheses": len(hypotheses), "llm_calls": llm.calls,
                               "cost_usd": round(llm.cost, 6), "day_cost_usd": round(spent, 6), "capped": llm.capped,
                               "proposed": proposed, "engine": config["engine"],
                               "rounds": agent.rounds if agent else 0,
                               "revisions": getattr(agent, "revisions", 0),
                               "overruled": getattr(agent, "overruled", 0),
                               **{f"critic_{v}": n for v, n in getattr(agent, "verdicts", {}).items()},
                               "critic_reviewed": len(judged), "critic_agreed": len(agreed),
                               "tool_calls": agent.tool_calls if agent else 0,
                               "summaries_checked": checks["checked"], "summaries_invalid": checks["invalid"],
                               "hypotheses_checked": agent.checked if agent else 0,
                               "hypotheses_invalid": agent.invalid if agent else 0,
                               **{s: statuses.count(s) for s in ("adopted", "rejected", "pending")}})

    return hypotheses
