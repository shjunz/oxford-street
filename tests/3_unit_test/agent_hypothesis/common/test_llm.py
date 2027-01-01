"""
test_llm.py - Unit tests of oxs.agent_hypothesis.common.llm: one agent round through the Converse API and the daily cost limit.
"""

# %%
# Imports
from datetime import date

import pytest

from oxs.agent_hypothesis.common import llm
from oxs.runtime import storage, task
from tests.fakes import FakeBedrock

# %%
# Helpers

DAY = date(2026, 12, 28)
SCHEMA = {"type": "object", "properties": {"x": {"type": "integer"}}, "required": ["x"]}
TOOLS = [{"toolSpec": {"name": "record_x", "description": "Record x", "inputSchema": {"json": SCHEMA}}},
         {"toolSpec": {"name": "read_y", "description": "Read y", "inputSchema": {"json": {"type": "object"}}}}]

# One run's calls with the configuration of config.yaml, overridden by `config`
def _llm(client, spent_before=0.0, **config):
    """
    Calls of one run, answered by a fake client.
    """

    return llm.Llm({**llm.load_config(), **config}, DAY, spent_before, client, "20261228T231500Z")

# One round with the test tools
def _turn(model, messages=None, final=None):
    """
    Answer to one round with the test tools.
    """

    return model.turn("HY2 agent round 1", "system", messages or [{"role": "user", "content": [{"text": "user"}]}],
                      TOOLS, final)

# %%
# Calls

def test_turn_answers_with_tool_calls():
    """
    The request offers every tool with toolChoice any and asks for a
    deterministic answer; the model's message comes back and the tokens are
    priced.
    """

    client = FakeBedrock([[("record_x", {"x": 1})]])
    model = _llm(client)
    message = _turn(model)
    assert message["content"][0]["toolUse"]["input"] == {"x": 1}
    request, = client.requests
    assert request["modelId"] == "amazon.nova-micro-v1:0"
    assert request["toolConfig"]["toolChoice"] == {"any": {}}
    assert [t["toolSpec"]["name"] for t in request["toolConfig"]["tools"]] == ["record_x", "read_y"]
    assert request["inferenceConfig"]["temperature"] == 0
    assert model.cost == pytest.approx((1000 * 0.049 + 100 * 0.196) / 1e6) and model.calls == 1

def test_final_round_names_one_tool():
    """
    With `final`, toolChoice names that tool.
    """

    client = FakeBedrock([[("record_x", {"x": 1})]])
    _turn(_llm(client), final="record_x")
    assert client.choices() == [{"tool": {"name": "record_x"}}]

def test_answer_without_a_tool_fails_but_is_paid():
    """
    A text answer raises LlmError; its tokens still count for the day.
    """

    model = _llm(FakeBedrock([]))
    with pytest.raises(llm.LlmError, match="without a tool"):
        _turn(model)
    assert model.cost > 0

def test_refused_request_fails():
    """
    An error of Bedrock (e.g. access denied) becomes LlmError.
    """

    with pytest.raises(llm.LlmError, match="refused"):
        _turn(_llm(FakeBedrock([RuntimeError("AccessDeniedException")])))

def test_turn_over_the_input_limit_is_not_sent():
    """
    A request estimated over max_input_tokens raises before it is sent.
    """

    client = FakeBedrock([[("record_x", {"x": 1})]])
    with pytest.raises(llm.LlmError, match="max_input_tokens"):
        _turn(_llm(client, max_input_tokens=500))
    assert client.requests == []

def test_daily_limit_stops_the_turn():
    """
    With the earlier runs of the day near the limit, the round is not sent,
    returns None and marks the run capped.
    """

    client = FakeBedrock([[("record_x", {"x": 1})]])
    model = _llm(client, spent_before=llm.load_config()["daily_limit_usd"] - 0.0001)
    assert _turn(model) is None and model.capped and client.requests == []

def test_audit_log_keeps_only_the_new_messages(monkeypatch):
    """
    With the S3 backend each round goes into llm_calls with only the
    messages added since the previous round, copied as they were sent; nothing
    is kept locally.
    """

    task._LLM_CALLS.clear()
    _turn(_llm(FakeBedrock([[("record_x", {"x": 1})]])))
    assert task._LLM_CALLS == []
    monkeypatch.setattr(storage, "BUCKET", "oxs-test")
    model = _llm(FakeBedrock([[("read_y", {})], [("record_x", {"x": 2})]]))
    messages = [{"role": "user", "content": [{"text": "user"}]}]
    messages.append(_turn(model, messages))
    result = {"role": "user", "content": [{"toolResult": {"toolUseId": "t1-0", "content": [{"text": "y"}]}}]}
    messages.append(result)
    _turn(model, messages)
    result["content"][0]["toolResult"]["content"] = [{"text": "changed later"}]
    first, second = task._LLM_CALLS
    assert first["input"]["messages"] == messages[:1] and first["input"]["tools"] == ["record_x", "read_y"]
    assert [m["role"] for m in second["input"]["messages"]] == ["assistant", "user"]
    assert second["input"]["messages"][1]["content"][0]["toolResult"]["content"] == [{"text": "y"}]
    assert second["output"] == {"tool_uses": [{"name": "record_x", "input": {"x": 2}}]}
    assert second["step"] == "HY2 agent round 1" and second["trading_day"] == "2026-12-28"
    task._LLM_CALLS.clear()

def test_model_error_is_sent_again():
    """
    A ModelErrorException is sent again up to RETRIES times; the request
    carries the model's own fields from config.yaml.
    """

    class ModelError(Exception):
        response = {"Error": {"Code": "ModelErrorException"}}

    client = FakeBedrock([[("record_x", {"x": 1})]])
    answer = client.converse
    failures = iter([ModelError(), ModelError()])
    client.converse = lambda **request: (_ for _ in ()).throw(e) if (e := next(failures, None)) else answer(**request)
    assert _turn(_llm(client))["content"][0]["toolUse"]["input"] == {"x": 1}
    assert client.requests[0]["additionalModelRequestFields"] == {"inferenceConfig": {"topK": 1}}

def test_model_error_after_retries_fails():
    """
    A ModelErrorException on every try becomes LlmError.
    """

    class ModelError(Exception):
        response = {"Error": {"Code": "ModelErrorException"}}

    with pytest.raises(llm.LlmError, match="ModelErrorException|refused"):
        _turn(_llm(FakeBedrock([ModelError()] * 3)))
