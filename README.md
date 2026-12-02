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

## How it's laid out

```
server.py          HTTP API (chat, streaming progress)
agent/
  loop.py          the agent loop (tool calls, limits, error handling)
  llm.py           OpenAI wrapper + a fake model for testing
  ai.py            embedding (and vision) calls the tools can use
  prompts.py       system prompt
  tools/
    __init__.py    tool registry
    schemas.py     tool definitions the model sees
    search.py      search_products (retry, fallback, budget + secondhand checks)
    shopify.py     Shopify Global Catalog MCP client
    ranking.py     rank_products, recommend_outfits
    categories.py  clothing categories shared by the tools
    stubs.py       fake tools until the real ones are ready
data/fallback_sample.json   placeholder backup data
docs/TOOL_CONTRACTS.md      inputs/outputs for every tool
docs/API.md                 endpoints for the frontend
tests/
```

## Status

- [x] agent loop with tool call limit and error handling
- [x] `search_products` on the live Shopify catalog, with one retry and a fallback
- [x] first version of `rank_products`, `recommend_outfits`
- [x] HTTP API for the frontend: `/chat` and `/chat/stream` (`docs/API.md`)
- [ ] real `analyze_style`, `analyze_closet`, `save_closet`, `retrieve_memory` (still stubs)
- [ ] closet + feedback endpoints (need storage)
- [ ] frontend hookup
- [ ] real backup dataset
