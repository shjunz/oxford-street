"""
test_llm.py - Unit tests of oxs.research.hypothesis.llm: Converse calls through one tool and the daily cost limit.
"""

# %%
# Imports
from datetime import date

import pytest

from oxs.research.hypothesis import llm
from oxs.runtime import storage, task
from tests.fakes import FakeBedrock

# %%
# Helpers

DAY = date(2026, 12, 28)
SCHEMA = {"type": "object", "properties": {"x": {"type": "integer"}}, "required": ["x"]}

# One run's calls with the configuration of config.yaml, overridden by `config`
def _llm(client, spent_before=0.0, **config):
    return llm.Llm({**llm.load_config(), **config}, DAY, spent_before, client, "20261228T231500Z")

# One call of the test tool
def _call(model):
    return model.call("②.4 test", "system", "user", "record_x", "Record x", SCHEMA)

# %%
# Calls

def test_call_answers_through_the_tool():
    """
    The request names the tool in toolChoice and asks for a deterministic
    answer; the tool's input comes back and the tokens are priced.
    """

    client = FakeBedrock({"record_x": {"x": 1}})
    model = _llm(client)
    assert _call(model) == {"x": 1}
    request, = client.requests
    assert request["modelId"] == "amazon.nova-micro-v1:0"
    assert request["toolConfig"]["toolChoice"] == {"tool": {"name": "record_x"}}
    assert request["toolConfig"]["tools"][0]["toolSpec"]["inputSchema"] == {"json": SCHEMA}
    assert request["inferenceConfig"]["temperature"] == 0
    assert model.cost == pytest.approx((1000 * 0.049 + 100 * 0.196) / 1e6) and model.calls == 1

def test_answer_without_the_tool_fails_but_is_paid():
    """
    A text answer raises LlmError; its tokens still count for the day.
    """

    model = _llm(FakeBedrock({}))
    with pytest.raises(llm.LlmError, match="without the tool"):
        _call(model)
    assert model.cost > 0

def test_refused_request_fails():
    """
    An error of Bedrock (e.g. access denied) becomes LlmError.
    """

    with pytest.raises(llm.LlmError, match="refused"):
        _call(_llm(FakeBedrock({"record_x": RuntimeError("AccessDeniedException")})))

def test_call_over_the_input_limit_is_not_sent():
    """
    A request estimated over max_input_tokens raises before it is sent.
    """

    client = FakeBedrock({"record_x": {"x": 1}})
    with pytest.raises(llm.LlmError, match="max_input_tokens"):
        _call(_llm(client, max_input_tokens=500))
    assert client.requests == []

def test_daily_limit_stops_the_call():
    """
    With the earlier runs of the day near the limit, the call is not sent,
    returns None and marks the run capped.
    """

    client = FakeBedrock({"record_x": {"x": 1}})
    model = _llm(client, spent_before=llm.load_config()["daily_limit_usd"] - 0.0001)
    assert _call(model) is None and model.capped and client.requests == []

def test_calls_kept_for_the_audit_log_only_on_s3(monkeypatch):
    """
    Each call goes into the audit log's llm_calls with the S3 backend only.
    """

    task._LLM_CALLS.clear()
    _call(_llm(FakeBedrock({"record_x": {"x": 1}})))
    assert task._LLM_CALLS == []
    monkeypatch.setattr(storage, "BUCKET", "oxs-test")
    _call(_llm(FakeBedrock({"record_x": {"x": 2}})))
    call, = task._LLM_CALLS
    assert call["output"] == {"x": 2} and call["input_tokens"] == 1000 and call["trading_day"] == "2026-12-28"
    task._LLM_CALLS.clear()

def test_model_error_is_sent_again():
    """
    A ModelErrorException is sent again up to RETRIES times; the request
    carries the model's own fields from config.yaml.
    """

    class ModelError(Exception):
        response = {"Error": {"Code": "ModelErrorException"}}

    client = FakeBedrock({"record_x": {"x": 1}})
    answer = client.converse
    failures = iter([ModelError(), ModelError()])
    client.converse = lambda **request: (_ for _ in ()).throw(e) if (e := next(failures, None)) else answer(**request)
    assert _call(_llm(client)) == {"x": 1}
    assert client.requests[0]["additionalModelRequestFields"] == {"inferenceConfig": {"topK": 1}}

def test_model_error_after_retries_fails():
    """
    A ModelErrorException on every try becomes LlmError.
    """

    class ModelError(Exception):
        response = {"Error": {"Code": "ModelErrorException"}}

    with pytest.raises(llm.LlmError, match="ModelErrorException|refused"):
        _call(_llm(FakeBedrock({"record_x": ModelError()})))
