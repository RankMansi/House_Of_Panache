"""Try the agent from the terminal.

  python run_demo.py --fake "find me y2k tops under $50"     # scripted model, no API key
  python run_demo.py "find me y2k tops under $50"            # uses OpenAI (needs .env)
  python run_demo.py --photos jeans.jpg tee.jpg -- "add these to my closet"
  python run_demo.py --budget 40 --user farah "something for brunch"
"""
import argparse
import base64
from pathlib import Path

from dotenv import load_dotenv

from agent import run_agent
from agent.llm import DEMO_SCRIPT, FakeLLM, OpenAILLM


def show_progress(event):
    if event["type"] == "tool_start":
        print(f"  ... {event['label']}")


def main():
    load_dotenv()
    p = argparse.ArgumentParser()
    p.add_argument("message", nargs="*")
    p.add_argument("--fake", action="store_true", help="scripted model, no API key")
    p.add_argument("--photos", nargs="*", default=[], help="image files to upload with the message")
    p.add_argument("--budget", type=float)
    p.add_argument("--user", default="demo-user")
    a = p.parse_args()

    message = " ".join(a.message) or "find me y2k tops under $50"
    llm = FakeLLM(DEMO_SCRIPT) if a.fake else OpenAILLM()
    uploads = {Path(f).stem: base64.b64encode(Path(f).read_bytes()).decode() for f in a.photos}

    result = run_agent(message, user_id=a.user, llm=llm, uploads=uploads,
                       on_progress=show_progress,
                       preferences={"budget_max": a.budget} if a.budget is not None else {})

    print("\n" + result["reply"])
    print(f"\nsearch source: {result['search_source']}")
    for card in result["outfits"]:
        print(f"\n{card['title']}: {card['why']}")
        for item in card["closet_items"]:
            print(f"  from your closet: {item['description']}")
        for l in card["listings"]:
            print(f"  to buy: {l['title']} | ${l['price']:.2f} | {l['seller']} | {l['url']}")
    print("\ntool calls:", " -> ".join(t["tool"] for t in result["trace"]))


if __name__ == "__main__":
    main()
