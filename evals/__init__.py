"""Evaluations for the styling agent.

checks.py   deterministic checks: rules we can verify with code (budget, tool order, grounding)
judges.py   LLM judges: things only a model can grade (fit, coherence, faithfulness, tone)
cases.json  the requests we run the agent on, with what we expect from each
run_evals.py  runs the cases, applies both kinds of evaluator, writes a report
"""
