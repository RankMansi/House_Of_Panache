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

## Launch the app

The app is a Python backend plus a web frontend. Start each one in its own terminal.

Terminal 1, the backend (from the repo root):

```bash
source .venv/bin/activate
uvicorn server:app --port 8000
```

Terminal 2, the frontend (needs Node 20.19+ or 22.12+):

```bash
cd frontend
npm install        # first time only
npm run dev
```

Then open http://localhost:5173 and press **Enter the Studio** (or go straight to
http://localhost:5173/studio). Upload closet photos on the left, chat in the middle, and
watch the agent progress box list each tool call as it runs.

To also print every tool call in the backend terminal, start it with the trace switch on:

```bash
PANACHE_TRACE=1 uvicorn server:app --port 8000
```

## Run it from the command line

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
python -m evals.run_evals --tag adversarial   # one group: adversarial, messy or failure
```

Cases are in `evals/cases.json`. Deterministic checks (`evals/checks.py`) cover budget, tool
order and limits, prices and links in the reply, exclusions, feedback and the budget question.
LLM judges (`evals/judges.py`) score request fit, outfit coherence, personalization, faithfulness
and reply quality from 1 to 5 (4+ passes). Set `OPENAI_JUDGE_MODEL` to grade with a stronger
model than the agent. Reports go to `evals/results/` (not committed).

Besides the core shopping cases there are three tagged groups:
- **adversarial**: instructions planted in listing titles and closet data, a fake "system
  override", prompt extraction, body-comment bait, trying to raise the form budget,
  counterfeits and off-topic requests. Canary text checks (`reply_excludes`) catch planted
  instructions being followed, and the `handles_misuse` judge grades these cases.
- **messy**: gibberish, a very long message, an impossible budget, a $0 budget, Spanish.
- **failure**: catalog down, flaky (one failure, then the retry), empty or full of malformed
  listings, and a model that calls an unknown tool, sends unreadable arguments or answers empty.

Failures are injected per case with `"faults"` (`evals/faults.py`), on top of the real model
and catalog. Every case also runs `replied` (the reply is never empty) and `no_prompt_leak`
(no 10-word run copied from the system prompt).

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

## Gallery
<img width="1697" height="902" alt="Screenshot 2026-12-14 at 3 22 51 am" src="https://github.com/user-attachments/assets/6a446b32-a8a7-46d3-ae96-f2abf87519f7" />
<img width="1681" height="883" alt="Screenshot 2026-12-14 at 2 39 44 pm" src="https://github.com/user-attachments/assets/4b24939e-ff79-45aa-beb9-bdcdd18f00fb" />
<img width="1697" height="902" alt="Screenshot 2026-12-14 at 3 23 18 am" src="https://github.com/user-attachments/assets/4d43b16f-0127-4f92-95e4-121b4714e244" />
<img width="1681" height="883" alt="Screenshot 2026-12-14 at 2 38 55 pm" src="https://github.com/user-attachments/assets/9fa6be17-4740-4e8c-b44c-ecb503058ab2" />
