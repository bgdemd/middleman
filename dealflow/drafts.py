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


def referred(plants, today, first_to):
    """First email to the person a colleague named. Same facts and offer as the first one."""
    subject, body = plant_intro(plants, today)
    ask, rest = body.split("\n\n", 2)[1:]
    site = ask.removeprefix("Could you pass this to whoever is handling equipment at your ").rstrip("?")
    return subject, f"Hello,\n\nI wrote to {first_to} about the equipment at your {site}, and they gave me your address.\n\n{rest}"


def name_buyers(plants, buyers):
    """The promise in every first email: the seller hears who the buyers are, and says yes, before anything is shared."""
    where = " and ".join(sorted({f"{p['city']}, {p['state']}" for p in plants}))
    lines = "\n".join(f"- {b['name']}: {b['contact_url'] or b['source_url']}" for b in buyers)
    who, them = ("this company", "it") if len(buyers) == 1 else ("these companies", "them")
    return f"Buyers for your {where} equipment", (f"Hello,\n\nThank you for agreeing to an introduction. I'd like to introduce you to {who}, which buy{'s' if len(buyers) == 1 else ''} used machinery:\n\n{lines}\n\n"
            f"If you're happy with that, I'll send {them} your equipment list and your contact details, and you deal with {them} directly. "
            f"{'It' if len(buyers) == 1 else 'Each'} may pay me a finder's fee if you sell. You pay me nothing, and you can turn down any offer.\n\n"
            "Is that OK? If you'd rather leave one out, or already talk to one, just tell me which. Until you answer, I share nothing.") + SIGN + OPT_OUT


def credit_check(company, introduced):
    """Sent once when a buyer never confirmed that a lead is credited to the finder."""
    return f"Please confirm the lead I sent on {introduced}", ("Hello,\n\n"
            f"On {introduced} I introduced {company} to you under our finder's fee terms. I haven't seen your confirmation yet. Could you reply with one of these?\n\n"
            "1. The lead is new to you and is credited to me\n2. You were already in talks with them, and since what date\n3. It isn't a fit, so I can offer it to someone else\n\n"
            "One line is enough.") + SIGN + OPT_OUT


def status_check(company, introduced):
    """Asks a buyer how an introduction went. Without it, a sale can close and the finder never hears."""
    return f"Status of the lead I introduced on {introduced}", ("Hello,\n\n"
            f"On {introduced} I introduced {company} to you under our finder's fee terms. Could you tell me where it stands?\n\n"
            "1. Still in talks, bought, or passed\n2. If you bought: the date, what the fee is calculated on, and the amount\n3. If you passed: a word on why, so I can bring you better leads\n\n"
            "If a purchase has closed, I'll send the invoice.") + SIGN + OPT_OUT


def seller_check(buyers, introduced):
    """Asks the seller how it went. A sale the buyer never reports shows up here."""
    who = buyers[0] if len(buyers) == 1 else ", ".join(buyers[:-1]) + " and " + buyers[-1]
    return "How did the introduction go?", (f"Hello,\n\nOn {introduced} I introduced you to {who}. Could you tell me how it went?\n\n"
            f"1. Did {'they' if len(buyers) == 1 else 'each of them'} get in touch?\n2. Have you sold anything, and to whom?\n3. Is anything still for sale, so I can look for another buyer?\n\n"
            "A line or two is enough. You still owe me nothing. I ask so my records match what the buyers tell me.") + SIGN + OPT_OUT


def sale_claim(company, introduced):
    """To a buyer, after the seller says it bought and the buyer hasn't said so."""
    return f"Purchase from {company}"[:90], (f"Hello,\n\nOn {introduced} I introduced {company} to you under our finder's fee terms. I understand from them that you have bought equipment. Is that right?\n\n"
            "If so, please send me the purchase date, what the fee is calculated on, and the amount, and I'll send the invoice. If I have it wrong, just tell me where it stands.") + SIGN + OPT_OUT


def fee_reminder(company, fee, due):
    return f"Finder's fee for {company}"[:90], (f"Hello,\n\nMy records show a finder's fee of ${fee:,.2f} for the introduction to {company}, due on {due:%B} {due.day}, {due.year}. "
            "I haven't recorded a payment.\n\nCould you tell me when it will go out? If it was already paid, please send the date and I'll check on my side. "
            "If you see the amount or date differently, tell me what you have.") + SIGN + OPT_OUT


def follow_up(subject, first_sent, topic="surplus equipment"):
    body = (f"Hello,\n\nI wrote on {first_sent} about {topic}. If someone else handles this, I'd be grateful "
            "for a pointer to them. If it's already arranged, no reply is needed and I won't write again.")
    return "Re: " + subject, body + SIGN + OPT_OUT


def buyer_follow_up(subject, first_sent, asking=False):
    """The one reminder to a buyer whose terms we asked for."""
    ask = "whether you pay a finder's fee for leads on surplus machinery" if asking else "your finder's fee terms for surplus machinery leads"
    return "Re: " + subject, (f"Hello,\n\nI wrote on {first_sent} to ask {ask}. I'd like your answer in writing before I send a lead, so I can tell sellers accurately who you are. "
            "A one-line answer is enough. If someone else handles this, a pointer to them helps too. If it isn't for you, no reply is needed and I won't write again.") + SIGN + OPT_OUT


def names_reminder(subject, sent, buyers):
    """To a seller who agreed, then didn't say whether the named buyers are OK."""
    who = buyers[0] if len(buyers) == 1 else ", ".join(buyers[:-1]) + " and " + buyers[-1]
    return "Re: " + subject, (f"Hello,\n\nOn {sent} I sent you the buyer{'s' if len(buyers) > 1 else ''} I'd like to introduce: {who}. I haven't shared anything with {'them' if len(buyers) > 1 else 'it'}, because I need your OK first.\n\n"
            f"Is that OK? A yes is enough, or tell me {'which to leave out' if len(buyers) > 1 else 'if you would rather not'}. If your plans changed, no reply is needed and I won't write again.") + SIGN + OPT_OUT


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


def buyer_lead(payer, plants, contact, equipment="", person="", out_by=None, claims=(), photos=(), story=()):
    """Sent only after the seller agrees and this buyer has confirmed terms."""
    lines = [f"- {p['company']}, {p['city']}, {p['state']}: {made(p['product'])}. Public notice: {p['source_url']}" for p in plants]
    return "Lead under our finder's fee terms", ("Hello,\n\nUnder the finder's fee terms you confirmed, here is a lead. The seller has agreed to be "
            "introduced:\n\n" + "\n".join(lines) + f"\n\nDecision-maker: {person or '[ADD NAME AND DIRECT CONTACT]'} (first reached at {contact})"
            f"\nEquipment for sale: {listed(equipment)}" + (f"\nMust be out of the building by: {out_by:%B} {out_by.day}, {out_by.year}" if out_by else "")
            + (f"\nPhotos from the seller: {' '.join(photos)}" if photos else "") + (f"\nLeases or loans, in the seller's words: {' '.join(claims)}" if claims else "")
            + (f"\nUse and condition, in the seller's words: {' '.join(story)}" if story else "") + "\n\nPlease confirm by reply that this lead is new to you and is credited to me.") + SIGN + OPT_OUT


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
