# House of Panache

A closet-aware styling agent. It looks at what you own, learns your style, and puts together
outfits using your closet plus secondhand pieces you can actually buy.

COMS 4995 Designing LLM Agents, team Agentic Divas.exe.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # then add your OPENAI_API_KEY. don't commit .env
```

## Run it

```bash
python run_demo.py --fake "find me y2k tops under $50"   # scripted model, no API key
python run_demo.py "find me y2k tops under $50"          # real model
python run_demo.py --photos jeans.jpg tee.jpg -- "add these to my closet"
uvicorn server:app --reload --port 8000                  # API for the frontend, docs at /docs
pytest                                                    # tests, no network or key needed
```

## Evals

```bash
python -m evals.run_evals                     # real model + live catalog, checks + LLM judges
python -m evals.run_evals --no-judge          # deterministic checks only
python -m evals.run_evals --case single_white_tee --repeat 3
python -m evals.run_evals --offline           # catalog down, tests the backup data path
```

Cases are in `evals/cases.json`. Deterministic checks (`evals/checks.py`) cover budget, tool
order and limits, prices and links in the reply, exclusions, feedback and the budget question.
LLM judges (`evals/judges.py`) score request fit, outfit coherence, personalization, faithfulness
and reply quality from 1 to 5 (4+ passes). Set `OPENAI_JUDGE_MODEL` to grade with a stronger
model than the agent. Reports go to `evals/results/` (not committed).

## How it's laid out

```
server.py          HTTP API (chat, streaming progress, closet, feedback)
agent/
  loop.py          the agent loop (tool calls, limits, error handling)
  llm.py           OpenAI wrapper + a fake model for testing
  ai.py            vision + embedding calls the tools use
  store.py         per-user storage in data/users/ (not committed)
  prompts.py       system prompt
  tools/
    __init__.py    tool registry
    schemas.py     tool definitions the model sees
    style.py       analyze_style
    closet.py      analyze_closet, save_closet
    memory.py      retrieve_memory, save_feedback
    search.py      search_products (retry, fallback, budget + secondhand checks)
    shopify.py     Shopify Global Catalog MCP client
    ranking.py     rank_products, recommend_outfits
    categories.py  clothing categories shared by the tools
    stubs.py       old fake tools, not used anymore
data/fallback_sample.json   placeholder backup data
docs/TOOL_CONTRACTS.md      inputs/outputs for every tool
docs/API.md                 endpoints for the frontend
frontend/                   Vite + React app: landing page (/) and Studio (/studio)
  README.md                 design brief, how it maps to the API, how to run it
evals/                      eval cases, checks, LLM judges, report page
tests/
```

## Status

- [x] agent loop with tool call limit and error handling
- [x] `search_products` on the live Shopify catalog, with one retry and a fallback
- [x] `analyze_style`, `analyze_closet`, `save_closet`, `retrieve_memory`, `save_feedback`
- [x] `rank_products`, `recommend_outfits`
- [x] HTTP API for the frontend (`docs/API.md`)
- [x] frontend: landing page + Studio in `frontend/` (`cd frontend && npm install && npm run dev`)
- [ ] real backup dataset

Made by Agentic Divas: 
Farah Song | Mansi Rank | Esha Gohil | Hailey Gamer
