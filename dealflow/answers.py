"""Draft an answer to a reply from paragraphs written in advance. A person always reads it and presses Send.

No draft is made when the reply asks for a signature, tax or bank details, or when nothing here clearly fits.
"""
import datetime as dt
import re

from . import houses
from .drafts import ADDRESS, NAME
from .replies import SOFT, mixed, offers, own_words

HAND = re.compile(r"\bw-?9\b|\b(?:tax id|ein|ssn|social security)\b|\bbank\b|\bwire\b|routing number|\bsign(?:ed|ature|ing)?\b(?! up)|\bNDA\b|\bcontract\b|\binvoice\b|lawyer|attorney|legal", re.I)
EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]+(?:\.[\w-]+)+")
LICENSE = "No, I don't hold a broker, agent or auctioneer license. I only introduce the two companies, and you would deal with each other directly."

LIST = ("To introduce you properly, could you send me:\n\n1. The name and email of the person who decides on the equipment\n"
        "2. A rough list: machine, make, model, year if known, and whether it still runs\n3. Any photos you already have\n"
        "4. The date it must be out of the building\n5. Whether any of it is leased or has a loan against it\n\n"
        "If you've already spoken with dealers or auction companies, tell me which ones so I don't introduce you twice. "
        "I'll tell you which buyers I have in mind and get your OK before I share anything.")

