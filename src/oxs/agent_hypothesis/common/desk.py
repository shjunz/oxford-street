"""
desk.py - What every agent works with: today's articles, the read-only tools and the checks of a hypothesis (step HY2).
"""

# The tools read the full text of today's articles, relevant summaries of the
# days before, the hypotheses of the last days with their review, and gold
# daily closes. A model sees each article as a short ref (N1, N2, ...) and
# answers with it, since it shortens long ids; the desk maps the refs back to
# news_id. A hypothesis that cites another article, names an instrument not in
# config.yaml or does not match its D3 schema is dropped.

# %%
# Imports
import json
from datetime import timedelta

from oxs.agent_hypothesis.common.llm import load_schema, schema_errors
from oxs.etl.paths import news_index_path, news_summary_path
from oxs.runtime import storage
from oxs.runtime.task import print_event

# %%
# Constants

# Tool that ends the hypothesis agent
FINAL_TOOL = "record_hypotheses"

# Most earlier summaries search_news returns
MAX_SEARCH_RESULTS = 20

# Text that takes the place of an article's text dropped to fit the input limit
DROPPED = "(text dropped from the conversation to fit the input limit; read it again if needed)"

# Keywords of the D3 schema the tool schema leaves out: checked afterwards against the D3 schema
TOOL_SCHEMA_DROPPED = ("examples", "pattern", "minItems", "minLength", "minimum", "additionalProperties")

# %%
# Inputs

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

# HY1 Relevant summaries of the days before
def earlier_news(day, days, keyword=None):
    """
    HY1 Relevant summaries of the articles downloaded in the `days` calendar
    days before `day`, newest first, with the title and time from the news
    index.

    Parameters
    ----------
    day : datetime.date
        Trading day; its own news is left out.
    days : int
        Calendar days back.
    keyword : str or None
        Only summaries or titles containing it, case ignored; all if None.

    Returns
    -------
    news : list of dict
        {date, title, published_at, summary}, at most MAX_SEARCH_RESULTS.
    """

    found = []
    for back in range(1, days + 1):
        when = day - timedelta(days=back)
        summaries = [s for s in _read_lines(news_summary_path(when)) if s["relevant"]]
        if not summaries:
            continue
        index = {r["news_id"]: r for r in _read_lines(news_index_path(when))}
        for s in summaries:
            article = index.get(s["news_id"], {})
            item = {"date": when.isoformat(), "title": article.get("title", ""),
                    "published_at": article.get("published_at", ""), "summary": s["summary"]}
            if keyword is None or keyword.lower() in f"{item['title']} {item['summary']}".lower():
                found.append(item)
        if len(found) >= MAX_SEARCH_RESULTS:
            break

    return found[:MAX_SEARCH_RESULTS]

# HY1 Daily closes of one instrument's continuous contract
def closes(day, instrument, days):
    """
    HY1 Daily closes of the continuous contract of one instrument in the
    public gold, up to `day`.

    Parameters
    ----------
    day : datetime.date
        Last date read.
    instrument : str
        Instrument code, e.g. MES.
    days : int
        Calendar days back.

    Returns
    -------
    closes : list of dict
        {date, close}, oldest first; empty if gold has none.
    """

    from oxs.etl.gold import read_daily_bars, read_instruments

    instruments, _ = read_instruments()
    if instruments.empty:
        return []
    ids = instruments.loc[(instruments["sec_type"] == "CONTFUT") & (instruments["symbol"] == instrument), "instrument_id"]
    bars, _ = read_daily_bars(list(ids), day - timedelta(days=days), day)
    if bars.empty:
        return []

    return [{"date": t.date().isoformat(), "close": round(float(c), 6)} for t, c in zip(bars["timestamp"], bars["close"])]

# %%
# Tools

