"""Message templates plus the checks that stop a misleading or unlawful one leaving the queue."""
import re

NAME, ADDRESS = "{{NAME}}", "{{ADDRESS}}"
SIGN = f"\n\n{NAME}\nIndependent equipment finder\n{ADDRESS}"
OPT_OUT = "\n\nThis is a business solicitation. If you would rather not hear from me, reply \"no thanks\" and I won't write again."

LABEL = {"machine_tools": "machine tools", "fabrication": "metal fabrication equipment", "plastics": "plastics machinery",
         "packaging": "packaging machinery", "food": "food processing equipment", "printing": "printing equipment",
         "electrical": "electrical equipment", "textile": "textile machinery", "woodworking": "woodworking machinery"}


def machinery_text(tags):
    names = [LABEL[t] for t in sorted(tags) if t in LABEL]
    if not names:
        return "production equipment"
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def buyer_terms(payer):
    body = (f"Hello,\n\nI'm an independent equipment finder. I track announced plant closings around the US and I'd like to "
            f"send you leads under your published finder's fee program ({payer['source_url']}).\n\n"
            "To be upfront, I start from public closing notices. I would only bring you a lead once the person in charge of the equipment has agreed "
            "to be introduced and has told me what is for sale.\n\n"
            "Before I name a company, could you confirm in writing:\n"
            "1. That a lead like that qualifies, even though the closing itself was public\n"
            "2. The fee or percentage, and what it is calculated on\n"
            "3. When it is paid after a deal closes\n"
            "4. How long a lead stays credited to me, including follow-on deals with the same seller\n"
            "5. Which regions and machinery types you want most right now\n"
            "6. Any paperwork you need from me, such as an agreement or W-9\n\n"
            "I don't take title or handle money. You would deal with the seller directly.")
    return "Finder's fee terms for plant-closing leads", body + SIGN + OPT_OUT


def buyer_ask(payer):
    """For a company whose site says it buys machinery but publishes no finder's fee."""
    body = (f"Hello,\n\nYour site says you buy used {machinery_text(payer['buys'])} ({payer['source_url']}). I'm an independent equipment finder. "
            "I track announced plant closings around the US and contact the people in charge of the equipment.\n\n"
            "I didn't see a finder's fee on your site, so I'd like to ask: do you pay one when an introduction leads to you buying equipment outright?\n\n"
            "If so, could you tell me:\n"
            "1. The fee or percentage, and what it is calculated on\n"
            "2. When it is paid after a purchase closes\n"
            "3. Which machinery types and regions you want most right now\n"
            "4. Any paperwork you need from me first\n\n"
            "To be upfront, I start from public closing notices. I would only bring you a lead once the person in charge has agreed to be introduced and has told me "
            "what is for sale. I don't take title or handle money. You would deal with the seller directly. If you don't pay for introductions, a one-line no is fine.")
    return "Do you pay a finder's fee for equipment you buy?", body + SIGN + OPT_OUT


JUST_CLOSED_DAYS = 14  # "I read about the closing" stays true, and the wording the person was shown doesn't change overnight


def plant_intro(plants, today):
    p = plants[0]
    places = sorted({f"{x['city']}, {x['state']}" for x in plants})
    where = places[0] if len(places) == 1 else "; ".join(places[:-1]) + "; and " + places[-1]
    if len(places) == 2:
        where = " and ".join(places)
    noun = "facility" if len(places) == 1 and p["sites"] == 1 else "facilities"
    if any(x["event"] == "line_shutdown" for x in plants):
        news = "that some production units there are shutting down"
    elif all(x["event"] == "upgrade" for x in plants):
        news = "that you are putting in new equipment there"
    elif any(x["event"] == "consolidation" for x in plants):
        news = "that production there is moving"
    else:
        dates = [x["closing_date"] for x in plants]
        if all(dates) and (today - max(dates)).days >= JUST_CLOSED_DAYS:
            news = f"that operations there were due to end {'in' if len({(d.year, d.month) for d in dates}) == 1 else 'by'} {max(dates):%B}"
        else:
            news = "about the closing"
    wish = "I wish you well with it" if all(x.get("signal") == "owner_run" for x in plants) else "I'm sorry for everyone affected"
    tags = set().union(*(x["machinery"] for x in plants))
    offer = f"If any {machinery_text(tags)} will be sold rather than moved"
    if all(x["event"] == "upgrade" for x in plants):
        wish, offer = "congratulations on the investment", f"If the {machinery_text(tags)} it replaces will be sold"
    news = (len(plants) == 1 and p.get("news_text")) or news
    wish = (len(plants) == 1 and p.get("wish_text")) or wish
    offer = (len(plants) == 1 and p.get("offer_text")) or offer
    site = (len(plants) == 1 and p.get("site_text")) or f"{where} {noun}"
    body = (f"Hello,\n\nCould you pass this to whoever is handling equipment at your {site}?\n\n"
            f"I read {news}, and {wish}. {offer}, "
            "I can introduce you to companies that buy used machinery and whole plants, "
            "so you can compare their offers with any you already have.\n\n"
            "To be clear about my role: I'm an independent finder, not a buyer. There is no charge to you. If you sell to a company "
            "I introduce, that company may pay me a finder's fee. You would deal with them directly, and I won't share your details "
            "until you say yes. This covers production machinery only, not vehicles, trailers or real estate.\n\n"
            "If that would help, a reply with the right contact and a rough equipment list is enough to start. "
            "If it's already handled, just let me know.")
    return f"Equipment at your {where} {noun}" if len(places) == 1 else f"Equipment at your {len(places)} facilities", body + SIGN + OPT_OUT


