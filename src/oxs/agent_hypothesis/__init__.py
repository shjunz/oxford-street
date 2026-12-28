'''
oxs.agent_hypothesis - oxs_hypothesis: news summaries and economic hypotheses for the Quant Researcher.

Modules:
    llm         Amazon Bedrock calls (Converse API, a summary batch or an agent round per call), the daily cost limit, schema checks
    workflow    research_hypothesis: steps HY1–HY3; the fixed summary batches of HY2
    agent       the hypothesis agent of HY2: its read-only tools and rounds
    review      the Quant Researcher's review: step HY5

Runs in the oxs image (task oxs-research), so it must not import the modules
of oxs.research that need the research extra (scipy, statsmodels, numba).
'''