SELLER = [  # (topic, what to look for, paragraph)
    ("handled", r"\ball (?:been )?(?:sold|gone)\b|\bit's gone\b|everything (?:is |has been )?sold|spoken for|under control|\bkeeping (?:all|the|our|it|everything)\b|"
                r"^\W*(?:(?:thanks|thank you)[^.\n]{0,20}[.,!]\s*)?(?:we(?:'re| are) )?(?:all set|(?<=are )good|(?<='re )good)\b|hired (?:a|an) (?:\w+ )?(?:auction\w*|liquidat\w*|broker|dealer)|agreement with [^.\n]{0,40} for the sale|handling the sale|"
                r"(?:not|n't) have (?:any ?(?:thing|equipment|machin\w+)?)[^.\n]{0,12}(?:for sale|to sell|left)|\bno (?:equipment|machin\w+) left|nothing (?:right )?now|(?:has|have) (?:all |already )?(?:been )?sold (?:all|everything|it all|off)|has been sold|nothing to sell|have a buyer|"
                r"got (?:it|this|that) (?:all )?(?:covered|handled)|only (?:deal|work) with (?:compan|people|dealers|buyers|firms|vendors)|(?:belongs?|leased back) to (?:the|our) (?:landlord|lender|bank|customers?|parent)|(?:sold|selling|going) (?:together|as (?:one|a) (?:package|whole))|"
                r"already (?:\w+ ){0,3}(?:handled|sold|arranged|taken care|contracted|working with|have|hired|engaged)|(?:auction(?:eer)?|liquidator|broker) (?:is|has been|was|will be)|"
                r"(?:being|been) (?:moved|transferred|relocated)|(?:equipment|machines?|machinery|everything|all of it|it all)(?: is| are|'s| will be)? (?:moving|going|transferring|relocating) to|nothing (?:is |will be )?(?:for sale|left|available)|(?:goes|going|went|sent) to (?:an? )?auction|moving (?:everything|it all|all of it|all (?:of )?(?:the|our) (?:equipment|machin\w+)) to|^\W*(?:thank(?:s| you)\W+)?not (?:at this time|right now)\W*$|no(?:t| equipment)(?: is| being)? (?:for sale|selling)",
     "Thank you for letting me know. I'll leave it there. If anything is left over later, you're welcome to reply to this email."),
    ("not closing", r"(?:not|n't|no longer) (?:actually )?closing\b(?! (?:until|till|for|before|yet|the))|staying open|(?:not|n't) going out of business|(?:report|notice|article|news) (?:is|was) (?:wrong|false|incorrect|a mistake)",
     "Thank you for correcting that, and I'm sorry for the mix-up. I'll take your company off my list."),
    ("phone only", r"(?:contact|call|reach|speak (?:to|with)|talk to)\b(?! (?:me|us)\b)[^\n@]{0,60}\b\d{3}[ .-]\d{4}\b(?![^\n]*@)",
     "Thank you for the contact. I keep everything in email, so we all have a clear written record. Could you send me their email address, or pass my message to them?"),
    ("forwarded", r"(?:forward|pass|sent|send|share)(?:ed|ing)? (?:this|it|(?:your|the) (?:e-?mail|message|note|info\w*)|that)? ?(?:on |along )?(?:to|with) (?!me\b|us\b|you\b|sell\b)\w|passed (?:this |it )?(?:on|along)\b|up the chain",
     "Thank you for passing it on. I'll wait to hear from them, and they can answer me here."),
    ("who", r"who (?:are|is) (?:you|this)\b|\b(?:scam|spam|legit(?:imate)?)\b|(?:what|which) company (?:are|do) you|tell me (?:more )?about (?:you|yourself)",
     "I'm an independent finder, working on my own. I'm not a buyer, a dealer or an auction company. I read public reports about plants, and if the owner says yes, "
     "I introduce them to companies that buy used machinery. You can look up each of those companies yourself before you talk to them."),
    ("license", r"licen[sc]ed?\b[^.\n]{0,40}\?", LICENSE),
    ("size", r"\bminimum\b[^.\n]{0,40}\?|(?:is (?:that|it|this) |too )(?:enough|small|few|old)\b[^.\n]{0,40}\?",
     "I have no minimum. Each buyer decides what is worth its time, and a short list with a few photos is enough to find out."),
    ("visit", r"(?:come|stop) (?:by|see|look|out|and (?:see|look))|\bvisit\b|walk[- ]?through|in person|\binspect",
     "I don't visit plants myself. If you like the sound of a buyer, you and they would arrange a visit directly."),
    ("cost", r"how (?:do|are|would) you (?:get |make |be )?(?:paid|money|compensat)|what(?:'s| is| are) (?:your|the) (?:fee|cost|commission|charge)|do you charge|(?:any|a) (?:cost|fee|charge)\b|your (?:fee|commission|cut)|what's (?:the catch|in it for you)|take a cut|get out of (?:it|this)|deducted from",
     "You pay me nothing. If you sell to a company I introduce, that company may pay me a finder's fee under an agreement between me and them. "
     "Assume they take it into account when they price an offer, so compare it with any others you get. You can say no to any offer, and I never hold your money or equipment."),
    ("private", r"\b(?:stay|kept?|remain)s? (?:private|confidential)|\bprivacy\b|(?:who|what) (?:do|will|would) you share|share (?:my|our) (?:info|details|name|data)[^.\n]{0,30}\?",
     "I won't share your details with anyone until you say yes. I'll first tell you which buyers I have in mind, and only the ones you agree to will hear from me."),
    ("funds", r"proof of funds", "I'm not the buyer, so I have no funds to show. It's a fair thing to ask each buyer before you accept an offer, and they would show it to you directly."),
    ("speed", r"how (?:fast|quick(?:ly)?|soon|long)\b(?! (?:have|has) you)[^.\n]{0,60}\?", "I can introduce you once I have the list and your OK. After that each buyer sets its own pace, so the date it must be out is the most useful thing you can tell me."),
    ("worth", r"\bworth\b|\bvalue\b|apprais|how much (?:would|could|can|will|do|are)|what (?:would|could|can) (?:we|you|they|it) (?:get|pay|offer|bring)|\bquote\b|\boffer(?:ing)? price",
     "I'm not an appraiser, so I won't guess at a number. The buyers make their own offers after seeing the list, photos or the machines themselves. "
     "If you need a value for tax, a lender or insurance, an independent machinery appraiser is the right person."),
    ("buyers", r"who(?:'s| is| are) (?:the |your |these )?(?:buyers?|compan)|(?:which|what) (?:buyers?|compan)[^?]{0,40}(?:work|deal|have|introduc|mind)|which (?:buyers?|compan)|who (?:do|would) you (?:work|deal|introduc)|(?:name|list) of (?:the |your )?(?:buyers?|compan)",
     "They are used-machinery dealers that publicly say they buy equipment like this. I pick them once I know what's for sale, and I'll tell you which ones before I introduce you."),
    ("source", r"(?:how|where) did you (?:hear|get|find|know|learn)|who told you|how do you know",
     "I read about it in a public report: {source}"),
    ("call", r"\bcall (?:me|us|you|our office|the office|my (?:cell|office))\b|give (?:me|us) a (?:call|ring)|phone call|\bzoom\b|\bteams meeting\b|(?:hop|jump|get) on a|(?:schedule|set up) a (?:call|meeting)|available to (?:talk|speak)|your (?:phone )?number",
     "I keep everything in email, so we both have a clear written record. Send whatever is easiest and I'll answer here."),
]
CLOSED = {"handled", "forwarded", "no fee", "not closing", "phone only"}
WRONG = re.compile(r"(?:not|n't) (?:be )?(?:the )?(?:right|correct|best) (?:person|contact|department)|wrong (?:person|department|address)|don't handle", re.I)
YES = re.compile(r"(?<!not )\binterested\b|(?<!not )(?<!make )(?<!n't )\bsure\b|\b(?:yes|sounds good|please (?:do(?! not|n't)|send|share|go ahead)|tell me more|more info|we (?:do |will |may |might )?(?:have(?! (?:\w+ )?(?:sold|nothing|no\b|a buyer|an? (?:auction|liquidat|broker|dealer)))|be selling|sell)|(?:like|want|looking|need|planning) to sell|(?:would|'d|might|could) consider|i(?:'m| am) the (?:right )?(?:person|contact)|i handle|go ahead|what (?:info\w* )?do you need)\b", re.I)

