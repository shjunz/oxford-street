'''
oxs.agent_hypothesis - oxs_hypothesis: news summaries and economic hypotheses for the Quant Researcher.

Files:
    __main__.py     command line
    config.yaml     models, prices, budget and limits
    workflow_hy.py  research_hypothesis: steps HY1-HY3; the fixed summary batches of HY2
    review.py       the Quant Researcher's review: step HY5
    agents/         supervisor.py, hypothesis.py, critic.py: one agent per file, with its prompt
    engines/        graph.py: the three agents take turns in a LangGraph graph
    common/         llm.py (Bedrock calls, cost limit), desk.py (tools, checks), chat_agent.py (LangChain),
                    tracing.py (one trace per run)

agents/, engines/graph.py and common/chat_agent.py need the agent extra, which the oxs image does not have and
the oxs-agent image has; workflow_hy imports engines/graph.py only inside research_hypothesis, so list and
review work without it.

Runs in the oxs-agent image (task oxs-research), so it must not import the modules
of oxs.research that need the research extra (scipy, statsmodels, numba).
'''
