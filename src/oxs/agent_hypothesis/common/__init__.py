'''
oxs.agent_hypothesis.common - What the summaries, the agents and the engines share.

Files:
    llm.py         config.yaml, the Amazon Bedrock calls, the daily cost limit, the audit log and the schema checks
    desk.py        Desk: today's articles, the read-only tools and the checks of a hypothesis
    chat_agent.py  run_agent: one LangChain agent, with the cost limit and audit log of llm.py (needs the agent extra)
    tracing.py     traced: one trace per run for AgentCore Observability
'''
