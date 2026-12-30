"""
agent.py - The hypothesis agent of oxs_hypothesis: step HY2, economic hypotheses from the day's relevant news with read-only tools.
"""

# The workflow (workflow_hy.py) summarises every article of the day in fixed
# batches; this agent then proposes the hypotheses. It starts from the day's
# relevant summaries and decides, round by round, which read-only tools to
# call: the full text of those articles, relevant summaries of the days
# before, the hypotheses of the last days with their review, gold daily
# closes. It ends with record_hypotheses, at the latest in round max_rounds,
# which may only call that tool. The model sees each relevant article as a
# short ref (N1, N2, ...) and answers with it, since it shortens long ids; the
# code maps the refs back to news_id. A hypothesis that cites another article,
# names an instrument not in config.yaml or does not match its D3 schema is
# dropped. When the conversation would pass max_input_tokens, the article
# texts read so far are dropped from it.

# %%
# Imports
import json
from datetime import timedelta

from oxs.etl.paths import news_index_path, news_summary_path
from oxs.agent_hypothesis.llm import CHARS_PER_TOKEN, REQUEST_OVERHEAD_TOKENS, load_schema, schema_errors
from oxs.runtime import storage
from oxs.runtime.task import print_event

# %%
# Constants

# Tool that ends the agent
FINAL_TOOL = "record_hypotheses"

# Most earlier summaries search_news returns
MAX_SEARCH_RESULTS = 20

# Text that takes the place of an article's text dropped to fit the input limit
DROPPED = "(text dropped from the conversation to fit the input limit; read it again if needed)"

# Keywords of the D3 schema the tool schema leaves out: checked afterwards against the D3 schema
TOOL_SCHEMA_DROPPED = ("examples", "pattern", "minItems", "minLength", "minimum", "additionalProperties")

# Prompt; change it only together with prompt_version in config.yaml
SYSTEM = """\
You are an economist working for a quant researcher at a futures trading desk. The desk trades \
{instruments}: US equity index, gold and crude oil futures. Today is {day}.
From today's relevant news of the Federal Reserve Board propose at most {max_hypotheses} economic \
hypotheses that the researcher could later test on futures prices. You get a summary of each relevant \
article; work with the tools:
- read_articles: the full text of some of today's articles (at most {max_read} per call), when a \
summary leaves out what you need.
- search_news: relevant news of the days before, for the context of today's.
- price_history: recent daily closes of an instrument, to see what the market already did.
- past_hypotheses: the hypotheses of the last days with the researcher's review. Look at them before \
proposing: do not repeat one; a rejected one may only come back if today's news gives a new reason.
- record_hypotheses: ends the work. Each hypothesis gives the economic logic (why the effect should \
exist), the transmission mechanism (from the news to prices, step by step), the instruments it involves \
(only from {instruments}), the expected direction (up, down, or spread for the relative strength of two \
instruments), the horizon in trading days, and the ref of every article of today it is based on (N1, \
N2, ..., only from today's list). Do not write formulas, factor definitions or trading rules. Record an \
empty list if the news gives no clear reason.
You have at most {max_rounds} rounds; the last one may only call record_hypotheses."""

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
    The agent's tools as Converse toolSpec entries: four read-only queries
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
# Agent

# One agent run and its tools
class Agent:
    """
    HY2 The hypothesis agent of one run: today's relevant articles by ref,
    the conversation and the tool calls.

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
        self.messages = []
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
            cited = [str(r).strip() for r in item.get("cited_news_ids") or []]
            hypothesis = {"hypothesis_id": f"{self.day:%Y-%m-%d}-{self.first_number + len(kept):02d}",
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
                dropped.append("; ".join(problems))
                continue
            kept.append(hypothesis)
        self.hypotheses = kept

        return {"recorded": [h["hypothesis_id"] for h in kept], "dropped": dropped}

    # One tool call
    def use(self, use):
        """
        Run one tool call of the model and log it; a call that fails comes
        back to the model as an error result.

        Parameters
        ----------
        use : dict
            Converse toolUse block: {toolUseId, name, input}.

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
                    FINAL_TOOL: lambda: self.record_hypotheses(given.get("hypotheses"))}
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
        print_event("agent_tool", {"run_id": self.run, "round": self.rounds, "tool": name, "ok": ok,
                                   "input": json.dumps(given, ensure_ascii=False)[:500]})
        print(f"HY2 round {self.rounds}: {name} {'ok' if ok else content['text']}")

        return {"toolResult": {"toolUseId": use.get("toolUseId"), "content": [content],
                               **({} if ok else {"status": "error"})}}

    # The rounds
    def work(self):
        """
        HY2 Run the rounds until the model records the hypotheses, the day's
        cost limit is reached or max_rounds is used; the last round may only
        call record_hypotheses.

        Returns
        -------
        hypotheses : list of dict or None
            Hypotheses recorded, with hypothesis_id; None if the day's cost
            limit stopped the agent before record_hypotheses.

        Raises
        ------
        LlmError
            If Bedrock refused a request or the model did not answer with a tool.
        """

        config = self.config
        system = SYSTEM.format(instruments=", ".join(config["instruments"]), day=self.day,
                               max_hypotheses=config["max_hypotheses"], max_read=config["max_read_articles"],
                               max_rounds=config["max_rounds"])
        specs = tools(config)
        final = [s for s in specs if s["toolSpec"]["name"] == FINAL_TOOL]
        room = (config["max_input_tokens"] - REQUEST_OVERHEAD_TOKENS) * CHARS_PER_TOKEN
        self.messages = [{"role": "user", "content": [{"text": self.opening()}]}]
        while self.hypotheses is None and self.rounds < config["max_rounds"]:
            self.rounds += 1
            last = self.rounds == config["max_rounds"]
            # Drop the texts read so far when the conversation would not fit the input limit
            if len(json.dumps(self.messages, ensure_ascii=False)) + len(system) + len(json.dumps(specs)) > room:
                for content in self._reads:
                    for article in content["json"]["articles"]:
                        article["text"] = DROPPED
                self._reads = []
            message = self.llm.turn(f"HY2 agent round {self.rounds}", system, self.messages,
                                    final if last else specs, FINAL_TOOL if last else None)
            if message is None:
                break
            self.messages.append(message)
            uses = [c["toolUse"] for c in message["content"] if "toolUse" in c]
            self.messages.append({"role": "user", "content": [self.use(u) for u in uses]})
            print_event("agent_round", {"run_id": self.run, "round": self.rounds, "tools": [u.get("name") for u in uses],
                                        "cost_usd": round(self.llm.cost, 6)})

        return self.hypotheses
