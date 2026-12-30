"""
llm.py - Amazon Bedrock calls of oxs_hypothesis: step HY2, the daily cost limit and the schema checks.
"""

# One call is one summary batch of the workflow or one round of the agent: it
# sends the conversation so far through the Converse API with the tools, and
# toolChoice makes the model answer with tool calls, never free text (Amazon
# Nova Micro wraps plain-text JSON in a code block); a summary batch and the
# agent's last round name one tool. The cost of
# a call is its tokens times the prices in config.yaml; a call is not sent
# when the day's cost, earlier runs of the same trading day included, could
# pass the daily limit (monthly_budget_usd / trading_days_per_month).

# %%
# Imports
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker

from oxs.runtime.task import print_event, record_llm_call

# %%
# Constants

# Configuration of oxs_hypothesis: model, prices, budget, limits
CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.yaml"

# D3 schemas of the written records; the image copies this folder (Dockerfile)
SCHEMA_DIR = Path(__file__).resolve().parents[4] / "docs" / "3_architecture" / "Data_architecture" / "D3_physical" / "schemas"

# Characters per token used to estimate a request before it is sent: English text
# has about 4, so 3 overestimates and keeps a request under the input limit
CHARS_PER_TOKEN = 3

# Tokens of the request around the text (Converse wrapping, tool definition), added to the estimate
REQUEST_OVERHEAD_TOKENS = 1000

# Bedrock error code of a tool answer the model broke off; the same request is sent again up to RETRIES times
MODEL_ERROR = "ModelErrorException"
RETRIES = 2

# %%
# Configuration

# Agent configuration
def load_config(path=CONFIG_PATH):
    """
    The oxs_hypothesis configuration, with the daily cost limit worked out.

    Parameters
    ----------
    path : Path
        config.yaml.

    Returns
    -------
    config : dict
        The keys of config.yaml and daily_limit_usd = monthly_budget_usd /
        trading_days_per_month.

    Raises
    ------
    ValueError
        If a key is missing.

    Examples
    --------
    >>> round(load_config()["daily_limit_usd"], 4)
    0.1364
    """

    config = yaml.safe_load(path.read_text()) or {}
    keys = ("model", "region", "additional_request_fields", "prompt_version", "price_per_million", "monthly_budget_usd",
            "trading_days_per_month", "max_input_tokens", "max_output_tokens", "instruments", "max_hypotheses",
            "lookback_days", "max_rounds", "max_read_articles", "max_article_chars", "max_price_days", "engine",
            "max_revisions", "agents")
    missing = [k for k in keys if k not in config]
    if missing:
        raise ValueError(f"{path}: missing {', '.join(missing)}")
    config["daily_limit_usd"] = config["monthly_budget_usd"] / config["trading_days_per_month"]

    return config

# Configuration of one agent of the langgraph engine
def agent_config(config, name):
    """
    The configuration with one agent's own values from `agents` in place of
    the common ones.

    Parameters
    ----------
    config : dict
        load_config.
    name : str
        Agent: supervisor, hypothesis or critic.

    Returns
    -------
    config : dict
        The same keys, for this agent.

    Raises
    ------
    ValueError
        If the agent has its own model without its own price_per_million.

    Examples
    --------
    >>> agent_config({"max_rounds": 10, "agents": {"critic": {"max_rounds": 6}}}, "critic")["max_rounds"]
    6
    """

    own = config["agents"].get(name) or {}
    if "model" in own and "price_per_million" not in own:
        raise ValueError(f"config.yaml: agents.{name} has its own model but no price_per_million")

    return {**config, **own}

# %%
# Schemas

# D3 schema
def load_schema(name):
    """
    One D3 schema.

    Parameters
    ----------
    name : str
        Schema name, e.g. 'news-summary' for news-summary.schema.json.

    Returns
    -------
    schema : dict
        Parsed JSON schema.
    """

    return json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text())

# Errors of a record against its schema
def schema_errors(name, document):
    """
    Errors of a record against one D3 schema, with date and date-time formats
    checked.

    Parameters
    ----------
    name : str
        Schema name.
    document : dict
        Record.

    Returns
    -------
    errors : list of str
        One '<field path>: <message>' per error. Empty if the record matches.

    Examples
    --------
    >>> schema_errors("hypothesis-review", {"hypothesis_id": "2026-12-28-01", "reviewed_at": "2026-12-29T09:00:00Z",
    ...                                     "reviewer": "qr", "status": "rejected"})
    ["<root>: 'reason' is a required property"]
    """

    validator = Draft202012Validator(load_schema(name), format_checker=FormatChecker())

    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}" for e in validator.iter_errors(document)]

