"""
workflow.py - The oxs_hypothesis workflow (research_hypothesis): steps ②.3-②.5.
"""

#     ②.3 read     the day's news (news index and bronze text of every
#                  provider), its summaries so far, the earlier runs of the
#                  day and the hypotheses of the last lookback_days with
#                  their latest review
#     ②.4 ask      Amazon Bedrock, in batches, which articles matter for the
#                  futures traded and a summary of each; then, once a day,
#                  for at most max_hypotheses economic hypotheses citing them
#     ②.5 save     the new summaries into research/news/date={day}/summary.jsonl
#                  and the run into research/hypothesis/date={day}/{run_id}.json
#
# The steps are fixed in code (a workflow, not an agent). A run again on the
# same day only summarises the articles without a summary, and proposes again
# only from the relevant summaries written after the day's last proposal. Every record is checked against
# its D3 schema; a hypothesis that cites an article not in the day's relevant
# summaries, or an instrument not in config.yaml, is dropped. The model sees
# each article as a short ref (N1, N2, ... in a summary request, S1, S2, ... in
# the hypothesis request) and answers with it, since it shortens long ids;
# the code maps the refs back to news_id.

# %%
# Imports
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from oxs.etl.paths import (HYPOTHESIS_DIR, HYPOTHESIS_REVIEW_DIR, bronze_path, hypothesis_path, news_index_path,
                           news_summary_path)
from oxs.research.hypothesis.llm import CHARS_PER_TOKEN, REQUEST_OVERHEAD_TOKENS, Llm, load_config, load_schema, schema_errors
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

# Most articles per summary request, so the answer stays under max_output_tokens
BATCH_ARTICLES = 10

# Module that writes the files
PRODUCER = "oxs.research.hypothesis"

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

HYPOTHESIS_SYSTEM = """\
You are an economist working for a quant researcher. From today's news summaries propose at most \
{max_hypotheses} economic hypotheses that the researcher could later test on futures prices.
Each hypothesis gives the economic logic (why the effect should exist), the transmission mechanism \
(from the news to prices, step by step), the instruments it involves (only from {instruments}), the \
expected direction (up, down, or spread for the relative strength of two instruments), the horizon \
in trading days, and the ref of every summary it is based on (S1, S2, ..., only from today's summaries).
Do not write formulas, factor definitions or trading rules.
Do not repeat an earlier hypothesis. A rejected one may only come back if today's news gives a new \
reason. Propose none if the news gives no clear reason."""

# Tool of the summary request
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

# Keywords of the D3 schema the tool schema leaves out: checked afterwards against the D3 schema
TOOL_SCHEMA_DROPPED = ("examples", "pattern", "minItems", "minLength", "minimum", "additionalProperties")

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

# ②.3 The day's articles with their text
def todays_news(day):
    """
    ②.3 Articles downloaded on one day, from the news index, with the text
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

# ②.3 Earlier runs of the day
def earlier_runs(day):
    """
    ②.3 Results of the earlier runs of one trading day.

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

# ②.3 Hypotheses of the last days and their status
def past_hypotheses(day, lookback_days):
    """
    ②.3 Hypotheses proposed from day - lookback_days up to day, with the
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
def batches(articles, config):
    """
    The articles in groups of at most BATCH_ARTICLES whose text fits one
    request; a text longer than a whole request is cut.

    Parameters
    ----------
    articles : list of dict
        Articles with body.
    config : dict
        load_config.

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
        if not groups or size + len(article["body"]) > room or len(groups[-1]) >= BATCH_ARTICLES:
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

# ②.4 Relevance and summary of every article
def summarise(llm, articles, run):
    """
    ②.4 Ask, batch by batch, whether each article matters and its summary;
    stops when the day's cost limit is reached. An answer for an article not
    in the request, or that does not match the schema, is dropped: the
    article gets a summary in a later run.

    Parameters
    ----------
    llm : Llm
        Calls of this run.
    articles : list of dict
        Articles with body and no summary yet.
    run : str
        Run id.

    Returns
    -------
    rows : list of dict
        NewsSummary rows, in the order of `articles`.
    """

    config = llm.config
    system = SUMMARY_SYSTEM.format(instruments=", ".join(config["instruments"]))
    rows = {}
    for group in batches(articles, config):
        answer = llm.call("②.4 filter and summarise", system, _summary_message(group), "record_summaries",
                          "Record whether each article is relevant and its summary", SUMMARY_TOOL)
        if answer is None:
            break
        asked = {f"N{i}": a for i, a in enumerate(group, 1)}
        for item in answer.get("summaries", []):
            article = asked.get(str(item.get("ref", "")).strip())
            if article is None or article["news_id"] in rows:
                continue
            relevant = item.get("relevant") is True
            row = {"provider": article["provider"], "news_id": article["news_id"], "run_id": run, "relevant": relevant,
                   "summary": (item.get("summary") or "").strip() if relevant else "", "model": config["model"],
                   "prompt_version": config["prompt_version"]}
            errors = schema_errors("news-summary", row)
            if errors:
                print(f"②.4 {article['news_id']}: summary dropped ({'; '.join(errors)})")
                continue
            rows[article["news_id"]] = row
        missing = [a for a in asked.values() if a["news_id"] not in rows]
        if missing:
            print(f"②.4 {len(missing)} articles without an answer, left for the next run")

    return [rows[a["news_id"]] for a in articles if a["news_id"] in rows]

