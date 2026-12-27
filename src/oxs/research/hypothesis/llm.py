"""
llm.py - Amazon Bedrock calls of the oxs_hypothesis workflow: step ②.4, the daily cost limit and the schema checks.
"""

# One call sends one request through the Converse API with one tool whose
# input schema is the JSON the step wants, and toolChoice names that tool, so
# the answer is the tool's input, never free text (Amazon Nova Micro wraps
# plain-text JSON in a code block). The cost of a call is its tokens times the
# prices in config.yaml; a call is not sent when the day's cost, earlier runs
# of the same trading day included, could pass the daily limit
# (monthly_budget_usd / trading_days_per_month).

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

# Configuration of the workflow: model, prices, budget, limits
CONFIG_PATH = Path(__file__).with_name("config.yaml")

# D3 schemas of the written records; the image copies this folder (Dockerfile)
SCHEMA_DIR = Path(__file__).resolve().parents[4] / "docs" / "architecture" / "Data_architecture" / "D3_physical" / "schemas"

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

# Workflow configuration
def load_config(path=CONFIG_PATH):
    """
    The workflow configuration, with the daily cost limit worked out.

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
    0.0909
    """

    config = yaml.safe_load(path.read_text()) or {}
    keys = ("model", "region", "additional_request_fields", "prompt_version", "price_per_million", "monthly_budget_usd", "trading_days_per_month",
            "max_input_tokens", "max_output_tokens", "instruments", "max_hypotheses", "lookback_days")
    missing = [k for k in keys if k not in config]
    if missing:
        raise ValueError(f"{path}: missing {', '.join(missing)}")
    config["daily_limit_usd"] = config["monthly_budget_usd"] / config["trading_days_per_month"]

    return config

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
    Sends the run's Converse requests and keeps their cost under the day's
    limit.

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

    # Cost of some tokens
    def price(self, input_tokens, output_tokens):
        """
        USD of some tokens at the configured prices.

        Parameters
        ----------
        input_tokens : int
            Input tokens.
        output_tokens : int
            Output tokens.

        Returns
        -------
        cost : float
            USD.
        """

        prices = self.config["price_per_million"]

        return (input_tokens * prices["input"] + output_tokens * prices["output"]) / 1_000_000

    # Room left today
    def fits(self, input_tokens):
        """
        Whether a call of some input tokens, with the longest answer, stays
        within the day's limit; a call that does not marks the run capped.

        Parameters
        ----------
        input_tokens : int
            Estimated input tokens.

        Returns
        -------
        fits : bool
            True if the call can be sent.
        """

        worst = self.price(input_tokens, self.config["max_output_tokens"])
        if self.spent_before + self.cost + worst > self.config["daily_limit_usd"]:
            self.capped = True
            return False

        return True

    # One Converse request answered through one tool
    def call(self, step, system, user, tool_name, tool_description, tool_schema):
        """
        ②.4 Send one request whose answer is the input of one tool, and
        record the call for the audit log and as a log line.

        Parameters
        ----------
        step : str
            Step name, e.g. "②.4 filter and summarise".
        system : str
            System prompt.
        user : str
            User message.
        tool_name : str
            Tool the model must use.
        tool_description : str
            What the tool records.
        tool_schema : dict
            JSON schema of the tool's input: the answer.

        Returns
        -------
        answer : dict or None
            The tool's input; None if the call would pass the day's limit and
            was not sent.

        Raises
        ------
        LlmError
            If the request is over max_input_tokens, Bedrock refused it (a
            ModelErrorException after RETRIES more tries), or the model
            answered without the tool.
        """

        schema_text = json.dumps(tool_schema)
        tokens = estimate_tokens(system, user, schema_text)
        if tokens > self.config["max_input_tokens"]:
            raise LlmError(f"{step}: about {tokens} input tokens, over max_input_tokens")
        if not self.fits(tokens):
            print(f"{step}: not sent, the day's LLM cost would pass ${self.config['daily_limit_usd']:.4f}")
            return None

        tool = {"toolSpec": {"name": tool_name, "description": tool_description, "inputSchema": {"json": tool_schema}}}
        request = {
            "modelId": self.config["model"],
            "system": [{"text": system}],
            "messages": [{"role": "user", "content": [{"text": user}]}],
            "toolConfig": {"tools": [tool], "toolChoice": {"tool": {"name": tool_name}}},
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

        # Tokens and cost, counted even when the answer cannot be used
        usage = response.get("usage", {})
        input_tokens, output_tokens = usage.get("inputTokens", 0), usage.get("outputTokens", 0)
        cost = self.price(input_tokens, output_tokens)
        self.cost += cost
        self.calls += 1
        content = response.get("output", {}).get("message", {}).get("content", [])
        answer = next((c["toolUse"]["input"] for c in content if "toolUse" in c and c["toolUse"].get("name") == tool_name),
                      None)
        stop_reason = response.get("stopReason", "")

        # The whole call in the audit log, its size and cost in the log
        record = {"step": step, "trading_day": self.trading_day.isoformat(), "model": self.config["model"],
                  "started_at": started.strftime("%Y-%m-%dT%H:%M:%SZ"), "seconds": round(seconds, 3),
                  "input": {"system": system, "messages": request["messages"], "tool": tool},
                  "output": answer, "stop_reason": stop_reason, "input_tokens": input_tokens,
                  "output_tokens": output_tokens, "cost_usd": round(cost, 6)}
        record_llm_call(record)
        print_event("llm_call", {"run_id": self.run_id, "step": step, "trading_day": record["trading_day"],
                                 "model": record["model"], "seconds": record["seconds"], "stop_reason": stop_reason,
                                 "input_tokens": input_tokens, "output_tokens": output_tokens, "cost_usd": record["cost_usd"]})
        print(f"{step}: {input_tokens} input + {output_tokens} output tokens, ${cost:.5f}, {seconds:.1f}s, {stop_reason}")

        if answer is None:
            raise LlmError(f"{step}: the model answered without the tool {tool_name} (stopReason {stop_reason})")

        return answer