BUYER = [
    ("forwarded", r"\b(?:forwarded|passed)\b[^.?\n]{0,40}\b(?:on|to)\b", "Thank you for passing it on. I'll wait to hear from them, and they can answer me here."),
    ("no fee", r"(?:don't|do not|never|not|no longer) (?:\w+ ){0,2}(?:pay|offer|do|have|work with)\b[^.?\n]{0,40}(?:fee|commission|finder|referral|introduction)|do not offer that|^\W*no fees?\W*$",
     "Thank you for the clear answer. I only make introductions where a fee is agreed in writing first, so I'll leave it there. If that ever changes, just reply here."),
    ("no fee", r"^\W*(?:thank(?:s| you)\W+)?not (?:at this time|right now)\W*$", "Thank you for letting me know. I'll leave it there. If that ever changes, just reply here."),
    ("public", r"(?:don't|do not|won't|will not|can't|cannot|never|isn't|not)\b(?! (?:\w+ )?(?:matter|mind|care|problem|issue))[^.?\n]{0,40}\bpublic",
     "Thank you for being clear about that. My leads do start from public closing notices. What I add is the person in charge of the equipment, who has agreed to be introduced and has told me what is for sale. "
     "Would a lead like that count? If so, could you confirm it here with your fee? If not, I'll leave it there."),
    ("license", r"licen[sc]ed?\b[^.\n]{0,40}\?", LICENSE),
    ("region", r"(?:what|which|where)[^.?\n]{0,30}\b(?:region|area|states?|territory|located|based)\b[^.?\n]{0,30}\?",
     "I'm based in Massachusetts and work by email, so I follow plant closings anywhere in the US."),
    ("method", r"how do you (?:find|get|source|generate) (?:your |these |the )?(?:leads|deals|companies|plants)",
     "I read state closing notices and news reports, then write to the company and ask who handles the equipment. I only pass on a company that has agreed to be introduced."),
    ("kinds", r"what (?:kinds?|types?|sorts?) of (?:equipment|machines?|machinery|leads?|plants?|deals?)\b[^.\n]{0,50}\?",
     "Mostly factories that are closing or moving: metalworking and fabrication, plastics, food and packaging. Tell me what you want most and I'll look out for it."),
    ("who", r"who (?:are|is) (?:you|this)\b|\b(?:scam|legit(?:imate)?)\b|tell me (?:more )?about (?:you|yourself)",
     "I'm an independent finder, working on my own. I read public closing notices, write to the company, and introduce it to a buyer once it agrees. I don't buy, sell or hold anything myself."),
    ("known", r"already (?:know|aware|in (?:touch|talks|contact)|spoke|working with (?:them|this|that|the))",
     "Thanks for telling me. So we both have a clear record, could you send the date you first had contact with them about this equipment? "
     "If you were already in talks, I'll drop my claim on this one."),
    ("leads", r"(?:have|got) any(?:thing|\w* leads?)\b|what (?:do you have|equipment|leads?|machines?)|send (?:them|leads?|anything|it) (?:over|along|to|my way|our way)\b|send (?:me|us|over) (?:the |your |any )?(?:leads?|list|details|info)|(?:which|what) (?:plant|compan|facilit)",
     "I don't have a seller who has agreed to an introduction to share with you yet, and I won't name a company until they do. "
     "When one agrees, I'll send you the equipment list and the decision-maker's contact, once your fee terms are confirmed in writing."),
    ("call", SELLER[-1][1], "I keep everything in email, so we both have a clear written record. Could you answer the questions in my first email here?"),
]