def follow_up(subject, first_sent, topic="surplus equipment"):
    body = (f"Hello,\n\nI wrote on {first_sent} about {topic}. If someone else handles this, I'd be grateful "
            "for a pointer to them. If it's already arranged, no reply is needed and I won't write again.")
    return "Re: " + subject, body + SIGN + OPT_OUT


def listed(equipment):
    equipment = equipment.strip()
    return ("\n" + equipment if "\n" in equipment else equipment) or "[ADD EQUIPMENT LIST]"


def unnamed(equipment, plants):
    """The list without what would give the company away: its names, towns and email addresses."""
    clues = [c for p in plants for n in [re.sub(r"\(.*?\)", "", p["company"]), *re.findall(r"\((.*?)\)", p["company"]), p["city"]]
             for c in (n.strip(" ,"), re.sub(r",?\s*\b(?:inc|llc|corp|corporation|co|company|ltd|group)\b\.?", "", n, flags=re.I).strip(" ,")) if len(c) > 2]
    out = re.sub(r"\S+@\S+|(?:https?://|www\.)\S+|\b[\w-]+\.(?:com|net|org|us|biz|co|io)\b(?:/\S*)?|(?<![\d-])(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?!\d)", "", equipment)
    for c in sorted(set(clues), key=len, reverse=True):
        # "J.L. Clark" is also JL Clark and J L Clark
        out = re.sub(r"(?<!\w)" + r"[\W_]{0,3}".join(map(re.escape, re.findall(r"\w+", c))) + r"(?!\w)", "", out, flags=re.I)
    out = re.sub(r"\b(?:at|in|from|near|see|ask for \w+|contact \w+|call \w+)(?=(?: (?:at|in|or|and|our))*\s*(?:[,.;]|$))", "", out, flags=re.I | re.M)
    out = re.sub(r"\b(?:at|in|or|and|our)\s*(?=[,.;]|$)", "", out, flags=re.I | re.M)
    out = re.sub(r",?\s*\b(?:ask for|contact|call|see)\b(?: [A-Z]\w+){0,3}(?: (?:at|on))?\s*$", "", out, flags=re.M)
    out = re.sub(r"[ \t]+(?=[,.;]|$)", "", out, flags=re.M)
    return "\n".join(re.sub(r"(?:\s*,\s*)+$", "", re.sub(r"(?:\s*,){2,}", ",", re.sub(r"[ \t]{2,}", " ", x))) for x in out.splitlines())


def made(product):
    """What the plant makes, without our own notes in brackets."""
    return re.sub(r"\s*\((?:from company name|[^)]*not stated)\)", "", product)


def buyer_lead(payer, plants, contact, equipment="", person=""):
    """Sent only after the seller agrees and this buyer has confirmed terms."""
    lines = [f"- {p['company']}, {p['city']}, {p['state']}: {made(p['product'])}. Public notice: {p['source_url']}" for p in plants]
    return "Lead under our finder's fee terms", ("Hello,\n\nUnder the finder's fee terms you confirmed, here is a lead. The seller has agreed to be "
            "introduced:\n\n" + "\n".join(lines) + f"\n\nDecision-maker: {person or '[ADD NAME AND DIRECT CONTACT]'} (first reached at {contact})"
            f"\nEquipment for sale: {listed(equipment)}\n\nPlease confirm by reply that this lead is new to you and is credited to me.") + SIGN + OPT_OUT


def register_lead(payer, plants, equipment=""):
    """For buyers whose terms say to register before naming the company."""
    states = ", ".join(sorted({p["state"] for p in plants}))
    tags = set().union(*(p["machinery"] for p in plants))
    return "Registering an opportunity", (f"Hello,\n\nI'd like to register an opportunity under your finder's program ({payer['source_url']}) before I name the company.\n\n"
            f"- Location: {states}\n- Type: closing or relocating plant with {machinery_text(tags)}\n- Equipment: {listed(unnamed(equipment, plants))}\n"
            "- Production machinery only: no vehicles, trailers or real estate\n- The decision-maker has agreed to be introduced\n\nPlease send the acknowledgement and the agreement. I'll make the introduction once both are in place.") + SIGN + OPT_OUT


BANNED = [
    (r"\bI have (a|several|many|multiple) (cash |ready |serious )?buyers?\b", "claims a buyer that may not exist"),
    (r"\bguarantee", "promises a result"),
    (r"\b(act now|urgent|final notice|last chance)\b", "false urgency"),
    (r"\b(licensed|certified) (broker|dealer|auctioneer)\b", "claims a licence"),
    (r"\b(we|I) (will|can) buy\b", "claims to be the buyer"),
]


def problems(kind, subject, body):
    """Reasons a message must not be queued. Empty means clean."""
    out = [why for pattern, why in BANNED if re.search(pattern, subject + "\n" + body, re.I)]
    if NAME not in body or ADDRESS not in body:
        out.append("missing sender name or postal address")
    if "won't write again" not in body:
        out.append("missing opt-out")
    if "business solicitation" not in body:
        out.append("missing solicitation notice")
    if len(subject.removeprefix("Re: ")) > 90:
        out.append("subject too long")
    leftover = set(re.findall(r"\{\{\w+\}\}", subject + body)) - {NAME, ADDRESS}
    if leftover:
        out.append(f"unfilled {sorted(leftover)}")
    return out
