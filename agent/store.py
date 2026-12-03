"""Where we keep each user's stuff between sessions: style profile, preferences,
feedback, and closet items. One folder per user under data/users/, plain JSON.

Good enough for the demo. If we move to a real database later, only this file changes.
"""
import base64
import json
import os
import re
import shutil
import threading
from pathlib import Path

_lock = threading.Lock()
MAX_FEEDBACK = 50


def _root():
    default = Path(__file__).resolve().parents[1] / "data" / "users"
    return Path(os.getenv("PANACHE_DATA_DIR", default))


def _user_dir(user_id):
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", str(user_id))[:64] or "anon"
    return _root() / safe


def _empty():
    # last_shown: the outfits from the latest answer, so feedback on them in the next
    # message ("I don't like outfit 2") can find the items
    return {"style_profile": None, "preferences": {}, "feedback": [], "closet": [], "last_shown": None}


def load_user(user_id):
    path = _user_dir(user_id) / "record.json"
    if not path.exists():
        return _empty()
    record = _empty()
    record.update(json.loads(path.read_text()))
    return record


def save_user(user_id, record):
    folder = _user_dir(user_id)
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / "record.json.tmp"
    tmp.write_text(json.dumps(record, indent=1))
    tmp.replace(folder / "record.json")


def update_user(user_id, change):
    """Load, apply change(record), save. Use this for every write so two requests
    for the same user don't overwrite each other."""
    with _lock:
        record = load_user(user_id)
        change(record)
        save_user(user_id, record)
        return record


def save_photo(user_id, item_id, image_b64):
    folder = _user_dir(user_id) / "photos"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{item_id}.img").write_bytes(base64.b64decode(image_b64))


def photo_path(user_id, item_id):
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", str(item_id))
    path = _user_dir(user_id) / "photos" / f"{safe}.img"
    return path if path.exists() else None


def delete_item(user_id, item_id):
    removed = []

    def change(record):
        removed.extend(i for i in record["closet"] if i["item_id"] == item_id)
        record["closet"] = [i for i in record["closet"] if i["item_id"] != item_id]

    update_user(user_id, change)
    path = photo_path(user_id, item_id)
    if path:
        path.unlink()
    return bool(removed)


def delete_user(user_id):
    """Privacy: the user can delete everything we saved about them."""
    with _lock:
        folder = _user_dir(user_id)
        if folder.exists():
            shutil.rmtree(folder)
            return True
        return False


def public_item(item):
    """A closet item without the embedding (the model and the frontend never need it)."""
    return {k: v for k, v in item.items() if k != "embedding"}