PHONE = re.compile(r"(?<![\d-])(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?!\d)")
ROW = re.compile(r"^\s*(?:[-*\u2022]|\d{1,2}[.)]|\(?\d{1,3}\)?\s*x?\s(?=[A-Za-z]))\s*\S|\b(?:19[5-9]\d|20[0-4]\d)\b.*[A-Za-z]{3}|[A-Za-z]{3}.*\b(?:19[5-9]\d|20[0-4]\d)\b")
YEAR = re.compile(r"\b(?:19[5-9]\d|20[0-4]\d)\b")
MACHINE = re.compile(r"press|lathe|mill|laser|brake|saw|grind|robot|convey|mixer|oven|fill|pack|wrap|palletiz|extru|mold|compress|boiler|chiller|tank|pump|weld|shear|punch|router|cnc|edm|crane|forklift|line\b|machine|cutter|dryer|furnace|generator|kiln|sealer|labeler|slicer|freezer|tool", re.I)
MODEL = re.compile(r"\b(?!(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|Suite|Box|Room|Building|Route|Hwy|By|On|In|Q)[a-z]*[ -]?\d)[A-Z][A-Za-z]{0,9}[ -]?\d{1,5}[A-Z]{0,3}\b(?<!\b(?:19|20)\d\d)|\b\d{2,4}/\d{2,4}\b|\b\d{2,4}[A-Z]{1,3}\b")
COUNT = re.compile(r"\b(?:\d{1,3}x?|a|an|one|two|three|four|five|six|seven|eight|nine|ten|couple of|few)\s+(?:[\w/-]+\s+){0,3}[\w-]*(?:press|lathe|mill|laser|brake|saw|grinder|robot|conveyor|mixer|oven|filler|wrapper|extruder|compressor|boiler|chiller|tank|welder|shear|crane|forklift|dryer|furnace|generator|kiln|labeler|slicer|freezer)", re.I)


def _machine_row(x):
    """A line that lists machines: a list item, a year, a model number, or a count of a named machine."""
    if ROW.search(x) and (MACHINE.search(x) or YEAR.search(x) and MODEL.search(x) and len(x.split()) < 12):
        return True
    return bool(COUNT.search(x)) or len(x.split()) < 12 and bool(MODEL.search(x)) and bool(MACHINE.search(x) or re.match(r"\s*\d{1,3}\s?x\b", x))


def facts(said, to=""):
    """What a seller's reply already tells a buyer: lines that list machines, and the contact they gave. Only what was found."""
    lines = [y for x in said.splitlines() for y in (re.split(r"(?<=[a-z\d][.!?])\s+(?=[A-Z])", x) if len(re.findall(r"[.!?]\s+[A-Z]", x)) else [x])]
    rows = [re.sub(r"^\s*(?:[-*\u2022]|\d{1,2}[.)])\s*", "", x).strip() for x in lines if len(x) < 200 and _machine_row(x)
            and "?" not in x and not re.search(r"\bclos(?:e|es|ed|ing)\b|\bmust be out\b|\b(?:has|have|had) been (?!rebuilt|serviced|maintained|refurbished|well)|\b(?:was|were)\b|\bsince (?:19|20)\d\d|\bin business\b|\b(?:will|must|plan|ago|people|employees|lane|road|street|sold|shifts?)\b", x, re.I)]
    contact = [x for x in EMAIL.findall(said) if x.lower() != to.lower()] + PHONE.findall(said)
    out = {}
    if rows:
        out["equipment"] = "\n".join("- " + x for x in rows[:60])
    if contact:
        out["contact"] = ", ".join(dict.fromkeys(contact))
    return out


def _pattern(table, topic):
    return next(pattern for name, pattern, _ in table if name == topic)