# %%
# Calls

# Model answer that cannot be used
class LlmError(RuntimeError):
    """
    The model did not answer with the tool, or Bedrock refused the request.
    """

# Bedrock runtime client
def bedrock_client(region):
    """
    Bedrock runtime client; credentials from the ECS task role, or locally
    from `aws login`.

    Parameters
    ----------
    region : str
        AWS Region.

    Returns
    -------
    client : botocore.client.BaseClient
        bedrock-runtime client.
    """

    import boto3
    from botocore.config import Config

    return boto3.client("bedrock-runtime", region_name=region,
                        config=Config(retries={"mode": "standard", "max_attempts": 5}, read_timeout=120))

# Estimated input tokens of a request
def estimate_tokens(*texts):
    """
    Input tokens of a request, overestimated from its characters.

    Parameters
    ----------
    *texts : str
        Texts of the request: system prompt, user message, tool schema.

    Returns
    -------
    tokens : int
        Estimated tokens.

    Examples
    --------
    >>> estimate_tokens("x" * 3000)
    2000
    """

    return sum(len(t) for t in texts) // CHARS_PER_TOKEN + REQUEST_OVERHEAD_TOKENS

# LLM calls of one run under the daily cost limit
class Llm:
    """
    Sends the calls of one run (summary batches, agent rounds) through the Converse API and keeps
    their cost under the day's limit.

    Parameters
    ----------
    config : dict
        load_config.
    trading_day : datetime.date
        Trading day of the news, written in every call's record.
    spent_before : float
        USD of the earlier runs of the same trading day.
    client : object or None
        bedrock-runtime client, or a fake with a `converse` method in tests;
        bedrock_client(config["region"]) if None.
    run_id : str or None
        Run id, written in the call's log line.
    """

    def __init__(self, config, trading_day, spent_before=0.0, client=None, run_id=None):
        self.config = config
        self.trading_day = trading_day
        self.spent_before = spent_before
        self.client = client
        self.run_id = run_id
        self.cost = 0.0
        self.capped = False
        self.calls = 0
        # Conversation of each agent's previous call and how many of its messages are in the audit log
        self._conversations = {}

    # Cost of some tokens
    def price(self, input_tokens, output_tokens, config=None):
        """
        USD of some tokens at the configured prices.

        Parameters
        ----------
        input_tokens : int
            Input tokens.
        output_tokens : int
            Output tokens.
        config : dict or None
            agent_config of the agent that calls; the common configuration if None.

        Returns
        -------
        cost : float
            USD.
        """

        prices = (config or self.config)["price_per_million"]

        return (input_tokens * prices["input"] + output_tokens * prices["output"]) / 1_000_000

    # Room left today
    def fits(self, input_tokens, config=None):
        """
        Whether a call of some input tokens, with the longest answer, stays
        within the day's limit; a call that does not marks the run capped.

        Parameters
        ----------
        input_tokens : int
            Estimated input tokens.
        config : dict or None
            agent_config of the agent that calls; the common configuration if None.

        Returns
        -------
        fits : bool
            True if the call can be sent.
        """

        worst = self.price(input_tokens, (config or self.config)["max_output_tokens"], config)
        if self.spent_before + self.cost + worst > self.config["daily_limit_usd"]:
            self.capped = True
            return False

        return True

    # Cost, audit log and log line of one answered call
    def record(self, agent, step, system, new, tools, uses, usage, stop_reason, started, seconds, config=None):
        """
        Add the cost of one answered call to the run and write the call into
        the audit log and the log.

        Parameters
        ----------
        agent : str
            Who called: summary, hypothesis, supervisor or critic.
        step : str
            Step name with the round.
        system : str
            System prompt.
        new : list of dict
            Converse messages added since the previous call of the same conversation.
        tools : list of str
            Names of the tools offered.
        uses : list of dict
            Tool calls of the answer: {name, input}.
        usage : dict
            {inputTokens, outputTokens}.
        stop_reason : str
            Converse stopReason.
        started : datetime.datetime
            Time of the request (UTC).
        seconds : float
            Duration of the request.
        config : dict or None
            agent_config of the agent that calls; the common configuration if None.
        """

        model = (config or self.config)["model"]
        input_tokens, output_tokens = usage.get("inputTokens", 0), usage.get("outputTokens", 0)
        cost = self.price(input_tokens, output_tokens, config)
        self.cost += cost
        self.calls += 1
        record = {"step": step, "agent": agent, "trading_day": self.trading_day.isoformat(), "model": model,
                  "started_at": started.strftime("%Y-%m-%dT%H:%M:%SZ"), "seconds": round(seconds, 3),
                  "input": {"system": system, "messages": new, "tools": tools},
                  "output": {"tool_uses": [{"name": u.get("name"), "input": u.get("input")} for u in uses]},
                  "stop_reason": stop_reason, "input_tokens": input_tokens, "output_tokens": output_tokens,
                  "cost_usd": round(cost, 6)}
        record_llm_call(record)
        print_event("llm_call", {"run_id": self.run_id, "step": step, "agent": agent,
                                 "trading_day": record["trading_day"], "model": model, "seconds": record["seconds"],
                                 "stop_reason": stop_reason, "tools": [u.get("name") for u in uses],
                                 "input_tokens": input_tokens, "output_tokens": output_tokens,
                                 "cost_usd": record["cost_usd"]})
        print(f"{step}: {input_tokens} input + {output_tokens} output tokens, ${cost:.5f}, {seconds:.1f}s, "
              f"{stop_reason}, tools {', '.join(u.get('name', '?') for u in uses) or 'none'}")

    # One round: the conversation so far, answered with tool calls
    def turn(self, step, system, messages, tools, final=None, agent="hypothesis"):
        """
        HY2 Send the conversation with some tools and get the model's
        tool calls; record the call for the audit log and as a log line.

        Parameters
        ----------
        step : str
            Step name with the round, e.g. "HY2 agent round 3".
        system : str
            System prompt.
        messages : list of dict
            Converse messages so far; the last one is the user's.
        tools : list of dict
            Converse toolSpec entries: {"toolSpec": {"name", "description", "inputSchema"}}.
        final : str or None
            Tool the model must use (toolChoice tool); any of `tools` if None.
        agent : str
            Who calls: summary or hypothesis; each has its own conversation in the audit log.

        Returns
        -------
        message : dict or None
            The model's message: {"role": "assistant", "content": [...]} with
            at least one toolUse block; None if the call would pass the day's
            limit and was not sent.

        Raises
        ------
        LlmError
            If the request is over max_input_tokens, Bedrock refused it (a
            ModelErrorException after RETRIES more tries), or the model
            answered without a tool.
        """

        tokens = estimate_tokens(system, json.dumps(messages, ensure_ascii=False), json.dumps(tools))
        if tokens > self.config["max_input_tokens"]:
            raise LlmError(f"{step}: about {tokens} input tokens, over max_input_tokens")
        if not self.fits(tokens):
            print(f"{step}: not sent, the day's LLM cost would pass ${self.config['daily_limit_usd']:.4f}")
            return None

        choice = {"tool": {"name": final}} if final else {"any": {}}
        request = {
            "modelId": self.config["model"],
            "system": [{"text": system}],
            "messages": messages,
            "toolConfig": {"tools": tools, "toolChoice": choice},
            "inferenceConfig": {"maxTokens": self.config["max_output_tokens"], "temperature": 0},
        }
        if self.config["additional_request_fields"]:
            request["additionalModelRequestFields"] = self.config["additional_request_fields"]
        client = self.client = self.client or bedrock_client(self.config["region"])
        started = datetime.now(timezone.utc)
        clock = time.monotonic()
        for attempt in range(RETRIES + 1):
            try:
                response = client.converse(**request)
                break
            except Exception as exc:
                code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
                if code == MODEL_ERROR and attempt < RETRIES:
                    print(f"{step}: {MODEL_ERROR}, sent again ({attempt + 1} of {RETRIES})")
                    continue
                raise LlmError(f"{step}: Bedrock refused the request: {exc}") from exc
        seconds = time.monotonic() - clock

        message = response.get("output", {}).get("message", {"role": "assistant", "content": []})
        uses = [c["toolUse"] for c in message.get("content", []) if "toolUse" in c]
        stop_reason = response.get("stopReason", "")

        # Counted even when the answer cannot be used. The audit log gets only the messages added since the previous
        # call of the same conversation (the model's last message and the tool results), copied before later rounds
        # shorten them, so the rounds of an agent read one after another give the whole conversation
        previous, logged = self._conversations.get(agent, (None, 0))
        new = json.loads(json.dumps(messages[logged if messages is previous else 0:], ensure_ascii=False))
        self._conversations[agent] = (messages, len(messages))
        self.record(agent, step, system, new, [t["toolSpec"]["name"] for t in tools], uses, response.get("usage", {}),
                    stop_reason, started, seconds)

        if not uses:
            raise LlmError(f"{step}: the model answered without a tool (stopReason {stop_reason})")

        return message
