"""Rough clothing categories. Closet items get one from the vision model,
listings get one guessed from the title. Used for closet gaps and for
making sure an outfit has a top, a bottom, shoes, and so on."""
import re

CATEGORIES = ["top", "bottom", "dress", "outerwear", "shoes", "bag", "accessory"]

# checked in this order, so "shirt dress" is a dress and "jean jacket" is outerwear
_WORDS = [
    ("dress", {"dress", "gown", "jumpsuit", "romper", "sundress"}),
    ("outerwear", {"jacket", "coat", "blazer", "parka", "trench", "bomber", "windbreaker",
                   "cardigan", "puffer", "anorak", "overcoat"}),
    ("shoes", {"shoes", "shoe", "sneakers", "sneaker", "boots", "boot", "heels", "loafers",
               "sandals", "flats", "pumps", "mules", "clogs", "trainers"}),
    ("bag", {"bag", "purse", "tote", "backpack", "clutch", "handbag", "satchel"}),
    ("bottom", {"jeans", "jean", "pants", "pant", "trousers", "skirt", "shorts", "leggings",
                "cargos", "slacks", "joggers", "culottes"}),
    ("top", {"tee", "shirt", "top", "blouse", "tank", "sweater", "hoodie", "crewneck",
             "sweatshirt", "polo", "camisole", "cami", "bodysuit", "jersey", "turtleneck",
             "pullover", "tunic", "corset", "vest", "henley"}),
    ("accessory", {"hat", "cap", "scarf", "belt", "necklace", "earrings", "sunglasses",
                   "bracelet", "ring", "beanie", "gloves", "tie", "watch"}),
]

# what a listing of each category still needs from the closet to be a full outfit
NEEDS = {
    "top": ["bottom", "shoes"],
    "bottom": ["top", "shoes"],
    "dress": ["shoes", "outerwear"],
    "outerwear": ["top", "bottom", "shoes"],
    "shoes": ["top", "bottom"],
    "bag": ["top", "bottom", "shoes"],
    "accessory": ["top", "bottom", "shoes"],
}


def words(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def guess_category(text):
    tokens = set(words(text))
    for category, vocab in _WORDS:
        if tokens & vocab:
            return category
    return None


def item_category(item):
    """Closet items should already have a category. Guess if an old one doesn't."""
    c = item.get("category")
    if c in CATEGORIES:
        return c
    return guess_category(item.get("type", "")) or guess_category(item.get("description", ""))
