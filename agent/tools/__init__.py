"""Tool registry. The agent loop only knows about this dict.

Every tool is a function fn(args: dict, ctx: dict) -> dict.
stubs.py still has the old fake versions if you need to run without a store.
"""
from .closet import analyze_closet, save_closet
from .memory import retrieve_memory, save_feedback
from .ranking import rank_products, recommend_outfits
from .schemas import PROGRESS_LABELS, TOOL_SCHEMAS
from .search import search_products
from .style import analyze_style

TOOLS = {
    "analyze_style": analyze_style,          # vision model -> style profile
    "analyze_closet": analyze_closet,        # vision model -> closet item tags
    "save_closet": save_closet,              # writes to the store, with embeddings
    "retrieve_memory": retrieve_memory,      # profile + preferences + feedback + relevant closet
    "search_products": search_products,      # Shopify catalog + fallback
    "rank_products": rank_products,          # style match, price, closet gap
    "recommend_outfits": recommend_outfits,  # closet pieces + top listings
    "save_feedback": save_feedback,          # thumbs up / down
}

__all__ = ["TOOLS", "TOOL_SCHEMAS", "PROGRESS_LABELS"]
