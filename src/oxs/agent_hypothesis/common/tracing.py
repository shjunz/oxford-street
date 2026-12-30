"""
tracing.py - The trace of one run of oxs_hypothesis for AgentCore Observability.
"""

# The task oxs-research starts Python with opentelemetry-instrument, which
# records a span for every agent, model call and tool call and sends them to
# CloudWatch (settings: TRACE_LOG_GROUP in infra/compute_stack.py). Here is only
# the span around the run, so that they are one trace, and session.id = run_id,
# so that the trace and the audit file are found from each other. Without
# opentelemetry-instrument the span goes nowhere, and without the agent extra
# there is none. The exporter sends in the background and only logs its errors,
# so a trace that cannot be sent does not fail the run.

# %%
# Imports
from contextlib import contextmanager

# %%
# Trace

# One run as one trace
@contextmanager
def traced(name, session, **attributes):
    """
    Put everything done inside into one trace.

    Parameters
    ----------
    name : str
        Name of the first span.
    session : str
        session.id of every span, the run_id.
    **attributes
        Further attributes of the first span.
    """

    try:
        from opentelemetry import baggage, context, trace
    except ImportError:
        yield
        return

    # The distro copies session.id from the baggage to every span
    token = context.attach(baggage.set_baggage("session.id", session))
    try:
        with trace.get_tracer("oxs.agent_hypothesis").start_as_current_span(
                name, attributes={"session.id": session, **attributes}):
            yield
    finally:
        context.detach(token)