PARTNER = [  # other lanes: companies that pay for introductions. Only what is true of every one of them.
    ("no fee", _pattern(BUYER, "no fee"), "Thank you for the clear answer. I only make introductions where a fee is agreed in writing first, so I'll leave it there. If that ever changes, just reply here."),
    ("leads", _pattern(BUYER, "leads") + r"|do you have (?:someone|anyone|(?:a|any) (?:\w+ )?(?:clients?|leads?|sellers?|deals?|customers?|referrals?|companies|company|one)\b)|(?:client|deal|seller|customer)s? (?:in mind|ready|now|right now|today)|how many",
     "I don't have anyone ready to introduce today. I wanted your terms in writing first, so I can tell people accurately who you are and that you may pay me. "
     "I'll only introduce someone after they say yes."),
    ("call", SELLER[-1][1], "I keep everything in email, so we both have a clear written record. Could you answer the questions in my first email here?"),
]
CASH = [  # cash buyers of houses. True only before anything is under contract.
    ("no fee", r"(?:don't|do not|won't|never|not) (?:\w+ ){0,2}(?:take|accept|do|buy|allow|work with)\b[^.?\n]{0,30}(?:assign\w*|wholesal\w*)", "Thank you for the clear answer. I only work by assignment, so I'll leave it there. If that ever changes, just reply here."),
    ("license", r"licen[sc]ed?\b[^.\n]{0,40}\?|are you (?:an? |the )?(?:\w+ )?(?:agent|realtor|broker|owner)\b", "No, I'm not a licensed agent and I don't own the property. I would sign as the buyer and assign that contract to you, and I would tell the owner so in writing before anything is signed."),
    ("leads", r"\bsend (?:me|us|over|it|them|your|any|the)\b(?!(?: \w+){0,3} (?:email|contract))|(?:do you|you) (?:have|got) (?:any|a|something|it)\b|what (?:do you have|have you got)|under contract (?:now|yet|today|already)?\s*\?|(?:the|property|an?) address",
     "I don't have a property under contract today, and I won't send you an address I have no right to sell. I'd like your rules first, so I only bring you ones that fit: the areas, the price range, how you work out your top price, and whether you take an assignment."),
    ("call", SELLER[-1][1], "I keep everything in email, so we both have a clear written record. Could you answer the questions in my first email here?"),
]
RECORDS = [  # closing companies asked about licensing old work records. The payer decides everything; nothing here may promise a deal.
    ("handled", r"(?:not|n't) (?:be )?(?:able|allowed|permitted|comfortable)\b|\b(?:can't|cannot|won't|will not) (?:share|sell|release|license|do)\b|(?:records|files|data) (?:are|were|have been|is) (?:\w+ )?(?:destroyed|deleted|sold|gone)", "Thank you for letting me know. I'll leave it there."),
    ("who", r"who (?:are|is) (?:you|this)\b|\b(?:scam|spam|legit(?:imate)?)\b|tell me (?:more )?about (?:you|yourself)", "I'm an individual working on my own. I don't work for the AI company and I never see or hold your records. Please look the company up yourself before you decide anything."),
    ("cost", r"how (?:do|are|would) you (?:get |make |be )?(?:paid|money|compensat)|what(?:'s| is) in it for you|the catch|(?:any|a) (?:cost|fee|charge)\b", "You would pay me nothing. If you sign a deal, the company may pay me a referral reward."),
    ("worth", r"\bworth\b|how much\b|what (?:would|do|could|can|will) (?:we|they|it) (?:get|pay|offer|bring)", "I don't know what they would offer, or whether they would accept your records. They decide that after they hear from you."),
    ("private", r"\bprivacy\b|\bprivate\b|confidential|personal (?:info\w*|data)|customer (?:info\w*|data)", "That's a fair worry. Nothing should be shared until you have checked what your client and employee agreements allow. You decide what is included, and you can say no at any point."),
    ("source", r"(?:how|where) did you (?:hear|get|find|know|learn)|who told you|how do you know", "I read about it in a public report: {source}"),
    ("call", SELLER[-1][1], "I keep everything in email, so we both have a clear written record. Ask anything here and I'll answer."),
]
CONSENT = "If you'd like to hear from them, may I give them your name, your company and this email address? I'd share nothing else, and you would owe them nothing. If someone else decides, please tell me who to write to."
ALONE = r"who (?:are|is) (?:you|this)\b|\b(?:scam|legit(?:imate)?)\b|tell me (?:more )?about (?:you|yourself)|what(?:'s| is) your background|do you (?:work|have a relationship|have any (?:ties|relationship)) (?:for|with)\b"
WHERE = r"(?:what|which|where)[^.?\n]{0,30}\b(?:region|area|states?|territory|located|based)\b[^.?\n]{0,30}\?"
HOW = r"how (?:do|did|would|will) you (?:find|get|source|generate|know)|(?:your|what(?:'s| is) the) source"
MEDICAL = [  # buyers of medical equipment. They contact the facility themselves, so the lead is a public closing, not a person who said yes.
    PARTNER[0],
    ("license", r"(?<!business )licen[sc]ed?\b[^.\n]{0,40}\?", "No, I hold no license and I don't sell medical devices. I only name a facility that is closing. You would contact it and deal with it directly."),
    ("who", ALONE, "I'm an independent finder, working on my own. I don't work in healthcare and I have no tie to any of these facilities."),
    ("region", WHERE, "I'm based in Massachusetts and follow announced closings anywhere in the US."),
    ("method", HOW, "I read state closing notices and news reports about hospitals, surgery centers and imaging centers. I don't have inside information."),
    ("leads", PARTNER[1][1] + r"|(?:which|what) (?:hospital|facilit|center|site|equipment)|send (?:me|us|over|them|it|your|the)\b",
     "I have a list of announced closings from public news. I haven't contacted any of them and I don't know what equipment is left. "
     "I'll send it here as soon as you confirm your terms in writing, and you can tell me which ones are new to you."),
    PARTNER[2],
]
INVESTORS = [  # firms that buy whole companies. A success fee can need a registration, so the answer never plays that down.
    PARTNER[0],
    ("license", r"(?<!business )licen[sc]ed?\b[^.\n]{0,40}\?|(?:are you|you(?:'re| are)) (?:an? )?(?:\w+ )?(?:registered|broker)|\bbroker-?dealer\b|\bregistered\b[^.\n]{0,40}\?",
     "No, I'm not a licensed broker or a registered broker-dealer. I would introduce an owner who agrees to it and then step out: no valuing, no negotiating, no handling money. "
     "If your lawyer says you can only pay someone who is registered, please tell me now and I'll leave it there."),
    ("who", ALONE, "I'm an individual working on my own, and I'm new to this. I don't represent any owner or any other buyer."),
    ("region", WHERE, "I'm based in Massachusetts and work by email, so I can look anywhere in the US that you care about."),
    ("method", HOW, "I would look for companies that fit what you tell me and write to the owners one at a time. I'd only introduce one who wants to talk and agrees to be named."),
    *PARTNER[1:],
]
LISTING_GONE = re.compile(r"(?:went|is|it's|now|already|currently) (?!not )(?:\w+ )?(?:under contract|pending|sold|off the market)|no longer available|^\W*(?:sold|under contract)\b|accepted an offer|(?:not|n't) (?:available|for sale)|not (?:open|interested)|"
                          r"(?:won't|will not|can't|cannot|doesn't|does not|not|no|never)\b[^.?\n]{0,30}\bassign", re.I)
