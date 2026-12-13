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


# things for clothes rather than clothes. most of these words also turn up in real titles
# ("lace dress", "leopard pattern blouse", "palm trees shirt", "polish wool coat",
# "garment dyed tee"), so they only count right next to the item word they belong with.
_VOCAB = {category: vocab for category, vocab in _WORDS}
_SHOE_WORDS = _VOCAB["shoes"]
_BAG_WORDS = _VOCAB["bag"]
_CLOTHING_WORDS = set().union(*_VOCAB.values())
# never part of a wearable item's title
_NEVER_WORN = {
    "sticker", "stickers", "decal", "decals", "shoelace", "shoelaces", "insole", "insoles",
    "organizer", "organiser", "deodorizer", "shoehorn", "hanger", "hangers", "mannequin",
    "storage", "keychain", "svg", "pdf", "printable", "sewing",
    # "Vera Bradley Lunch Brunch Bag" came back for a brunch outfit
    "lunch", "lunchbox", "cooler", "thermos", "bento", "tumbler",
}
# not worn when they come right after one of these item words: "shoe laces", "cedar shoe
# tree", "bag charm", "boot brush", "dress pattern". "Lace dress" and "combat boots with
# red laces" keep their category
_AFTER_ITEM = {
    **{w: _SHOE_WORDS for w in (
        "lace", "laces", "tree", "trees", "polish", "cleaner", "cleaning", "brush", "cover", "covers",
        "rack", "racks", "protector", "stretcher", "kit", "horn", "insert", "inserts", "dust")},
    "charm": _SHOE_WORDS | _BAG_WORDS, "charms": _SHOE_WORDS | _BAG_WORDS,
    "pattern": _CLOTHING_WORDS, "patterns": _CLOTHING_WORDS,
}
# not worn when they come right before a bag word: "laptop bag", "dust bag", "garment bag"
_BEFORE_BAG = {"laptop", "diaper", "lunch", "toiletry", "cosmetic", "makeup", "garment", "dust"}


def words(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def not_worn(tokens):
    """True if the title is for something used with clothes, not worn: "shoe laces"."""
    if set(tokens) & _NEVER_WORN:
        return True
    for before, word in zip(tokens, tokens[1:]):
        if before in _AFTER_ITEM.get(word, ()) or (before in _BEFORE_BAG and word in _BAG_WORDS):
            return True
    return False


# a matching set ("Shirt Shorts Set", "2 piece outfit", "co-ord") is a top and a bottom in one:
# filing it under either fills a slot with two pieces. jewelry sets are still accessories
_SET = re.compile(r"\b(?:sets?|co-?ords?|tracksuits?|(?:two|2|three|3)[\s-]?(?:piece|pieces|pc|pcs))\b",
                  re.IGNORECASE)
_JEWELRY = re.compile(r"\b(?:jewelry|jewellery|earrings?|necklaces?|bracelets?|rings?)\b", re.IGNORECASE)


# a wholesale lot isn't one piece to wear: "Women's Heels Mix Of 20", "10x workwear jackets",
# "5kg value bundle", "lot of 3 tees"
_BUNDLE = re.compile(r"\b(?:lot\s+of|bundle|wholesale|mix\s+of\s+\d+|bulk|\d+\s*kg|\d{2,}\s*x"
                     r"|(?:set|pack)\s+of\s+\d+|\d+\s*(?:pairs|pack)"
                     # "Recycle Y2K Shoes 15 pcs", "Jeans Y2K WOMAN Premium Mix", "assorted lot"
                     r"|(?:[4-9]|\d{2,})\s*(?:pcs|pieces|items)|(?:premium|mixed|assorted|grade\s+a)\s+mix"
                     r"|assorted|mixed\s+lot|recycled?\s+\w+(?:\s+\w+)?\s+\d+\s*pcs)\b", re.IGNORECASE)


def is_bundle(text):
    """A wholesale lot or bundle: not one piece to wear, never shown."""
    return bool(_BUNDLE.search(text or "") or re.search(r"\bbundle\b", text or "", re.IGNORECASE))


def is_set(text):
    """A matching set (top and bottom in one): a whole outfit that still needs shoes."""
    return bool(_SET.search(text or "") and not _JEWELRY.search(text or "") and not is_bundle(text))


def guess_category(text):
    if _BUNDLE.search(text) or (_SET.search(text) and not _JEWELRY.search(text)):
        return None
    tokens = words(text)
    if not_worn(tokens):
        return None
    # an item word right before another one only describes it: "dress trousers" and "dress
    # shoes" aren't dresses, a "shirt dress" is, "boot cut jeans" aren't boots
    tokens = {word for word, after in zip(tokens, tokens[1:] + [""])
              if word == "cardigan"  # a "cardigan sweater" is still a layer
              or not (word in _CLOTHING_WORDS and (after in _CLOTHING_WORDS or after == "cut"))}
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


def listing_category(listing):
    """A listing's category: from its title, else the catalog's hint (a shoe-size option)."""
    return guess_category(listing.get("title") or "") or listing.get("category_hint")
