"""Try the agent from the terminal.

  python run_demo.py --fake "find me y2k tops under $50"   # no API key needed
  python run_demo.py "find me y2k tops under $50"          # uses OpenAI (needs .env)
"""
import sys

from dotenv import load_dotenv

from agent import run_agent
from agent.llm import DEMO_SCRIPT, FakeLLM, OpenAILLM


def show_progress(event):
    if event["type"] == "tool_start":
        print(f"  ... {event['label']}")


def main():
    load_dotenv()
    args = [a for a in sys.argv[1:] if a != "--fake"]
    message = " ".join(args) or "find me y2k tops under $50"
    llm = FakeLLM(DEMO_SCRIPT) if "--fake" in sys.argv else OpenAILLM()

    result = run_agent(message, user_id="demo-user", llm=llm, on_progress=show_progress)

    print("\n" + result["reply"])
    print(f"\nsearch source: {result['search_source']}")
    for card in result["outfits"]:
        print(f"\n{card['title']}")
        for item in card["closet_items"]:
            print(f"  from your closet: {item['description']}")
        for l in card["listings"]:
            print(f"  to buy: {l['title']} | ${l['price']:.2f} | {l['seller']} | {l['url']}")
    print("\ntool calls:", " -> ".join(t["tool"] for t in result["trace"]))


if __name__ == "__main__":
    main()