OWN = {"Medical equipment": MEDICAL, "Companies for investors": INVESTORS}  # kinds of deal where the general answers would be wrong or too thin
LISTING = [  # listing agents. Nothing here is an offer.
    ("agent", r"(?:working with|have|represented by) (?:an?|your) (?:\w+ )?(?:agent|realtor|broker)\b", "I don't have an agent, and I'm not one myself."),
    ("funds", r"proof of funds|\bpof\b", "I won't send proof of funds that isn't mine. I'd be relying on a buyer to take over the contract, and the owner should know that. If that rules it out, I understand."),
    ("available", r"\b(?:yes|still|is|it's) (?:\w+ )?(?:available|active|for sale)\b|\bopen to\b|\bassign\w* (?:is|are|would be) (?:ok|okay|fine|allowed|acceptable|not a problem)|(?:send|make|submit|write)[^.?\n]{0,20}\boffer\b|(?:best|highest) (?:number|price|offer)|what (?:would|can|could|will) you (?:pay|offer)",
     "I'm not ready to name a price yet. Could you send recent photos, what you know about the repairs, and the nearby sales you'd look at? "
     "I'll use them to find out what a cash buyer would pay. I won't make an offer or sign anything until I know that, and I'll tell you either way."),
]
RATE = re.compile(r"\d(?:\.\d+)?\s?%|\bpercent\b|\$\s?\d|\b(?:within|net|after) \d+ days\b|\bnet[- ]?\d+\b|\bpoints\b|\ba (?:third|quarter|half|fifth|tenth) of\b|\bhalf of (?:the|our|what)\b|\b(?:once|when|after) (?:we|they)(?:'ve| have|'re| are)? (?:been |get )?paid\b|\b\d+ days\b|\b(?:flat fee|commission|finder'?s fee|referral fee)\b", re.I)