# %%
# Hypotheses

# Tool schema of the hypothesis request
def hypothesis_tool(config):
    """
    Tool schema of the hypothesis request, from the D3 schema of one
    hypothesis without its id (given by the code), with the instruments of
    config.yaml as the only codes.

    Parameters
    ----------
    config : dict
        load_config.

    Returns
    -------
    schema : dict
        JSON schema of the tool's input: {"hypotheses": [...]}.

    Examples
    --------
    >>> tool = hypothesis_tool({"instruments": ["MES"]})
    >>> item = tool["properties"]["hypotheses"]["items"]
    >>> "hypothesis_id" in item["properties"], item["properties"]["instruments"]["items"]["enum"]
    (False, ['MES'])
    """

    def strip(node):
        if isinstance(node, dict):
            return {k: strip(v) for k, v in node.items() if k not in TOOL_SCHEMA_DROPPED}
        return [strip(v) for v in node] if isinstance(node, list) else node

    item = strip(load_schema("economic-hypothesis")["properties"]["hypotheses"]["items"])
    del item["properties"]["hypothesis_id"]
    item["required"] = [k for k in item["required"] if k != "hypothesis_id"]
    item["properties"]["instruments"]["items"] = {"type": "string", "enum": list(config["instruments"])}
    item["properties"]["cited_news_ids"]["description"] = "ref of every summary it is based on, e.g. S1"

    return {"type": "object", "properties": {"hypotheses": {"type": "array", "items": item}}, "required": ["hypotheses"]}

# One hypothesis request's message
def _hypothesis_message(summaries, articles, past):
    """
    User message with today's relevant summaries and the earlier hypotheses.

    Parameters
    ----------
    summaries : list of dict
        Relevant NewsSummary rows of the day.
    articles : dict
        news_id -> NewsArticle row, for the title and time.
    past : list of dict
        Earlier hypotheses with status and reason.

    Returns
    -------
    text : str
        Two sections: today's summaries with the ref S1, S2, ... in order, earlier hypotheses.
    """

    today = "\n---\n".join(f"ref: S{i}\ntitle: {articles.get(s['news_id'], {}).get('title', '')}\n"
                           f"published_at: {articles.get(s['news_id'], {}).get('published_at', '')}\n"
                           f"summary: {s['summary']}" for i, s in enumerate(summaries, 1))
    earlier = "\n".join(f"- {h['hypothesis_id']} [{h['status']}{': ' + h['reason'] if h['reason'] else ''}] "
                        f"{', '.join(h['instruments'])} {h['expected_direction']}: {h['economic_logic']}" for h in past)

    return f"TODAY'S NEWS SUMMARIES\n{today}\n\nEARLIER HYPOTHESES\n{earlier or '(none)'}"

# ②.4 Economic hypotheses from the day's summaries
def propose(llm, day, summaries, articles, past, first_number=1):
    """
    ②.4 Ask for at most max_hypotheses hypotheses and keep the ones that
    match the D3 schema, cite only the day's relevant summaries and name only
    configured instruments.

    Parameters
    ----------
    llm : Llm
        Calls of this run.
    day : datetime.date
        Trading day; the first part of each hypothesis_id.
    summaries : list of dict
        Relevant NewsSummary rows of the day.
    articles : dict
        news_id -> NewsArticle row.
    past : list of dict
        Earlier hypotheses with status and reason.
    first_number : int
        Number of the first hypothesis_id, after the earlier runs' of the day.

    Returns
    -------
    hypotheses : list of dict or None
        Hypothesis items with hypothesis_id; None if the call would pass the
        day's limit and was not sent.
    """

    config = llm.config
    system = HYPOTHESIS_SYSTEM.format(max_hypotheses=config["max_hypotheses"], instruments=", ".join(config["instruments"]))
    answer = llm.call("②.4 propose hypotheses", system, _hypothesis_message(summaries, articles, past),
                      "record_hypotheses", "Record the economic hypotheses", hypothesis_tool(config))
    if answer is None:
        return None

    refs = {f"S{i}": s["news_id"] for i, s in enumerate(summaries, 1)}
    kept = []
    for item in answer.get("hypotheses", [])[:config["max_hypotheses"]]:
        cited = [str(r).strip() for r in item.get("cited_news_ids") or []]
        hypothesis = {"hypothesis_id": f"{day:%Y-%m-%d}-{first_number + len(kept):02d}",
                      **{k: item.get(k) for k in ("economic_logic", "mechanism", "instruments", "expected_direction",
                                                  "horizon_days")},
                      "cited_news_ids": [refs[r] for r in cited if r in refs]}
        problems = [f"cites {r}, not one of today's relevant summaries" for r in cited if r not in refs]
        problems += [f"instrument {i} not in config.yaml" for i in hypothesis["instruments"] or []
                     if i not in config["instruments"]]
        document = {"run_id": "00000000T000000Z", "trading_day": day.isoformat(), "created_at": "2000-01-01T00:00:00Z",
                    "model": config["model"], "prompt_version": config["prompt_version"], "cost_usd": 0.0,
                    "capped": False, "proposed": True, "hypotheses": [hypothesis]}
        problems += schema_errors("economic-hypothesis", document)
        if problems:
            print(f"②.4 hypothesis dropped: {'; '.join(problems)}")
            continue
        kept.append(hypothesis)

    return kept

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

