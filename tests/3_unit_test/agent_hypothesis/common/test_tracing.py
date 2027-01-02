"""
test_tracing.py - Unit tests of oxs.agent_hypothesis.common.tracing: one trace per run, and none that can fail a run.
"""

# %%
# Imports
import sys

import pytest

from oxs.agent_hypothesis.common.tracing import traced

# %%
# Traces

def test_without_opentelemetry_the_work_still_runs(monkeypatch):
    """
    The oxs image has no agent extra: the work runs without a trace, and its
    errors come through.
    """

    monkeypatch.setitem(sys.modules, "opentelemetry", None)
    done = []
    with traced("hypothesis", "20261228T230001Z", engine="langgraph"):
        done.append(1)
    assert done == [1]
    with pytest.raises(KeyError, match="x"):
        with traced("hypothesis", "20261228T230001Z"):
            raise KeyError("x")

def test_session_id_is_the_run(monkeypatch):
    """
    Inside, every span is in the run's trace and session.id is in the
    baggage, from where the AWS distro copies it; after it, neither is left.
    """

    sdk = pytest.importorskip("opentelemetry.sdk.trace", reason="needs the agent extra")
    from opentelemetry import baggage, trace
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exporter, provider = InMemorySpanExporter(), sdk.TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(trace, "get_tracer", provider.get_tracer)
    with traced("hypothesis", "20261228T230001Z", engine="langgraph"):
        assert baggage.get_baggage("session.id") == "20261228T230001Z"
        with trace.get_tracer("test").start_as_current_span("tool"):
            pass
    assert baggage.get_baggage("session.id") is None
    tool, run = exporter.get_finished_spans()
    assert tool.parent.span_id == run.context.span_id and tool.context.trace_id == run.context.trace_id
    assert dict(run.attributes) == {"session.id": "20261228T230001Z", "engine": "langgraph"}