def stated_terms(said):
    """The sentences where a buyer states a rate, an amount or when it pays, word for word."""
    parts = (x.strip(" -*\t") for x in re.split(r"(?<=[.!?;])\s+|\n+", said))
    return "\n".join(dict.fromkeys(x for x in parts if RATE.search(x) and not x.endswith("?")))[:800]


def draft_answer(body, item):
    """Return {"said", "topics", "answer", "note"}. An empty answer means the person writes it."""
    said = own_words(body)
    text = said.replace("\u2019", "'")
    out = {"said": said[:1500], "topics": [], "answer": "", "note": ""}
    if item.get("lane") == "Real estate wholesaling" and item.get("role") == "source" and "?" not in text and LISTING_GONE.search(text) and not re.search(r"\b(?:yes,?|still|it's|is) available(?! any)|\bbut\b|not a problem|no (?:problem|issue)", text, re.I):
        out["topics"] = ["handled"]
        out["answer"] = f"Hello,\n\nThank you for the quick answer. I'll leave it there.\n\n{NAME}\n{ADDRESS}"
        return out
    kind = item.get("kind", "")
    seller = kind.startswith("plant")
    homes, records = item.get("lane") == houses.LANE, item.get("lane") == "Company records" and item.get("role") == "source"
    # A buyer of contracts says "contract" in most answers, so that word alone is no reason to stop.
    if homes and item.get("role") == "payer" and not HAND.search(re.sub(r"\bcontracts?\b|\bsigned (?:contracts?|agreements?)\b|\bwire\b", " ", text, flags=re.I)) and not mixed(text):
        topics, words, note = houses.answer_buyer(text)
        if words:  # they stated buying rules or refused. Anything else they asked is answered in the same email
            asked = [] if "no fee" in topics else [(t, w if t == "license" else w.split(". ")[0].rstrip(".") + ".") for t, pattern, w in CASH if t != "no fee" and re.search(pattern, text, re.I)]
            out |= {"topics": [*topics, *(t for t, _ in asked)], "note": note, "answer": "Hello,\n\n" + "\n\n".join([*(w for _, w in asked), words]) + f"\n\n{NAME}\n{ADDRESS}"}
            return out
    if HAND.search(re.sub(r"\bunder contract\b", "", text, flags=re.I) if homes else text):
        out["note"] = "They mention paperwork, a signature, or tax or bank details, so this one is yours to answer."
        return out
    partner = kind.startswith("lane") and (item.get("role") == "payer" or records)
    if not seller and not kind.startswith("buyer") and not partner:
        if item.get("lane") == "Real estate wholesaling" and item.get("role") == "source":
            found = [(t, words) for t, pattern, words in LISTING if re.search(pattern, text, re.I)]
            if found:
                out["topics"] = [t for t, _ in found]
                out["answer"] = "Hello,\n\nThank you for getting back to me.\n\n" + "\n\n".join(w for _, w in found) + f"\n\n{NAME}\n{ADDRESS}"
                return out
        out["note"] = "There is no prepared answer for this kind of deal yet."
        return out
    if re.search(r"\b(?:died|passed away|funeral|deceased|death in)\b", text, re.I):
        out["note"] = "They mention a death. Write this one yourself, or leave it."
        return out
    if mixed(text):
        out["note"] = "They seem to say yes and also ask you to stop or limit something. Read it before you answer."
        return out
    others = [e for e in EMAIL.findall(text) if e.lower() != item.get("to", "").lower()]
    parts = []
    if seller:
        text = re.sub(r"\bnot sure\b[^.\n]*", " ", text, flags=re.I)
        if offers(text) or facts(said, item.get("to", "")).get("equipment") and not re.search(r"\bnot sure\b", said, re.I):
            text += "\nyes"  # machines to sell are a yes, even without the word
    if WRONG.search(text) and not others:
        out["topics"] = ["wrong person"]
        out["answer"] = f"Hello,\n\nThank you for telling me. Could you point me to the person or department that handles this? If you'd rather not, that's fine too.\n\n{NAME}\n{ADDRESS}"
        return out
    live = offers(text)
    for topic, pattern, words in SELLER if seller else RECORDS if records else CASH if homes else OWN.get(item.get("lane"), PARTNER) if partner else BUYER:
        if re.search(pattern, text, re.I):
            if live and topic in ("handled", "not closing", "no fee", "forwarded") or topic in ("no fee", "public", "known", "forwarded") and not seller and not homes and re.search(r"\d\s?%|\$\s?\d|\bpercent\b", text):
                continue  # "we already sold the forklifts, the lathes are available" isn't the end of it
            if "{source}" in words:
                if not item.get("source"):
                    continue
                words = words.format(source=item["source"])
            out["topics"].append(topic)
            parts.append(words)
            if topic in CLOSED:
                parts = parts[-1:]
                break  # they're done, or someone else will answer; asking for a list after this would be pushy
    if seller and not CLOSED & set(out["topics"]) and (parts or YES.search(SOFT.sub(" ", text))):
        if YES.search(SOFT.sub(" ", text)):
            out["topics"].append("yes")
        parts.append(LIST)
    if records and not CLOSED & set(out["topics"]) and (parts or YES.search(SOFT.sub(" ", text))):
        if YES.search(SOFT.sub(" ", text)):
            out["topics"].append("yes")
        parts.append(CONSENT)
    if others:
        out["note"] = f"They gave another contact: {others[0]}. Check who should get the answer."
    if not parts:
        if not seller and re.search(r"\d\s?%|percent|\$\s?\d", stated_terms(said)):
            out["note"] = "They seem to state their buying rules. If they take an assignment, press Terms confirmed in writing." if homes else "They seem to state a fee. If it covers what you asked, press Terms confirmed in writing."
        if not out["note"] and re.search(r"(?:fill|complete|submit)\w*\b[^.?\n]{0,30}\b(?:form|application)\b", text, re.I):
            out["note"] = "They ask you to fill in a form, so this one is yours."
        if not out["note"] and re.search(r"\bi(?:'ll| will) (?:get back|respond|reply|check|be in touch|let you know)|let me check", text, re.I):
            out["note"] = "They will come back to you, so nothing needs answering yet."
        out["note"] = out["note"] or "Nothing prepared fits what they wrote."
        return out
    opening = "" if CLOSED & set(out["topics"]) else "Thank you for getting back to me.\n\n"
    out["answer"] = "Hello,\n\n" + opening + "\n\n".join(parts) + f"\n\n{NAME}\n{ADDRESS}"
    return out


QUIET_DAYS = 5


def nudges(state, today):
    """One short reminder for each conversation that went quiet after our answer. Prepared once, sent only by the person."""
    out = {}
    for key, s in state.items():
        if s.get("status") != "replied" or not s.get("answered_on") or s.get("nudged") or CLOSED & set(s.get("topics") or []):
            continue
        quiet = (today - dt.date.fromisoformat(s["answered_on"])).days
        kind = (s.get("item") or {}).get("kind", "")
        if quiet < QUIET_DAYS or str(today) <= (s.get("away_until") or ""):
            continue
        ask = ("Is an introduction to used-machinery buyers still useful to you? If so, a rough equipment list and the right contact are all I need."
               if kind.startswith("plant") else "Is this still something you'd like to do? If so, a short answer to my last message is enough to go ahead.")
        out[key] = {"nudged": True, "answered_on": "", "note": f"They have been quiet for {quiet} days. This is the only reminder.",
                    "answer": f"Hello,\n\n{ask} If not, no reply is needed and I'll close this on my side.\n\n{NAME}\n{ADDRESS}"}
    return out
