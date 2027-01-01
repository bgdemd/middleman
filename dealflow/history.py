"""Everything on file about one company, like a CRM's company page."""
from .names import same


def history(name, plants, payers, lane_items, state):
    """Lines to print, oldest contact first. Empty if the company is not on file."""
    out = []
    for p in plants:
        if same(name, p["company"]):
            out.append(f"plant    {p['company']}, {p['city']}, {p['state']}: {p['event']}, {p['closing_date'] or 'no date'}, source read {p.get('checked_at') or 'unknown'}, {p['source_url']}"
                       + (f" | on hold: {p['hold']}" if p.get("hold") else ""))
    for p in payers:
        if same(name, p["name"]):
            out.append(f"buyer    {p['name']}: {p['tier']}, buys {', '.join(sorted(p['buys']))}, {p['source_url']}")
    for i in lane_items:
        if any(same(name, c) for c in i["companies"]):
            out.append(f"lane     {i['lane']}: {i['title']}")
    touched = [(k, s) for k, s in state.items() if any(same(name, c) for c in (s.get("item") or {}).get("companies", []))]
    for key, s in sorted(touched, key=lambda x: (x[1].get("sent_on") or "", x[0])):
        notes = [f"{label} {s[field]}" for field, label in (("signed", "signed by"), ("answered_on", "we answered"), ("away_until", "away until"), ("later_until", "write again"), ("referred", "pointed to")) if s.get(field)]
        out.append(f"contact  {s.get('sent_on') or 'not sent'}  {s['status']}: {s['item'].get('title', key)}" + (f" ({'; '.join(notes)})" if notes else ""))
        earlier = [x for x in s.get("log") or [] if x.get("said") and x["said"][:200] != (s.get("said") or "")[:200]]
        out += [f"         {x['on']} they wrote: {' '.join(x['said'].split())[:300]}" for x in earlier]
        out += [f"         {label}: {' '.join(s[field].split())[:300]}" for field, label in (("said", "they last wrote"), ("terms", "their terms")) if s.get(field)]
    return out
