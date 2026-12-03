"""The contract for every tool: name, what it does, and its arguments.

This is what the model sees. If you change a tool's inputs, change it here too
and update docs/TOOL_CONTRACTS.md.
"""


def _tool(name, description, properties=None, required=None):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties or {},
                "required": required or [],
            },
        },
    }


TOOL_SCHEMAS = [
    _tool(
        "analyze_style",
        "Turn style keywords and/or a moodboard screenshot into a style profile.",
        {
            "keywords": {"type": "array", "items": {"type": "string"}},
            "image_id": {"type": "string", "description": "id of an uploaded moodboard image"},
        },
    ),
    _tool(
        "analyze_closet",
        "Look at uploaded closet photos and label each item (type, color, style tags).",
        {"image_ids": {"type": "array", "items": {"type": "string"}}},
        ["image_ids"],
    ),
    _tool(
        "save_closet",
        "Save the items from the last analyze_closet call to the user's closet.",
        {
            "item_ids": {
                "type": "array",
                "items": {"type": "string"},
                "description": "which analyzed items to save. leave empty to save all of them",
            }
        },
    ),
    _tool(
        "retrieve_memory",
        "Load the user's style profile, preferences, past feedback, and the closet items "
        "relevant to this request.",
        {"query": {"type": "string", "description": "what the user is asking for"}},
        ["query"],
    ),
    _tool(
        "search_products",
        "Search live secondhand listings. Budget and secondhand are enforced in code.",
        {
            "query": {"type": "string", "description": "style description, e.g. 'y2k denim jacket'"},
            "budget_max": {"type": "number", "description": "the user's budget in USD for one whole outfit "
                           "(everything they would buy for it). only pass a budget the user gave"},
            "image_id": {"type": "string", "description": "optional inspiration photo to search by"},
            "limit": {"type": "integer", "description": "how many listings, default 10"},
        },
        ["query"],
    ),
    _tool(
        "rank_products",
        "Score the listings found so far on style match, price, and whether they fill a closet gap.",
        {
            "listing_ids": {
                "type": "array",
                "items": {"type": "string"},
                "description": "leave empty to rank every listing found in this request",
            }
        },
    ),
    _tool(
        "recommend_outfits",
        "Build full outfits from the user's closet items plus the top-ranked listings.",
        {
            "listing_ids": {"type": "array", "items": {"type": "string"}},
            "occasion": {"type": "string"},
            "extras": {
                "type": "array",
                "items": {"type": "string", "enum": ["outerwear", "bag", "accessory"]},
                "description": "finishing pieces that suit the occasion (e.g. a bag and sunglasses "
                               "for a day out). filled from the closet first, then from listings "
                               "already found, then a quick search of its own. pass [] if none fit",
            },
            "single_item": {
                "type": "boolean",
                "description": "true when the user asked for one specific item (like 'a white tee'), "
                               "not an outfit or look. each result is then just that listing plus "
                               "closet pieces it goes with: nothing else is bought or searched for",
            },
        },
        ["extras"],
    ),
    _tool(
        "save_feedback",
        "Save the user's reaction to an outfit or listing so future rankings improve. "
        "Only call this when the user says they like or dislike something.",
        {
            "rating": {"type": "string", "enum": ["up", "down"]},
            "listing_ids": {"type": "array", "items": {"type": "string"},
                            "description": "the listings they mean, from this answer or last_shown_outfits"},
            "outfit_title": {"type": "string",
                             "description": "e.g. 'Outfit 2'. its items are looked up when listing_ids is empty"},
            "note": {"type": "string", "description": "what they said, in a few words"},
        },
        ["rating"],
    ),
]

# what the frontend progress panel shows while each tool runs
PROGRESS_LABELS = {
    "analyze_style": "Reading your style",
    "analyze_closet": "Reading your closet",
    "save_closet": "Saving your closet",
    "retrieve_memory": "Remembering your closet and preferences",
    "search_products": "Searching for secondhand pieces",
    "rank_products": "Ranking listings",
    "recommend_outfits": "Putting outfits together",
    "save_feedback": "Saving your feedback",
}