# Tool schema of record_hypotheses
def hypothesis_tool(config):
    """
    Input schema of record_hypotheses, from the D3 schema of one hypothesis
    without its id (given by the code), with the instruments of config.yaml as
    the only codes.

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

    # Schema without the keywords of TOOL_SCHEMA_DROPPED, at every level
    def strip(node):
        if isinstance(node, dict):
            return {k: strip(v) for k, v in node.items() if k not in TOOL_SCHEMA_DROPPED}
        return [strip(v) for v in node] if isinstance(node, list) else node

    item = strip(load_schema("economic-hypothesis")["properties"]["hypotheses"]["items"])
    del item["properties"]["hypothesis_id"]
    item["required"] = [k for k in item["required"] if k != "hypothesis_id"]
    item["properties"]["instruments"]["items"] = {"type": "string", "enum": list(config["instruments"])}
    item["properties"]["cited_news_ids"]["description"] = "ref of every article of today it is based on, e.g. N1"

    return {"type": "object", "properties": {"hypotheses": {"type": "array", "items": item}}, "required": ["hypotheses"]}

# Converse tool entries of the agent
def tools(config):
    """
    The hypothesis agent's tools as Converse toolSpec entries: four read-only queries
    and record_hypotheses.

    Parameters
    ----------
    config : dict
        load_config.

    Returns
    -------
    tools : list of dict
        {"toolSpec": {"name", "description", "inputSchema": {"json": schema}}}.
    """

    # One tool in the format of the Bedrock Converse API
    def spec(name, description, properties, required=()):
        schema = {"type": "object", "properties": properties, "required": list(required)}
        return {"toolSpec": {"name": name, "description": description, "inputSchema": {"json": schema}}}

    refs = {"type": "array", "items": {"type": "string"}, "description": "refs of today's articles, e.g. N1"}
    days = {"type": "integer", "description": f"calendar days back, at most {config['lookback_days']}"}

    return [
        spec("read_articles", f"Full text of some of today's articles, at most {config['max_read_articles']} per call",
             {"refs": refs}, ["refs"]),
        spec("search_news", "Relevant news of the days before today, newest first",
             {"days": days, "keyword": {"type": "string", "description": "only news containing this word"}}, ["days"]),
        spec("past_hypotheses", "Hypotheses proposed in the last days with the researcher's review",
             {"status": {"enum": ["pending", "adopted", "rejected"], "description": "only this status"}}),
        spec("price_history", "Daily closes of the continuous futures contract of one instrument",
             {"instrument": {"enum": list(config["instruments"])},
              "days": {"type": "integer", "description": f"calendar days back, at most {config['max_price_days']}"}},
             ["instrument", "days"]),
        {"toolSpec": {"name": FINAL_TOOL, "description": "Record the economic hypotheses; ends the work",
                      "inputSchema": {"json": hypothesis_tool(config)}}},
    ]

# %%
# Desk

# Articles, tools and checks of one run
class Desk:
    """
    HY2 Today's relevant articles by ref, the tools on them and the counts
    of one run.

    Parameters
    ----------
    llm : Llm
        Calls of this run.
    day : datetime.date
        Trading day; the first part of each hypothesis_id.
    summaries : list of dict
        Relevant NewsSummary rows the hypotheses may cite.
    articles : dict
        news_id -> NewsArticle row with body.
    past : list of dict
        Hypotheses of the last lookback_days with status and reason.
    first_number : int
        Number of the first hypothesis_id, after the earlier runs' of the day.
    run : str or None
        Run id, written in the log lines.
    """

    def __init__(self, llm, day, summaries, articles, past, first_number=1, run=None):
        self.llm = llm
        self.config = llm.config
        self.day = day
        self.run = run
        self.past = past
        self.first_number = first_number
        self.summaries = {f"N{i}": s for i, s in enumerate(summaries, 1)}
        self.articles = articles
        self.hypotheses = None
        self.rounds = 0
        self.tool_calls = 0
        # Hypotheses the model gave that were checked, and those dropped by the checks
        self.checked = 0
        self.invalid = 0
        # read_articles results, for dropping their text when the conversation gets too long
        self._reads = []

    # First user message
    def opening(self):
        """
        First user message: today's relevant articles with their ref, time,
        title and summary.

        Returns
        -------
        text : str
            One block per article, then the instruments.
        """

        blocks = []
        for ref, s in self.summaries.items():
            article = self.articles.get(s["news_id"], {})
            blocks.append(f"ref: {ref}\ntitle: {article.get('title', '')}\npublished_at: {article.get('published_at', '')}\n"
                          f"summary: {s['summary']}")

        return (f"TODAY'S RELEVANT NEWS ({self.day})\n" + "\n---\n".join(blocks)
                + f"\n\nInstruments: {', '.join(self.config['instruments'])}")

    # read_articles
    def read_articles(self, refs):
        """
        Full text of some of today's relevant articles, cut to
        max_article_chars; refs past max_read_articles are left for another
        call.

        Parameters
        ----------
        refs : list of str
            Article refs.

        Returns
        -------
        result : dict
            {"articles": [{ref, title, text}], "not_read": refs past the limit}.

        Raises
        ------
        ValueError
            If a ref is not one of today's relevant articles.
        """

        refs = [str(r).strip() for r in refs or []]
        unknown = [r for r in refs if r not in self.summaries]
        if unknown:
            raise ValueError(f"not one of today's articles: {', '.join(unknown)}")

        limit, most = self.config["max_article_chars"], self.config["max_read_articles"]
        read = []
        for ref in refs[:most]:
            article = self.articles.get(self.summaries[ref]["news_id"], {})
            read.append({"ref": ref, "title": article.get("title", ""), "text": article.get("body", "")[:limit]})

        return {"articles": read, "not_read": refs[most:]}

    # search_news
    def search_news(self, days, keyword=None):
        """
        Relevant summaries of the days before today.

        Parameters
        ----------
        days : int
            Calendar days back, cut to lookback_days.
        keyword : str or None
            Only news containing it.

        Returns
        -------
        result : dict
            {"news": [{date, title, published_at, summary}]}.
        """

        days = max(1, min(int(days), self.config["lookback_days"]))

        return {"news": earlier_news(self.day, days, keyword or None)}

    # past_hypotheses
    def past_hypotheses(self, status=None):
        """
        Hypotheses of the last lookback_days with their latest review.

        Parameters
        ----------
        status : str or None
            Only this status.

        Returns
        -------
        result : dict
            {"hypotheses": [{hypothesis_id, trading_day, status, reason,
            instruments, expected_direction, horizon_days, economic_logic}]}.
        """

        keys = ("hypothesis_id", "trading_day", "status", "reason", "instruments", "expected_direction", "horizon_days",
                "economic_logic")

        return {"hypotheses": [{k: h.get(k) for k in keys} for h in self.past if status in (None, h["status"])]}

    # price_history
    def price_history(self, instrument, days):
        """
        Daily closes of one instrument's continuous contract.

        Parameters
        ----------
        instrument : str
            Instrument code from config.yaml.
        days : int
            Calendar days back, cut to max_price_days.

        Returns
        -------
        result : dict
            {"instrument", "closes": [{date, close}], "change_pct"};
            change_pct is None with fewer than 2 closes.

        Raises
        ------
        ValueError
            If the instrument is not in config.yaml.
        """

        if instrument not in self.config["instruments"]:
            raise ValueError(f"instrument {instrument} not in config.yaml")
        days = max(1, min(int(days), self.config["max_price_days"]))
        found = closes(self.day, instrument, days)
        change = round(100 * (found[-1]["close"] / found[0]["close"] - 1), 2) if len(found) > 1 else None

        return {"instrument": instrument, "closes": found, "change_pct": change}

    # record_hypotheses
    def record_hypotheses(self, hypotheses):
        """
        Keep at most max_hypotheses hypotheses that match the D3 schema, cite
        only today's relevant articles and name only configured instruments;
        ends the agent. Counts the hypotheses checked and dropped.

        Parameters
        ----------
        hypotheses : list of dict
            Hypotheses as in hypothesis_tool, citing refs.

        Returns
        -------
        result : dict
            {"recorded": hypothesis ids, "dropped": [reasons]}.
        """

        kept, dropped = [], []
        for item in (hypotheses or [])[:self.config["max_hypotheses"]]:
            hypothesis, problems = self.check(item, f"{self.day:%Y-%m-%d}-{self.first_number + len(kept):02d}")
            if problems:
                dropped.append("; ".join(problems))
                continue
            kept.append(hypothesis)
        self.hypotheses = kept

        return {"recorded": [h["hypothesis_id"] for h in kept], "dropped": dropped}

    # One hypothesis of the model
    def check(self, item, hypothesis_id):
        """
        One hypothesis as given by the model with its id and the news_id of
        its refs, and what is wrong with it. Counts it as checked, and as
        dropped if something is wrong.

        Parameters
        ----------
        item : dict
            Hypothesis as in hypothesis_tool, citing refs.
        hypothesis_id : str
            Id it gets.

        Returns
        -------
        hypothesis : dict
            Item of the D3 schema.
        problems : list of str
            Empty if it can be kept.
        """

        cited = [str(r).strip() for r in item.get("cited_news_ids") or []]
        hypothesis = {"hypothesis_id": hypothesis_id,
                      **{k: item.get(k) for k in ("economic_logic", "mechanism", "instruments", "expected_direction",
                                                  "horizon_days")},
                      "cited_news_ids": [self.summaries[r]["news_id"] for r in cited if r in self.summaries]}
        problems = [f"cites {r}, not one of today's relevant articles" for r in cited if r not in self.summaries]
        problems += [f"instrument {i} not in config.yaml" for i in hypothesis["instruments"] or []
                     if i not in self.config["instruments"]]
        document = {"run_id": "00000000T000000Z", "trading_day": self.day.isoformat(),
                    "created_at": "2000-01-01T00:00:00Z", "model": self.config["model"],
                    "prompt_version": self.config["prompt_version"], "cost_usd": 0.0, "capped": False,
                    "proposed": True, "hypotheses": [hypothesis]}
        problems += schema_errors("economic-hypothesis", document)
        self.checked += 1
        if problems:
            self.invalid += 1
            print(f"HY2 hypothesis dropped: {'; '.join(problems)}")

        return hypothesis, problems

    # Hypotheses as text
    def show(self, hypotheses):
        """
        Hypotheses as JSON text for a model, citing the refs of today's
        articles in place of their news_id.

        Parameters
        ----------
        hypotheses : list of dict
            Hypotheses, with their critique if they have one.

        Returns
        -------
        text : str
            JSON array.
        """

        refs = {s["news_id"]: ref for ref, s in self.summaries.items()}

        return json.dumps([{**h, "cited_news_ids": [refs[i] for i in h["cited_news_ids"]]} for h in hypotheses],
                          indent=1, ensure_ascii=False)

    # One tool call
    def use(self, use, own=None, agent="hypothesis", round_number=None):
        """
        Run one tool call of the model and log it; a call that fails comes
        back to the model as an error result.

        Parameters
        ----------
        use : dict
            Converse toolUse block: {toolUseId, name, input}.
        own : dict or None
            Tool name -> function of the input, for the tools another agent has besides these.
        agent : str
            Agent that calls, for the log line.
        round_number : int or None
            Round of that agent; the rounds of this one if None.

        Returns
        -------
        block : dict
            Converse toolResult block for the next user message.
        """

        name, given = use.get("name"), use.get("input") or {}
        handlers = {"read_articles": lambda: self.read_articles(given.get("refs")),
                    "search_news": lambda: self.search_news(given.get("days", 1), given.get("keyword")),
                    "past_hypotheses": lambda: self.past_hypotheses(given.get("status")),
                    "price_history": lambda: self.price_history(given.get("instrument"), given.get("days", 30)),
                    FINAL_TOOL: lambda: self.record_hypotheses(given.get("hypotheses")),
                    **{tool: lambda run=run: run(given) for tool, run in (own or {}).items()}}
        number = self.rounds if round_number is None else round_number
        self.tool_calls += 1
        try:
            if name not in handlers:
                raise ValueError(f"no tool {name}")
            content = {"json": handlers[name]()}
            ok = True
        except (TypeError, ValueError) as exc:
            content = {"text": f"error: {exc}"}
            ok = False
        if ok and name == "read_articles":
            self._reads.append(content)
        print_event("agent_tool", {"run_id": self.run, "agent": agent, "round": number, "tool": name, "ok": ok,
                                   "input": json.dumps(given, ensure_ascii=False)[:500]})
        print(f"HY2 {agent} round {number}: {name} {'ok' if ok else content['text']}")

        return {"toolResult": {"toolUseId": use.get("toolUseId"), "content": [content],
                               **({} if ok else {"status": "error"})}}