# Nightly hypothesis workflow entry point
def research_hypothesis(day=None, client=None):
    """
    The nightly workflow: steps ②.3-②.5, then the day's LLM cost and whether
    it hit the limit as the metrics LlmCost and LlmCapped. The run file is
    written even when a step fails, so its cost counts for the day.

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
        If Bedrock refused a request or the model did not answer with the tool.
    ValueError
        If the run file does not match its schema.
    """

    config = load_config()
    day = day or datetime.now(TIMEZONE).date()
    run = run_id()
    with timed("②.3 read news and hypotheses"):
        articles = todays_news(day)
        summaries = _read_lines(news_summary_path(day))
        runs = earlier_runs(day)
        past = past_hypotheses(day, config["lookback_days"])
    llm = Llm(config, day, sum(r["cost_usd"] for r in runs), client, run)
    done = {s["news_id"] for s in summaries}
    todo = [a for a in articles if a["news_id"] not in done]
    print(f"②.3 {len(articles)} articles on {day}, {len(todo)} without a summary; {len(runs)} earlier runs, "
          f"${llm.spent_before:.5f} spent today of ${config['daily_limit_usd']:.5f}")

    new, hypotheses, proposed = [], [], False
    try:
        with timed("②.4 filter and summarise"):
            new = summarise(llm, todo, run)
        if new:
            with timed("②.5 save summaries"):
                storage.save(news_summary_path(day), _lines(summaries + new), PRODUCER)
        relevant = [s for s in summaries + new if s["relevant"]]
        print(f"②.4 {len(new)} new summaries, {len(relevant)} relevant articles today")

        last = max((r["run_id"] for r in runs if r["proposed"]), default="")
        fresh = [s for s in relevant if s["run_id"] > last]
        if llm.capped:
            print("②.4 daily LLM cost limit reached; no hypotheses asked")
        elif not fresh:
            proposed = not last
            print(f"②.4 no relevant news{' since run ' + last if last else ''}; no hypotheses asked")
        else:
            with timed("②.4 propose hypotheses"):
                by_id = {a["news_id"]: a for a in articles}
                answer = propose(llm, day, fresh, by_id, past, _next_number(runs))
            if answer is not None:
                hypotheses, proposed = answer, True
    finally:
        # ②.5 The run with its cost, also after an error
        with timed("②.5 save hypotheses"):
            document = {"run_id": run, "trading_day": day.isoformat(),
                        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "model": config["model"],
                        "prompt_version": config["prompt_version"], "cost_usd": round(llm.cost, 6), "capped": llm.capped,
                        "proposed": proposed, "hypotheses": hypotheses}
            errors = schema_errors("economic-hypothesis", document)
            if errors:
                raise ValueError(f"②.5 run file does not match its schema: {'; '.join(errors)}")
            storage.save(hypothesis_path(day, run), json.dumps(document, indent=2, ensure_ascii=False), PRODUCER)

        spent = llm.spent_before + llm.cost
        print(f"②.3-②.5 {len(hypotheses)} hypotheses, {llm.calls} LLM calls, ${llm.cost:.5f} this run, "
              f"${spent:.5f} today{' (daily limit reached)' if llm.capped else ''}")
        print_research_metric(RESEARCH, "LlmCost", spent)
        print_research_metric(RESEARCH, "LlmCapped", int(llm.capped))
        print_event(RESEARCH, {"run_id": run, "trading_day": day.isoformat(), "articles": len(articles),
                               "new_summaries": len(new), "hypotheses": len(hypotheses), "llm_calls": llm.calls,
                               "cost_usd": round(llm.cost, 6), "day_cost_usd": round(spent, 6), "capped": llm.capped,
                               "proposed": proposed})

    return hypotheses
