"""The record of one introduction, in date order: who approved it, what was sent, and what the buyer wrote.

Partner portals keep this trail for every registered deal. A finder needs it when a buyer says it knew the seller already.
Only saved facts are printed. Anything missing is listed as missing.
"""
from .names import same


def find(state, name):
    """Introductions to a buyer that match an id, a seller or a buyer."""
    out = []
    for k, s in state.items():
        item = s.get("item") or {}
        if k.startswith("lead-") and item and s.get("status") not in ("ready", "skipped"):
            buyer = (state.get("terms-" + item.get("payer", "")) or {}).get("item") or {}
            if name == k or any(same(name, c) for c in [*item.get("companies", []), *buyer.get("companies", [])]):
                out.append(k)
    return sorted(out)


def _replies(s):
    log = s.get("log") or ([{"on": s.get("replied_on") or s.get("moved_on") or "date not saved", "said": s["said"]}] if s.get("said") else [])
    return [(x["on"], x["said"]) for x in log]


def build(state, key, payers=()):
    s = state[key]
    item, payer = s["item"], s["item"].get("payer", "")
    terms, seller_key = state.get("terms-" + payer) or {}, item.get("parent", "")
    buyer = next((p for p in payers if p["id"] == payer), None)
    name = buyer["name"] if buyer else payer or "the buyer"
    events, gaps = [], []

    def add(on, what, words=""):
        events.append((on or "date not saved", what + ("\n" + "\n".join("    " + x for x in words.strip().splitlines()) if words else "")))

    if terms.get("sent_on"):
        add(terms["sent_on"], f"Asked {name} for its finder's fee terms, at {terms['item'].get('to') or 'its web form'}")
    for on, said in _replies(terms):
        add(on, f"{name} wrote about its terms:", said)
    if not terms.get("terms"):
        gaps.append(f"{name}'s fee terms in its own words")
    asks = [v for k, v in state.items() if k.startswith("names-") and (v.get("item") or {}).get("parent") == seller_key and payer in v["item"].get("buyers", [])]
    for v in asks:
        add(v.get("sent_on"), f"Named {name} to the seller and asked for approval")
        for on, said in _replies(v):
            add(on, "The seller wrote:", said)
    if not any(v.get("status") == "agreed" for v in asks):
        gaps.append("the seller's approval of this buyer")
    for k, v in sorted(state.items()):
        if v.get("item") and k != key and k.endswith("-" + key):
            add(v.get("sent_on"), f"Wrote to {name}: {v['item'].get('subject', '')}")
            for on, said in _replies(v):
                add(on, f"{name} wrote:", said)
    for k, v in sorted(state.items()):
        if k.startswith("asked-") and (v.get("item") or {}).get("parent") == seller_key and payer in (v["item"].get("buyer_names") or {}):
            add(v.get("sent_on"), "Asked the seller how the introduction went")
            for on, said in _replies(v):
                add(on, "The seller wrote:", said)
    if s.get("sent_on"):
        add(s["sent_on"], f"Introduced {' and '.join(item['companies'])} to {name}, at {item.get('to') or 'its web form'}. Subject: {item.get('subject', '')}", item.get("body", ""))
    else:
        gaps.append("the date the introduction was sent")
    answers = _replies(s)
    for on, said in answers:
        add(on, f"{name} answered the introduction:", said)
    if not answers:
        gaps.append(f"{name}'s written confirmation that the lead is credited")
    if s.get("sold_on") or s.get("fee"):
        add(str(s.get("sold_on") or ""), f"Sale recorded. Fee: {s.get('fee') or 'not entered'}")
    head = [f"Introduction of {' and '.join(item['companies'])} to {name}", f"Record id: {key}", *([f"Gmail thread: {s['thread']}"] if s.get("thread") else [])]
    if buyer and buyer.get("fee_terms_quote"):
        head += ["", f"Published terms, read {buyer.get('checked_at') or 'on an unknown date'} at {buyer['source_url']}:", "    " + buyer["fee_terms_quote"]]
    body = [f"{on}  {what}" for on, what in sorted(events, key=lambda e: e[0])]
    return "\n".join([*head, "", *body, "", "Not on file: " + ("; ".join(gaps) if gaps else "nothing is missing")]) + "\n"
