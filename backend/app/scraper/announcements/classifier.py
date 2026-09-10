ANNOUNCEMENT_KEYWORDS = [
    "announces", "launch", "partnership", "new route",
    "notice", "policy", "initiative", "appoints", "wins"
]

def is_relevant(title: str) -> bool:
    if not title:
        return False
    title_lower = title.lower()
    mentions_indigo = "indigo" in title_lower
    has_announcement_keyword = any(kw in title_lower for kw in ANNOUNCEMENT_KEYWORDS)
    return mentions_indigo and has_announcement_keyword