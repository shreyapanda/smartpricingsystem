import hashlib


def make_stable_id(url: str, title: str = "") -> str:
    """
    Generate a deterministic ID from an article's URL (falling back to title
    if the URL is missing). The same article will always produce the same
    ID, so re-fetching it on a later run updates the existing row instead
    of creating a duplicate.
    """
    key = (url or title or "").strip().lower()
    if not key:
        # Extremely unlikely fallback — nothing stable to hash.
        key = "unknown"
    return hashlib.md5(key.encode("utf-8")).hexdigest()