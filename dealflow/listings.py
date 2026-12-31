"""Is a property listing still for sale? Only a clear answer counts; anything else is for a person or Claude to open."""
import re

GONE = re.compile(r"^\W*(?:status\W*)?(?:active\W+)?(?:sold|closed|pending|under contract|off[ -]market|contingent|no longer available|withdrawn|expired|cancell?ed)\b[^a-z]*$", re.I | re.M)
LIVE = re.compile(r"^\W*(?:status\W*)?(?:active|for sale|new listing)\b[^a-z]*$", re.I | re.M)


def status(text):
    """live, gone or unclear, from the page's own status line."""
    gone, live = GONE.search(text), LIVE.search(text)
    return "gone" if gone and not live else "live" if live and not gone else "unclear"
