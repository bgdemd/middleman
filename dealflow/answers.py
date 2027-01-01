"""Draft an answer to a reply from paragraphs written in advance. A person always reads it and presses Send.

No draft is made when the reply asks for a signature, tax or bank details, or when nothing here clearly fits.
"""
import datetime as dt
import re

from .drafts import ADDRESS, NAME
from .replies import SOFT, later_on, mixed, offers, own_words

HAND = re.compile(r"\bw-?9\b|\b(?:tax id|ein|ssn|social security)\b|\bbank\b|\bwire\b|routing number|\bsign(?:ed|ature|ing)?\b(?! up)|\bNDA\b|\bcontract\b|\binvoice\b|lawyer|attorney|legal", re.I)
EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]+(?:\.[\w-]+)+")
LICENSE = "No, I don't hold a broker, agent or auctioneer license. I only introduce the two companies, and you would deal with each other directly."

LIST = ("To introduce you properly, could you send me:\n\n1. The name and email of the person who decides on the equipment\n"
        "2. A rough list: machine, make, model, year if known, and whether it still runs\n3. Any photos you already have, and a short video of anything you can still run\n"
        "4. The date it must be out of the building\n5. Whether any of it is leased or has a loan against it\n"
        "6. What the machines made, and any faults or repairs you know of\n\n"
        "If machines are still hooked up, it usually pays to leave them that way until a buyer has seen them run. Once one is unplugged and in a corner, buyers wonder whether it works.\n\n"
        "If you've already spoken with dealers or auction companies, tell me which ones so I don't introduce you twice. "
        "I'll tell you which buyers I have in mind and get your OK before I share anything.")

PAPERS = [  # (what they ask for, pattern, how to get it). Only the person can sign or fill these in.
    ("a W-9", r"\bw-?9\b|\btax id\b|\bein\b", "Fill in the IRS form and send it only to an address on the buyer's own site"),
    ("a non-disclosure agreement", r"\bnda\b|non-?disclosure|confidentiality agreement", "Read it, sign it and send it back"),
    ("a signed agreement", r"\b(?:finder'?s?|referral|fee|commission|broker(?:age)?|our|the|an|this|attached|standard) (?:fee )?(?:agreement|contract)\b|\bsign(?:ed)? (?:and return|the attached|it|this)\b", "Read the fee, the payment date and how long a lead stays yours before signing"),
    ("payment details", r"\b(?:bank|ach|wire|routing|direct deposit)\b", "Confirm on the buyer's own site who is asking before you send bank details"),
    ("proof of insurance", r"\b(?:certificate|proof) of insurance\b|\bcoi\b", "Ask whether a finder who never visits a site needs it"),
    ("a vendor form", r"\b(?:vendor|supplier|new account|onboarding) (?:form|packet|application|registration|set-?up)\b", "Fill it in and send it back"),
]


def papers(said):
    """The paperwork a reply asks for, by name."""
    text = said.replace("\u2019", "'")
    out = []
    for name, pattern, _ in PAPERS:
        for m in re.finditer(pattern, text, re.I):
            before = re.split(r"[.!?\n]", text[:m.start()])[-1]
            if not re.search(r"\b(?:no|not|without|never)\b|n't\b", before[-40:], re.I):
                out.append(name)
                break
    if "a non-disclosure agreement" in out and "a signed agreement" in out and not re.search(r"(?:finder|referral|fee|commission|broker)[\w' ]{0,12}(?:agreement|contract)", text, re.I):
        out.remove("a signed agreement")  # "sign the attached NDA" is one paper
    return out


HALF_SOLD = re.compile(r"\b(?:the )?(?:rest|remainder|balance|some|most|others?)\b[^.\n]{0,40}\b(?:will be|is|are|to be|gets?) (?:sold|for sale)\b|\b(?:selling|sell) (?:the )?(?:rest|remainder|balance|others?|most)\b|\b(?:would|we'd|i'd) (?:still )?(?:like|love|want|be happy) to compare\b|\bopen to (?:more|other|another)\b", re.I)
UNSURE_DETAIL = re.compile(r"\bnot sure (?:on|about|of) (?:the |all the |every )?(?:years?|models?|makes?|serial|exact|ages?|hours)\b", re.I)
WAITS = {"hq", "in charge", "first pick", "undecided"}  # someone else, or some other step, comes before an equipment list
HARMLESS = re.compile(r"\b(?:how (?:do|does|would|will) (?:the |your |these )?(?:buyers?|dealers?|compan\w+|they) pay|(?:sign|require|want|need) (?:an? )?exclusiv\w*|(?:is|would) there (?:be )?(?:an? |any )?(?:contract|agreement|paperwork)|(?:do|would|will) (?:i|we) (?:have|need) to sign|leased (?:from|through|by) (?:the |a |our )?bank|union contract)\b", re.I)  # a question about money or contracts that asks for no paper
SELLER = [  # (topic, what to look for, paragraph)
    ("in charge", r"\b(?:trustee|receiver(?:ship)?|bankrupt\w*|chapter (?:7|11)|secured (?:lender|creditor)|assignee)\b|\b(?:bank|lender|creditors?) (?:now )?(?:owns?|controls?|has (?:taken|control)|took|is handling)",
     "Thank you for telling me. Then the sale is up to whoever is in charge of the assets. Could you tell me who that is, with an email address if you have one? I'll ask them the same question and leave you out of it."),
    ("staff not told", r"\b(?:employees|staff|people|workers|team|crew|workforce)\b[^.\n]{0,20}(?:not|n't) (?:\w+ )?(?:been (?:told|informed|notified)|know)\b|(?:not|n't) (?:\w+ )?(?:told|informed|notified)\b[^.\n]{0,20}\b(?:employees|staff|people|workers|team|crew|workforce)\b",
     "Thank you for telling me, and I understand. I won't write again until you do. If it becomes useful later, just reply here."),
    ("hq", r"\b(?:corporate|head ?office|headquarters|home office|parent company|(?:our|the) owners?)\b[^.?\n]{0,40}\b(?:decides?|decision\w*|handl\w+|deals? with|takes? care|makes? (?:th|all))|\b(?:decid\w+|decisions?|handled|made|dealt with)\b[^.?\n]{0,30}\b(?:by|at) (?:our |the )?(?:corporate|head ?office|headquarters|parent)",
     "Thank you, that helps. Could you give me the name or email of the person there who decides on the equipment, or pass my message to them?"),
    ("first pick", r"\b(?:employees|staff|workers|union|sister (?:plants?|compan\w+)|other (?:plants|locations|sites))\b[^.?\n]{0,30}\bfirst\b|\boffer (?:it|them|everything)[^.?\n]{0,25}\bfirst\b|\bfirst\b[^.?\n]{0,20}\b(?:to|by) (?:our |the )?(?:employees|staff|workers|union|sister|other plants)",
     "That makes sense. Once they've had their pick, I can introduce you to buyers for whatever is left. When it's clear what that is, just reply here."),
    ("undecided", r"\b(?:not sure|don't know|no idea)\b[^.?\n]{0,15}\b(?:what (?:we|they|will|to do)|if we(?:'re| are|'ll| will)? (?:sell|keep))|\b(?:haven't|not) (?:yet )?decided\b|\bundecided\b",
     "That's fine, there is nothing to decide now. If it would help to know who might buy the machines before you choose, I can tell you which buyers fit. Just reply here when you know more."),
    ("auction or sell", r"\bauction\w*\b[^.?\n]{0,60}\b(?:or|versus|vs\.?|instead)\b(?! what\b)[^.\n]{0,60}\?|\b(?:or|versus|vs\.?|instead of)\b[^.?\n]{0,40}\bauction\w*[^.\n]{0,20}\?|\b(?:should|would|could) (?:we|i|it|an?)\b[^.?\n]{0,40}\bauction\w*[^.\n]{0,40}\?",
     "I'm not an auctioneer, so take this as general. If you sell outright, you know your price early, and the buyer keeps whatever it makes above that. In an auction on commission, you keep more of a good result and carry the risk of a poor one. "
     "Common machines that many shops use suit an auction. A very specialized one often does better in a direct sale to the few who can use it. Compare before you sign with anyone, because an auction firm may not want to release machines once a sale is advertised."),
    ("handled", r"\b(?:we'll|we will|we're|we are|will be) (?:be )?(?:handl\w+|manag\w+|do\w*|tak\w+ care of) (?:\w+ ){0,3}(?:internally|ourselves|in-?house)\b|\bgoing (?:in )?an?(?:other| different) direction\b|\b(?:everything|all (?:of )?(?:it|the (?:equipment|machin\w+)))(?: is| are)? (?:stay\w*|remain\w*|convey\w*|go(?:es|ing)) with the (?:building|property|sale|plant)\b|\ball (?:been )?(?:sold|gone)\b|\bdecided to keep\b|\bsold the (?:building|plant|business|company)\b[^.\n]{0,30}\b(?:equipment|machin\w+|everything)\b|\bit's gone\b|everything (?:is |has been )?sold|spoken for|under control|\bkeeping (?:all|the|our|it|everything)\b|"
                r"^\W*(?:(?:thanks|thank you)[^.\n]{0,20}[.,!]\s*)?(?:we(?:'re| are) )?(?:all set|(?<=are )good|(?<='re )good)\b|hired (?:a|an) (?:\w+ )?(?:auction\w*|liquidat\w*|broker|dealer)|(?:have|'ve|has) (?:already )?(?:got )?(?:a guy|someone|somebody|people) (?:for|who|that)|^\W*everything is (?:being )?(?:shipped|sent|moved)|agreement with [^.\n]{0,40} for the sale|handling the sale|"
                r"(?:not|n't) have (?:any ?(?:thing|equipment|machin\w+)?)[^.\n]{0,12}(?:for sale|to sell|left)|\bno (?:equipment|machin\w+) left|nothing (?:right )?now|(?:has|have) (?:all |already )?(?:been )?sold (?:all|everything|it all|off)|has been sold|nothing to sell|have a buyer|"
                r"got (?:it|this|that) (?:all )?(?:covered|handled)|only (?:deal|work) with (?:compan|people|dealers|buyers|firms|vendors)|(?:belongs?|leased back) to (?:the|our) (?:landlord|lender|bank|customers?|parent)|(?:sold|selling|going) (?:together|as (?:one|a) (?:package|whole))|"
                r"already (?:\w+ ){0,3}(?:handled|sold|arranged|taken care|contracted|working with|have|hired|engaged)|(?:auction(?:eer)?|liquidator|broker) (?:is|has been|was|will be)|"
                r"(?:being|been) (?:moved|transferred|relocated)|(?:equipment|machines?|machinery|everything|all of it|it all)(?: is| are|'s| will be)? (?:moving|going|transferring|relocating) to|nothing (?:is |will be )?(?:for sale|left|available)|(?:goes|going|went|sent) to (?:an? )?auction|moving (?:everything|it all|all of it|all (?:of )?(?:the|our) (?:equipment|machin\w+)) to|^\W*(?:thank(?:s| you)\W+)?not (?:at this time|right now)\W*$|no(?:t| equipment)(?: is| being)? (?:for sale|selling)",
     "Thank you for letting me know. I'll leave it there. If anything is left over or kept out of the sale, you're welcome to reply to this email. And if you know another plant with machines to sell, I'd be glad of a pointer."),
    ("not closing", r"(?:not|n't|no longer) (?:actually )?closing\b(?! (?:until|till|for|before|yet|the))|staying open|(?:not|n't) going out of business|(?:report|notice|article|news) (?:is|was) (?:wrong|false|incorrect|a mistake)",
     "Thank you for correcting that, and I'm sorry for the mix-up. I'll take your company off my list."),
    ("phone only", r"(?:contact|call|reach|speak (?:to|with)|talk to)\b(?! (?:me|us)\b)[^\n@]{0,60}\b\d{3}[ .-]\d{4}\b(?![^\n]*@)",
     "Thank you for the contact. I keep everything in email, so we all have a clear written record. Could you send me their email address, or pass my message to them?"),
    ("forwarded", r"(?:forward|pass|sent|send|share)(?:ed|ing)? (?:this|it|(?:your|the) (?:e-?mail|message|note|info\w*)|that)? ?(?:on |along )?(?:to|with) (?!me\b|us\b|you\b|sell\b)\w|passed (?:this |it )?(?:on|along)\b|up the chain",
     "Thank you for passing it on. I'll wait to hear from them, and they can answer me here."),
    ("who", r"who (?:are|is) (?:you|this)\b|\b(?:scam|spam|legit(?:imate)?)\b|(?:what|which) company (?:are|do) you|\bwho (?:do )?you (?:represent|work for|are with)\b|tell me (?:more )?about (?:you|yourself)|\binfo\w* (?:about|on) (?:you|your (?:company|business|firm|service))|\b(?:have|got|is there|what's) (?:you |your |an? )*web ?site|why (?:should|would) (?:i|we) (?:work with|use|trust|pick|choose)|are you (?:an? )?(?:broker|dealer|auction\w*|agent|buyer|reseller)\b",
     "I'm an independent finder, working on my own. I'm not a buyer, a dealer or an auction company. I read public reports about plants, and if the owner says yes, "
     "I introduce them to companies that buy used machinery. You can look up each of those companies yourself before you talk to them."),
    ("license", r"licen[sc]ed?\b[^.\n]{0,40}\?", LICENSE),
    ("scope", r"\b(?:trucks?|trailers?|vehicles?|forklifts?|furniture|racking|shelving|real estate)\b[^.\n]{0,50}\?|\bbuilding\b[^.\n]{0,40}\b(?:sell|sale|buy)\b[^.\n]{0,20}\?|\b(?:sell|buy)\b[^.\n]{0,20}\bbuilding\b[^.\n]{0,20}\?|\bwe also have\b[^.\n]{0,40}\b(?:trucks?|trailers?|vehicles?|building)\b",
     "I only make introductions for production machinery. Trucks, trailers and buildings are outside what I do, so please handle those separately. Forklifts, racking and furniture can go on the list, and each buyer will say whether it wants them."),
    ("bids", r"\b(?:three|3|several|multiple|competing|competitive|more than one) (?:bids?|quotes?|offers?)\b|\bcan (?:your |the )?(?:buyers?|they) bid\b",
     "That works. Where more than one buyer fits, I'd introduce each one you approve. Each makes its own offer, so you can compare them with any others you get."),
    ("offer", r"\b(?:can|could|will|would) you (?:make|give|send|submit)[^.?\n]{0,20}\b(?:offer|bid|price)\b", "I'm not the buyer, so I can't make an offer. The buyers make their own after seeing the list, photos or the machines themselves."),
    ("next step", r"what happens (?:after|next|when|once|then)|(?:what's|what is|what are) (?:the |your )?(?:next steps?|process)|how (?:does|would|do) (?:it|this|that|the process) work",
     "Here is how it works. You send me a rough list. I tell you which buyers fit, and you say yes or no to each. The ones you approve get your list and your contact, and they write to you with questions or an offer. You decide, and you deal with them directly."),
    ("scrap", r"\bscrap\b[^.\n]{0,40}\?", "The buyers I look for want machines they can sell on, not scrap. If part of it is only worth its metal, a local scrap yard is the better call for that part."),
    ("removal", r"\b(?:rigging|riggers?|freight|shipping|removal|dismantl\w+|loading|haul\w*)\b[^.\n]{0,50}\?|\bwho (?:removes?|moves?|pays for)\b[^.\n]{0,50}\?",
     "That is agreed between you and the buyer. Ask each one who removes the machines, who pays for rigging and freight, and whether it carries insurance for the work, before you accept an offer."),
    ("payment", r"\bpa(?:y|id|yment)\b[^.?\n]{0,30}\b(?:up ?front|before|in advance)\b[^.\n]{0,40}\?|\bhow (?:do|does|would|will) (?:the |your |these )?(?:buyers?|dealers?|compan\w+|they) pay\b",
     "Payment goes directly from the buyer to you, on terms you agree with it. It's fair to ask to be paid in full before anything leaves your building. I never hold money."),
    ("liens", r"\b(?:liens?|loans?|leased?|financ\w+)\b[^.\n]{0,60}\?|\b(?:machines?|equipment|machinery|they|it)(?: is| are|'s|'re) (?:all )?(?:leased|financed)\b",
     "I can't give legal advice, but a lender usually has to agree or be paid off before a machine changes hands. Please tell me which machines it covers, so the buyer knows from the start. They and your lender would work it out with you directly."),
    ("old", r"\b(?:buy|take|want|interested in)\b[^.?\n]{0,20}\bold(?:er)?\b[^.\n]{0,30}\?|\bfrom the (?:19)?[5-9]0'?s\b", "Age alone doesn't rule a machine out. Each buyer decides, and a list with rough years and photos is enough to find out."),
    ("exclusive", r"\bexclusiv\w*\b|\b(?:contract|agreement|paperwork|sign)\b[^.\n]{0,20}\?", "Nothing with me is exclusive and there is nothing to sign with me. You can talk to anyone else at the same time. If you do, just tell me who, so I don't introduce you twice."),
    ("coverage", r"\bdo (?:you|they|your buyers) (?:cover|serve|work in|operate in|go to|buy in)\b[^.\n]{0,50}\?", "I work by email, so your location is no problem for me. Each buyer decides where it buys, and I only suggest ones that say they cover your area."),
    ("running", r"\bstill (?:running|operating|in (?:production|operation)|producing|open)\b[^.\n]{0,40}\b(?:until|till|through|for)\b", "That's no problem. Nothing has to move while you're still running. A list now just gives buyers more time to look."),
    ("size", r"\bminimum\b[^.\n]{0,40}\?|(?:is (?:that|it|this) |too )(?:enough|small|few|old)\b[^.\n]{0,40}\?",
     "I have no minimum. Each buyer decides what is worth its time, and a short list with a few photos is enough to find out."),
    ("visit", r"(?:come|stop) (?:by|see|look|out|and (?:see|look))|\bvisit\b|walk[- ]?through|in person|\binspect",
     "I don't visit plants myself. If you like the sound of a buyer, you and they would arrange a visit directly."),
    ("cost", r"how (?:do|are|would) you (?:get |make |be )?(?:paid|money|compensat)|what(?:'s| is| are) (?:your|the) (?:fee|cost|commission|charge|percentage|cut)|what (?:percent(?:age)?|cut|commission) do you|how much do you (?:take|charge|get|make)|do you charge|(?:any|a) (?:cost|fee|charge)\b|your (?:fee|commission|cut)|what's (?:the catch|in it for you)|take a cut|\bbeat (?:that|it|this)\b|\bpay (?:you )?anything\b|get out of (?:it|this)|deducted from",
     "You pay me nothing. If you sell to a company I introduce, that company may pay me a finder's fee under an agreement between me and them. "
     "Assume they take it into account when they price an offer, so compare it with any others you get. You can say no to any offer, and I never hold your money or equipment."),
    ("private", r"\banonym\w+\b|\b(?:stay|kept?|remain)s? (?:private|confidential)|\bprivacy\b|(?:not|n't) want (?:this|it|anyone|that|word)\b[^.\n]{0,20}\b(?:public|out|know\w*)\b|(?:employees|staff|people|workers|customers)\b[^.\n]{0,20}(?:not|n't) (?:been told|know)|(?:who|what) (?:do|will|would) you share|share (?:my|our) (?:info|details|name|data)[^.\n]{0,30}\?",
     "I won't share your details with anyone until you say yes. I'll first tell you which buyers I have in mind, and only the ones you agree to will hear from me."),
    ("funds", r"proof of funds", "I'm not the buyer, so I have no funds to show. It's a fair thing to ask each buyer before you accept an offer, and they would show it to you directly."),
    ("speed", r"how (?:fast|quick(?:ly)?|soon|long)\b(?! (?:have|has) you)[^.\n]{0,60}\?|\b(?:is (?:that|this|it) )?(?:realistic|doable|enough time|possible in time)\b[^.\n]{0,20}\?", "I can introduce you once I have the list and your OK. After that each buyer sets its own pace, so the date it must be out is the most useful thing you can tell me."),
    ("worth", r"\bworth\b|\bvalue\b|apprais|how much (?:would|could|can|will|do|are)|what (?:would|could|can) (?:we|you|they|it) (?:get|pay|offer|bring)|\bquote\b|\boffer(?:ing)? price",
     "I'm not an appraiser, so I won't guess at a number. The buyers make their own offers after seeing the list, photos or the machines themselves. "
     "If you need a value for tax, a lender or insurance, an independent machinery appraiser is the right person."),
    ("buyers", r"who(?:'s| is| are) (?:the |your |these )?(?:buyers?|compan)|(?:which|what) (?:buyers?|compan)[^?]{0,40}(?:work|deal|have|introduc|mind)|which (?:buyers?|compan)|who (?:do|would) you (?:work|deal|introduc)|(?:names?|list) of (?:the |your )?(?:buyers?|compan)",
     "They are used-machinery dealers that publicly say they buy equipment like this. I pick them once I know what's for sale, and I'll tell you which ones before I introduce you."),
    ("source", r"(?:how|where) did you (?:hear|get|find|know|learn)|who told you|how do you know",
     "I read about it in a public report: {source}"),
    ("call", r"\bcall (?:me|us|you|our office|the office|my (?:cell|office))\b|give (?:me|us) a (?:call|ring)|phone call|\bzoom\b|\bteams meeting\b|(?:hop|jump|get) on a|(?:schedule|set up) a (?:call|meeting)|available to (?:talk|speak)|your (?:phone )?number",
     "I keep everything in email, so we both have a clear written record. Send whatever is easiest and I'll answer here."),
]
CLOSED = {"handled", "forwarded", "no fee", "not closing", "phone only", "no fit", "closed", "companies only", "staff not told"}
WRONG = re.compile(r"(?:not|n't) (?:be )?(?:the )?(?:right|correct|best) (?:person|contact|department)|wrong (?:person|department|address)|don't handle", re.I)
YES = re.compile(r"(?<!not )\binterested\b|(?<!not )(?<!make )(?<!n't )\bsure\b|\b(?:yes|sounds good|please (?:do(?! not|n't)|send|share|go ahead)|tell me more|more info|we (?:do |will |may |might )?(?:have(?! (?:\w+ )?(?:sold|nothing|no\b|a buyer|an? (?:auction|liquidat|broker|dealer)))|be selling|sell)|(?:like|want|looking|need|planning) to sell|(?:would|'d|might|could) consider|i(?:'m| am) the (?:right )?(?:person|contact)|i handle|i can help|i own the (?:company|business|shop|plant)|(?:everything|it all|all of it) (?:has|needs) to go|go ahead|what (?:info\w* )?do you need)\b", re.I)

BUYER = [
    ("forwarded", r"\b(?:forwarded|passed)\b[^.?\n]{0,40}\b(?:on|to)\b", "Thank you for passing it on. I'll wait to hear from them, and they can answer me here."),
    ("no fee", r"(?:don't|do not|never|not|no longer) (?:\w+ ){0,2}(?:pay|offer|do|have|work with)\b[^.?\n]{0,40}(?:fee|commission|finder|referral|introduction)|do not offer that|^\W*no fees?\W*$|\bno (?:commissions?|finder'?s? fees?|referral fees?)\b(?! (?:limit|cap|maximum))|^\W*no fees?\b[^.\n]{0,25}\b(?:gift|thank|swag|lunch)|(?:don't|do not|never|not) (?:work|deal) with (?:any )?(?:third[- ]part\w+|brokers?|finders?|middlem[ae]n|outside)",
     "Thank you for the clear answer. I only make introductions where a fee is agreed in writing first, so I'll leave it there. If that ever changes, just reply here."),
    ("no fee", r"^\W*(?:thank(?:s| you)\W+)?not (?:at this time|right now)\W*$", "Thank you for letting me know. I'll leave it there. If that ever changes, just reply here."),
    ("public", r"(?:don't|do not|won't|will not|can't|cannot|never|isn't|not)\b(?! (?:\w+ )?(?:matter|mind|care|problem|issue))[^.?\n]{0,40}\bpublic",
     "Thank you for being clear about that. My leads do start from public closing notices. What I add is the person in charge of the equipment, who has agreed to be introduced and has told me what is for sale. "
     "Would a lead like that count? If so, could you confirm it here with your fee? If not, I'll leave it there."),
    ("no fit", r"(?:don't|do not|never) (?:\w+ )?buy (?:from |at |out )?(?:plant |factory )?closings?\b|only (?:buy|deal) (?:from|with) (?:other )?dealers", "Thank you for the clear answer. I'll leave it there. If that ever changes, just reply here."),
    ("public", r"\b(?:already|we) (?:\w+ )?(?:get|track|see|monitor|follow|receive)\b[^.?\n]{0,30}\b(?:warn|closing notices|public notices)",
     "That makes sense, and I wouldn't charge you for a notice you already have. What I add is the person in charge of the equipment, who has agreed to be introduced and has told me what is for sale. "
     "Would a lead like that count? If so, could you confirm it here with your fee? If not, I'll leave it there."),
    ("site terms", r"\b(?:terms|rates?|fees?|program|everything|it(?:'s| is)?|details)\b[^.?\n]{0,30}\b(?:on|as|per) (?:the|our) (?:web ?)?(?:site|page)|\bsee (?:the|our) (?:web ?)?(?:site|page)",
     "Thank you, I'll go by the terms on your site. Two things decide whether I can start, so could you confirm them here:\n\n1. A lead counts even though the closing itself was announced publicly\n2. How long a lead stays credited to me, including later deals with the same seller"),
    ("seller first", r"\b(?:who|which|what|name)\b[^.?\n]{0,20}\b(?:the )?(?:seller|company|plant|owner)\b[^.?\n]{0,15}\b(?:is|are|first)\b",
     "I understand. I'll name the company once two things are in place: your fee terms in writing, and the seller's agreement to be introduced. After that you get the name, the contact and the equipment list together."),
    ("on purchase", r"\b(?:only|just) pay\b[^.?\n]{0,20}\b(?:when|if|once|after|on)\b[^.?\n]{0,25}\b(?:buy|bought|purchase\w*|clos\w+|sells?|sold)\b",
     "That works for me. I don't expect anything unless you buy. Could you confirm the rate, what it is calculated on, and how long after a purchase you pay it?"),
    ("volume", r"how many (?:leads|deals|plants|companies)\b[^.\n]{0,40}\?", "I can't promise a number. I'd rather send you a few where the seller has agreed to talk than a list of names."),
    ("wants", r"\bwe (?:only |mostly |mainly )?(?:buy|cover|work|operate) (?:only |mostly |mainly )?in (?!cash|bulk|person|good)[^.?\n]{2,40}(?:\bonly\b|$)|\b(?:only|mainly|mostly|just|primarily) (?:interested|looking|buy\w*|want|after|do|deal)\b(?![^.?\n]{0,20}dealers)|\b(?:we are|we're|i'm|i am|always) (?:\w+ )?(?:interested in|looking for)\b", "Thank you, I've noted that and will only bring you leads that fit. Could you also confirm your fee, what it is calculated on, and when you pay it?"),
    ("license", r"licen[sc]ed?\b[^.\n]{0,40}\?", LICENSE),
    ("region", r"(?:what|which|where)[^.?\n]{0,30}\b(?:region|area|states?|territory|located|based)\b[^.?\n]{0,30}\?",
     "I'm based in Massachusetts and work by email, so I follow plant closings anywhere in the US."),
    ("method", r"\btell me more\b|\bmore info\w*\b|\bhow (?:does|would) (?:it|this|that) work|how do you (?:find|get|source|generate) (?:your |these |the )?(?:leads|deals|companies|plants)",
     "I read state closing notices and news reports, then write to the company and ask who handles the equipment. I only pass on a company that has agreed to be introduced."),
    ("kinds", r"what (?:kinds?|types?|sorts?) of (?:equipment|machines?|machinery|leads?|plants?|deals?)\b[^.\n]{0,50}\?",
     "Mostly factories that are closing or moving: metalworking and fabrication, plastics, food and packaging. Tell me what you want most and I'll look out for it."),
    ("who", r"who (?:are|is) (?:you|this)\b|\b(?:scam|spam|legit(?:imate)?)\b|tell me (?:more )?about (?:you|yourself)",
     "I'm an independent finder, working on my own. I read public closing notices, write to the company, and introduce it to a buyer once it agrees. I don't buy, sell or hold anything myself."),
    ("only new", r"\b(?:only|just) pay\b[^.?\n]{0,30}\b(?:don't|do not|didn't|not) (?:already )?(?:know|have|heard)|\b(?:must|has to|have to|needs to) be (?:new|unknown) to us\b",
     "That's fair. When I introduce a seller, just tell me within a few days if you were already in touch with them, and since when. If you were, I'll drop my claim. Could you also confirm your fee, what it is calculated on, and when you pay it?"),
    ("charge", r"what do you charge|how much do you (?:charge|want|take)|what(?:'s| is) your (?:fee|rate|cut|commission)",
     "There is nothing to pay up front. If you buy from a seller I introduce, you pay me a finder's fee we've agreed in writing beforehand. What do you normally pay, what is it calculated on, and when do you pay it?"),
    ("quality", r"\b(?:leads?|they|these)\b[^.?\n]{0,25}\b(?:good|real|qualified|legit\w*|serious|exclusive)\b[^.\n]{0,20}\?",
     "You only hear from me once the person in charge of the equipment has agreed to be introduced and has told me what is for sale. You can check the closing yourself, because I include the public notice."),
    ("no fit", r"^\W*not (?:at this time|right now|now)\b[^.?\n]{0,20}\bkeep (?:us|me|our)\b", "Thank you for letting me know. I'll leave it there. If that ever changes, just reply here."),
    ("known", r"already (?:know(?! about\W*$)|aware|in (?:touch|talks|contact)|spoke|working with (?:them|this|that|the))",
     "Thanks for telling me. So we both have a clear record, could you send the date you first had contact with them about this equipment? "
     "If you were already in talks, I'll drop my claim on this one."),
    ("leads", r"(?:have|got) any(?:thing|\w* leads?)\b|what (?:do you have|equipment|leads?|machines?)|send (?:them|leads?|anything|it) (?:over|along|to|my way|our way)\b|send (?:me|us|over) (?:the |your |any )?(?:leads?|list|details|info|what you(?:'ve| have))|send (?:me |us )?(?:some |any )?(?:photos|pictures)|(?:which|what) (?:plant|compan|facilit)",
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


SIGNOFF = re.compile(r"^\s*(?:many |kind |best |warm )?(?:thanks|thank you|regards|best|sincerely|cheers|respectfully|yours truly)[\w ]{0,12}[,.!]?\s*$", re.I)
JOB = re.compile(r"\b(?:manager|director|president|owner|officer|vp|ceo|cfo|coo|engineer|supervisor|controller|buyer|purchasing|operations|maintenance|assistant|coordinator|partner|founder|sales|human resources|hr)\b", re.I)
PERSON = re.compile(r"^[A-Z][a-zA-Z'\u2019.-]*(?: [A-Z][a-zA-Z'\u2019.-]*){1,3}$")


def signature(said):
    """Who signed, as "Name, job title", from the lines under their sign-off. Empty if it isn't clear."""
    lines = [x.strip() for x in said.splitlines()]
    start = next((n for n in range(len(lines) - 1, -1, -1) if SIGNOFF.match(lines[n])), None)
    if start is None:
        return ""
    under = [x for x in lines[start + 1:] if x][:3]
    if not under:
        return ""
    name, _, rest = under[0].partition(",")
    if not PERSON.match(name) or JOB.search(name):
        return ""
    title = next((x.strip(" ,|") for x in [rest, *under[1:]] if JOB.search(x) and len(x) < 60 and "@" not in x), "")
    return f"{name}, {title}" if title else name


MONTH = "january february march april may june july august september october november december".split()
OUT_BY = re.compile(r"\b(?:out|removed|gone|cleared|empt(?:y|ied)|vacat\w*|deadline|lease (?:ends|is up|expires|runs out))\b[^\n?]{0,60}?(?:\b(?P<end>end of )?(?P<month>" + "|".join(f"{m[:3]}(?:{m[3:]})?" for m in MONTH)
                    + r")\b\.?(?: (?P<day>\d{1,2})(?:st|nd|rd|th)?\b(?!\d))?(?:,? (?P<year>20\d\d))?|\b(?P<m>\d{1,2})/(?P<d>\d{1,2})(?:/(?P<y>(?:20)?\d\d))?\b)", re.I)
NO_DATE = re.compile(r"\bout of (?:the )?office\b|\b(?:not|n't|no)\b[^.\n]{0,15}$", re.I)


def out_by(said, today):
    """The date the seller says the machines must be out of the building, or None. A month alone counts as its last day."""
    for m in OUT_BY.finditer(said):
        if NO_DATE.search(said[max(0, m.start() - 25):m.start()]) or NO_DATE.search(m[0]):
            continue
        month = int(m["m"]) if m["m"] else [x[:3] for x in MONTH].index(m["month"][:3].lower()) + 1
        number, year = m["d"] or m["day"], m["y"] or m["year"]
        for y in [int(year) % 100 + 2000] if year else [today.year, today.year + 1]:
            try:
                d = dt.date(y, month, int(number)) if number else (dt.date(y + month // 12, month % 12 + 1, 1) - dt.timedelta(days=1))
            except ValueError:
                break
            if today <= d <= today + dt.timedelta(days=500):
                return d
    return None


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


BY_SELLER = "The seller agreed to hear from you and knows the machines best, so please ask them directly, at the contact in my introduction. If they don't answer within a few days, tell me and I'll write to them."
DEAL = [  # a buyer's reaction to an introduction. The first that fits decides
    ("disputed", r"(?:don't|do not|won't|will not|not going to) (?:owe|pay)\b[^.\n]{0,40}|\bfound (?:it|them|this) (?:ourselves|on our own)|\bnot (?:be )?(?:paying|owed|credited|eligible)\b|\d\s?%,? (?:not|instead of|rather than) (?:the )?\d|\b(?:lower|reduced|smaller|half the) (?:fee|rate|commission)\b", ""),
    ("known", r"already (?:know|knew|aware|had|have|in (?:touch|talks|contact|discussions?)|spoke|talking|working with)|\b(?:knew|know) (?:about )?(?:them|this|it) (?:already|before)|in (?:touch|talks|contact) with (?:them|\w+) (?:since|before)",
     "Thanks for telling me. So we both have a clear record, could you send the date you first had contact with them about this equipment? If you were already in talks, I'll drop my claim on this one."),
    ("credited", r"(?<!not )(?<!n't )\b(?:credit(?:ed)? (?:to|goes to) you|you(?:'re| are| will be|'ll be| have been)? (?:\w+ )?credit(?:ed)?|lead is (?:new|yours|registered|accepted)|(?:is |it's )?new to us|registered (?:it|this|the lead|to you|under your)|we (?:accept|confirm) (?:the|this|your) lead)\b|^\W*confirmed\b",
     "Thank you for confirming. I'll check in with you in a few weeks. If you buy before then, please send me the date and the amount the fee is based on."),
    ("no contact", r"(?:not|n't|no|never)\b[^.\n]{0,30}\b(?:answer\w*|respon\w*|repl\w+|call\w* back|returned|reach(?:ed)?|heard (?:back|from))\b[^.\n]{0,40}|\bno (?:answer|response|reply)\b",
     "Thank you for telling me. I'll write to the seller and ask them to get in touch with you."),
    ("relay", r"\b(?:ask|tell|see if) (?:them|the seller|him|her)\b[^.\n]{0,30}\b(?:if|whether|take|accept|that)\b", "I leave price and terms to the two of you, so please put that to the seller directly. If they don't answer within a few days, tell me and I'll write to them."),
    ("in talks", r"\b(?:made|sent|submitted|gave)\b[^.\n]{0,20}\b(?:offer|bid|quote|proposal)\b|\b(?:will|'ll|going to|plan to) (?:bid|quote|make (?:them )?an offer|inspect|visit)\b|\bnegotiat\w+|\b(?:visited|inspected|toured|site visit|inspection)\b|\bstill (?:in talks|talking|working on|waiting|discussing)\b|\bin (?:talks|discussions)\b",
     "Thank you for the update. When it closes, please send me the date and the amount the fee is based on, and I'll send the invoice."),
    ("ask the seller", r"\b(?:serials?|photos?|pictures?|asking price|specs?|hours|condition|under power|when (?:does|do|must|can|could)|still available|how much (?:do|are|does) they|what do they want|videos?|dimensions|voltage|tonnage|model numbers?)\b", BY_SELLER),
    ("received", r"\b(?:got it|received|thanks|thank you|will (?:reach out|contact|call|be in touch)|(?:we|i)'ll (?:reach out|contact|call|get in touch))\b",
     "Thank you. Could you also confirm in one line that this lead is new to you and is credited to me? Then we both have it in writing."),
]
SOURCE = [  # companies in the other lanes that we offer to introduce to a partner
    ("handled", _pattern(SELLER, "handled") + r"|\b(?:happy|satisfied|locked in|under contract) (?:with|until|through)\b", "Thank you for letting me know. I'll leave it there. If that ever changes, you're welcome to reply to this email."),
    ("forwarded", _pattern(SELLER, "forwarded"), "Thank you for passing it on. I'll wait to hear from them, and they can answer me here."),
    ("cost", _pattern(SELLER, "cost") + r"|how much (?:does|is|would) (?:it|this|that)", "You pay me nothing. If you sign up with the company I introduce, it may pay me a fee. You can compare it with others and say no at any point."),
    ("source", r"(?:how|where) did you (?:hear|get|find|know|learn)|who told you", "I found your company through public information: {source}"),
    ("who", _pattern(SELLER, "who"), "I'm an independent finder, working on my own. I introduce companies to each other by email, and only after both say yes. I don't work for the company in my first email."),
    ("private", _pattern(SELLER, "private"), "I share nothing until you say yes. After that I pass on only the name and work email you give me."),
    ("call", SELLER[-1][1], "I keep everything in email, so we both have a clear written record. Send whatever is easiest and I'll answer here."),
]
PARTNER = [  # other lanes: companies that pay for introductions. Only what is true of every one of them.
    ("no fee", _pattern(BUYER, "no fee"), "Thank you for the clear answer. I only make introductions where a fee is agreed in writing first, so I'll leave it there. If that ever changes, just reply here."),
    ("closed", r"\b(?:program|page|offer|it)\b[^.\n]{0,30}\b(?:closed|ended|discontinued|outdated|paused|retired)\b|no longer (?:offer|run|have|accept)\w*", "Thank you for telling me. I'll leave it there. If you open it again, just reply here."),
    ("companies only", r"\bonly (?:work|partner|deal|accept|take)\b[^.\n]{0,30}\b(?:companies|businesses|agencies|registered|llcs?|corporations|customers|clients)\b", "Thank you for being clear about that. I'm an individual, so I'll leave it there. If that changes, just reply here."),
    ("audience", r"\b(?:audience|website|following|followers|newsletter|social media|traffic|email list|client base|network)\b[^.\n]{0,30}\?", "I don't have an audience or a list. I look for companies that seem to need what you offer and write to them one at a time. Does that fit your program?"),
    ("industry", r"\b(?:what|which) (?:kinds?|types?|sorts?|industr\w+|sectors?|verticals?)\b[^.\n]{0,50}\?", "I don't have contacts waiting. I'd look for the kind of company you want most, so could you tell me which ones those are, and which you can't take?"),
    ("volume", r"how many (?:referrals|leads|clients|customers|introductions)\b[^.\n]{0,40}\?", "I can't promise a number. I'd rather send you a few that have agreed to talk than a list of names."),
    ("leads", _pattern(BUYER, "leads") + r"|who (?:do|did|are) you (?:have in mind|thinking)|do you have (?:someone|anyone|(?:a|any) (?:\w+ )?(?:clients?|leads?|sellers?|deals?|customers?|referrals?|companies|company|one)\b)|(?:client|deal|seller|customer)s? (?:in mind|ready|now|right now|today)",
     "I don't have anyone ready to introduce today. I wanted your terms in writing first, so I can tell people accurately who you are and that you may pay me. "
     "I'll only introduce someone after they say yes."),
    ("call", SELLER[-1][1], "I keep everything in email, so we both have a clear written record. Could you answer the questions in my first email here?"),
]
LISTING_GONE = re.compile(r"(?:went|is|it's|now|already|currently) (?!not )(?:\w+ )?(?:under contract|pending|sold|off the market)|no longer available|^\W*(?:sold|under contract)\b|accepted an offer|(?:not|n't) (?:available|for sale)|not (?:open|interested)|"
                          r"(?:won't|will not|can't|cannot|doesn't|does not|not|no|never)\b[^.?\n]{0,30}\bassign", re.I)
LISTING = [  # listing agents. Nothing here is an offer.
    ("agent", r"(?:working with|have|represented by) (?:an?|your) (?:\w+ )?(?:agent|realtor|broker)\b", "I don't have an agent, and I'm not one myself."),
    ("available", r"\b(?:yes|still|is|it's) (?:\w+ )?(?:available|active|for sale)\b|\bopen to\b|\bassign\w* (?:is|are|would be) (?:ok|okay|fine|allowed|acceptable|not a problem)|(?:send|make|submit|write)[^.?\n]{0,20}\boffer\b|(?:best|highest) (?:number|price|offer)|what (?:would|can|could|will) you (?:pay|offer)",
     "I'm not ready to name a price yet. Could you send recent photos, what you know about the repairs, and the nearby sales you'd look at? "
     "I'll use them to find out what a cash buyer would pay. I won't make an offer or sign anything until I know that, and I'll tell you either way."),
]
RATE = re.compile(r"\b50[/-]50\b|\bsplit (?:the |our )?(?:profit|fee|commission)|\d(?:\.\d+)?\s?%|\bpercent\b|\$\s?\d|\b(?:within|net|after) \d+ days\b|\bnet[- ]?\d+\b|\bpoints\b|\ba (?:third|quarter|half|fifth|tenth) of\b|\bhalf of (?:the|our|what)\b|\b(?:once|when|after) (?:we|they)(?:'ve| have|'re| are)? (?:been |get )?paid\b|\b\d+ days\b|\b(?:flat fee|commission|finder'?s fee|referral fee)\b", re.I)


def stated_terms(said):
    """The sentences where a buyer states a rate, an amount, when it pays or how long a lead is credited, word for word."""
    parts = (x.strip(" -*\t") for x in re.split(r"(?<=[.!?;])\s+|\n+", said))
    return "\n".join(dict.fromkeys(x for x in parts if (RATE.search(x) or re.search(FEE_GAPS[2][1], x, re.I)) and not x.endswith("?")))[:800]

# A machine's story, as used-machine dealers ask for it: what it did, what was fixed, what is wrong with it.
HISTORY = (r"\b(?:rebuil[dt]|overhaul\w*|refurbish\w*|retrofit\w*|repair\w*|serviced|maintained|maintenance|crash(?:ed)?|broken|broke down|worn|leak(?:s|ing)?|cracked|fault(?:s|y)?|for parts|spindle hours|cutting hours)\b|"
           r"\b(?:not|n't|no longer|never) (?:\w+ )?(?:run|runs|work|works|working|running|power up|hold tolerance|installed|used)\b|\bneeds? (?:an? )?(?:new |some )?(?:work|repairs?|parts?|spindle|motor|control\w*|drive|pump|board|bearings?)\b|"
           r"\b(?:was|were|been) (?:running|used (?:for|to|on)|making|in a (?:fire|flood))\b|\b(?:it|they|that one|machines?|line|press(?:es)?|lathes?|mills?|[a-z]+-?\d\w*) (?:\w+ )?(?:made|makes|ran|cut|stamped|molded|filled|packed)\b(?! (?:in|by)\b)|\bno (?:known )?(?:faults|problems|issues)\b")


GAPS = [  # (short name, what shows it is already answered, the question)
    ("the person who decides", r"\bi(?:'m| am) (?:the|in charge|responsible|handling)|\bi handle\b|\b(?:contact|decision|decides?|owner|manager)\b[^\n]*@", "The name and email of the person who decides on the equipment"),
    ("years or serial numbers", None, "The year or serial number of the machines that don't have one in your list"),
    ("whether it runs", r"\b(?:runs|running|operational|working (?:order|condition)|in (?:good|fair|poor|excellent) (?:shape|condition|order)|under power|not working|down)\b", "Whether the machines still run"),
    ("photos", r"\b(?:photos?|pictures?|images?)\b", "Any photos you already have, and a short video of anything you can still run"),
    ("the date it must be out", r"\b(?:out|removed|gone|vacate\w*|cleared) (?:of [\w ]{1,20} )?by\b|\bdeadline\b|\bmust be out\b|\blease (?:ends|is up|expires)", "The date it must be out of the building"),
    ("leases or loans", r"\b(?:leased|loans?|liens?|financed|own(?:ed)? (?:it |them |everything )?outright|free and clear|paid off)\b", "Whether any of it is leased or has a loan against it"),
    ("what the machines made and known faults", HISTORY, "What the machines made, and any faults or repairs you know of"),
]


def missing(equipment, contact, said, questions=False):
    """What a buyer will ask that the seller hasn't said yet. Marketplaces score listings the same way."""
    text = f"{equipment}\n{said}".replace("\u2019", "'")
    rows = [x for x in (equipment or "").splitlines() if x.strip()]
    out = [] if rows else [("the equipment list", "A rough list: machine, make, model, year if known, and whether it still runs")]
    for name, pattern, question in GAPS:
        if name.startswith("years"):
            have = not rows or all(YEAR.search(x) or re.search(r"\bs/?n\b|serial", x, re.I) for x in rows)
        else:
            have = bool(re.search(pattern, text, re.I)) or (name == "the person who decides" and bool(contact))
        if not have:
            out.append((name, question))
    return [q if questions else n for n, q in out]


def ask_for_rest(said, to=""):
    """The full list of questions, or only the ones a seller who already sent a list hasn't answered."""
    got = facts(said, to)
    sent = re.search(r"\b(?:attached|attaching|attachment|enclosed)\b", said, re.I) and re.search(r"\b(?:list|inventory|spreadsheet|schedule|machines|equipment|assets?)\b", said, re.I)
    if not got.get("equipment") and not sent:
        return LIST
    rest = missing(got.get("equipment") or "attached", got.get("contact", ""), said, questions=True)
    tail = LIST.split("\n\n")[-1]
    if not rest:
        return "Thank you for the list. That's everything I need for now.\n\n" + tail
    return "Thank you for the list. To introduce you properly, could you also send me:\n\n" + "\n".join(f"{n}. {q}" for n, q in enumerate(rest, 1)) + "\n\n" + tail


SOLD = re.compile(r"\bwe (?:have |'ve )?(?:bought|purchased|acquired|closed)\b|\b(?:deal|purchase|sale) (?:has |is |was )?(?:closed|done|completed?|gone through)\b", re.I)
PASSED = re.compile(r"\bpass(?:ed|ing)?\b|\b(?:fell through|too (?:old|far|small|big|expensive|high)|not a (?:good )?fit|couldn't agree|could not agree|didn't work out|did not work out|decided against|sold (?:it )?(?:to|elsewhere)|(?:went|going|gone) with (?:someone|somebody|another|a different)|(?:outside|out) (?:of )?our (?:\w+ )?(?:territory|area|range|region)|not interested|no interest|nothing (?:here |there )?for us|too much junk|(?:don't|do not) (?:buy|handle|deal in) (?:this|these|that|those))\b", re.I)


def outcome(said):
    """("sold" | "passed" | "", their sentence) from a buyer answering how an introduction went."""
    parts = [x.strip() for x in re.split(r"(?<=[.!?;])\s+|\n+", said.replace("\u2019", "'")) if x.strip()]
    for kind, pattern in (("sold", SOLD), ("passed", PASSED)):
        for x in parts:
            hit = pattern.search(x)
            if hit and not x.endswith("?") and not re.search(r"\b(?:not|n't|never|once|if|when|until|before|hope)\b[^.]{0,30}$", x[:hit.start()], re.I) and not re.search(r"n't\b[^.]{0,20}$", x[:hit.start()]):
                return kind, x[:300]
    return "", ""


POINTER = re.compile(r"\b(?:contact|reach(?: out)?|e-?mail|write|speak|talk|get in touch|connect|handle[sd]?|handling|in charge|responsible|right person|best person|oversees?)\b", re.I)


def referral(said, item, sender=""):
    """The colleague they told us to write to instead, or "". Their own address in a signature doesn't count."""
    own = {item.get("to", "").lower(), sender.lower()}
    for m in EMAIL.finditer(said):
        if m[0].lower() in own:
            continue
        before = re.split(r"[?\n]", said[max(0, m.start() - 110):m.start()])[-1]
        words = list(POINTER.finditer(before))
        if words:
            last = words[-1]
            if not re.search(r"\b(?:me|myself|us)\b", before[last.end():], re.I) and not re.search(r"\b(?:not|never)\b|n't\b", before[max(0, last.start() - 18):last.start()], re.I):
                return m[0]
        elif re.match(r"[^\n?]{0,40}\b(?:handles|is in charge|is responsible|oversees)\b", said[m.end():], re.I):
            return m[0]
    return ""


WAIT = re.compile(r"(?:not|n't) (?:buying|selling|purchasing|looking)\b[^.\n]{0,25}\b(?:until|till|before)\b|not (?:yet|ready|now|right now|at this (?:time|point)|decided|sure yet|until|for)|(?:n't|not) (?:be |have |know |decide|made)|too (?:early|soon)|check back|circle back|follow up|touch base|try (?:me|us|again)|(?:contact|reach out|get back|get in touch|write|email)[^.\n]{0,25}(?:again|later|in|after|next)\b|"
                  r"still (?:deciding|running|operating|working)|will (?:know|decide|have)|later|\b(?:maybe|perhaps|possibly|probably)(?: \w+){0,3} (?:in|by|after|around|next|early|late)\b", re.I)


LEAVE_OUT = r"\b(?:not|except(?: for)?|leave out|leaving out|without|skip|drop|avoid|other than|apart from|no to|remove|exclude|instead of|already (?:\w+ ){0,3}(?:to|with|know|knows|using|have|contacted))\b|n't\b"
FINE = re.compile(r"\b(?:yes|ok(?:ay)?|sure|fine|good|happy|great|go ahead|please|works|approved?)\b", re.I)


def called(name):
    """A pattern for the ways a person writes a buyer's name: in full, its first two words, its initials, or a long first word."""
    plain = re.sub(r"\(.*?\)", "", name).strip()
    words = re.findall(r"[A-Za-z0-9&]+", plain)
    ways = [plain, " ".join(words[:2]), *re.findall(r"\(([A-Z]{2,6})\)", name)]
    if words and (len(words[0]) > 4 or words[0].isupper()) or len(words) > 1 and len(words[0]) > 3:
        ways.append(words[0])
    return r"\b(?:" + "|".join(re.escape(w) for w in sorted({w for w in ways if w}, key=len, reverse=True)) + r")\b"


def buyer_choices(text, named):
    """{buyer id: "yes" | "no" | "unclear"} for the buyers a seller mentions when asked to approve them by name.

    Anything short of a plain yes is held. A doubt about someone we can't identify holds every buyer.
    """
    if re.match(r"\W*(?:(?:hi|hello|thanks|thank you)[ ,.!]+)?(?:no|not|none|neither)(?: thanks?| thank you)?,? (?:to|of) (?:both|all|any|either|them|these|those)\b(?![^\n]*\b(?:but|except|yet|only)\b)", text, re.I):
        return dict.fromkeys(named, "no")
    out = {}
    for clause in re.split(r"[.;:\n]+|,\s*|\bbut\b|\bhowever\b", text, flags=re.I):
        for buyer, name in named.items():
            hit = re.search(called(name), clause, re.I)
            if not hit:
                continue
            before, after = clause[:hit.start()], clause[hit.end():]
            if re.search(rf"(?:{LEAVE_OUT})[^?]{{0,25}}$", before, re.I) or re.match(rf"[^?]{{0,20}}(?:{LEAVE_OUT}|\b(?:out|no)\b)", after, re.I):
                say = "no"
            elif re.search(r"\b(?:only|just)\b", clause, re.I):
                say = "yes"
                out.update({b: "no" for b in named if b not in out and b != buyer})
            else:
                say = "yes" if FINE.search(clause) and not re.search(LEAVE_OUT, clause, re.I) else "unclear"
            if not (out.get(buyer) == "unclear" and say == "yes"):
                out[buyer] = say
    if not out and re.search(LEAVE_OUT + r"|\b(?:one of them|the (?:first|second|third|last|other) one|only|just)\b", text, re.I):
        return dict.fromkeys(named, "unclear")
    return out


FEE_GAPS = [  # (short name, what shows it is answered, the question)
    ("what the fee is based on", r"(?:%|percent)\s*(?:finder'?s? fee |fee |commission )?(?:of|on)\b|based on|calculated (?:on|from)|\bflat\b|(?:\$\s?[\d,.]+|%) (?:per|for each|for every|a) (?:\w+ )?(?:lead|machine|deal|referral|unit)\b|\b(?:gross|net) (?:profit|price|sale|margin)|(?:purchase|sale|selling) price", "What the fee is calculated on, for example the price you pay the seller"),
    ("when it is paid", r"\b(?:within|net|in|after)[ -]?\d{1,3}\b|\b(?:upon|at|on|after|once|when|as soon as)\b[^.?\n]{0,40}\b(?:clos\w+|paid|pays?|payment|purchase|sale|sells?|sold|funds?|fund(?:s|ed)|remov\w+|complet\w+|deliver\w+)\b|\bsame (?:day|week)\b", "When you pay it after a deal closes"),
    ("how long a lead stays yours", r"\b(?:credit\w*|regist\w*|valid|good for|protect\w*|honou?r\w*|expires?|stays?|yours)\b[^.\n]{0,40}\b(?:\d{1,3}|one|two|three|six|twelve)[ -]?(?:day|month|year)s?\b|\b(?:indefinite\w*|no (?:time limit|expiration|expiry)|for life|always yours|any future (?:deal|purchase|sale)s?)\b", "How long a lead stays credited to me, including later deals with the same seller"),
    ("that a publicly announced closing counts", r"\bpublic\w*\b|\bqualif\w+|\b(?:that|those|they|it|leads?)(?: like that)? (?:would |do |does |will |still )?count|\bannounced\b", "That a lead counts even though the closing itself was announced publicly"),
]


NO_FEE = next(pattern for topic, pattern, _ in BUYER if topic == "no fee")
PAYS = re.compile(r"\d\s?%|percent|\$\s?\d|flat fee|\b50[/-]50\b|\bsplit (?:the |our )?(?:profit|fee|commission)", re.I)


def fee_gaps(said, questions=False, partner=False):
    """What a payer's fee terms still leave open. Agreeing without these is how a fee gets lost. A partner in another lane buys no plants."""
    text = said.replace("\u2019", "'")
    parts = [x for x in re.split(r"(?<=[.!?;])\s+|\n+", text) if not x.strip().endswith("?")]
    return [(q.split(", for example")[0].split(", including")[0] if partner else q) if questions else n for n, pattern, q in FEE_GAPS[:3 if partner else 4] if not any(re.search(pattern, x, re.I) for x in parts)]


def draft_answer(body, item, sender="", today=None, earlier=""):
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
    if (item.get("id") or "").startswith("asked-"):  # the seller, about the buyers it met
        from .seller import report
        names = item.get("buyer_names") or {}
        found = report(said, names)
        out.update(found)
        who = names.get(found.get("sold_to"))
        out["note"] = (f"They say they sold to {who}. A message asking {who} for the date and the fee comes with the next daily run." if who else
                       "They report a sale, but not clearly to a buyer you introduced. Read it, and if it was one, ask that buyer for the fee." if found else "Read what they say about the buyers.")
        if found and "?" not in text and not HAND.search(text):
            out.update(topics=["sold"], answer=f"Hello,\n\nThank you for telling me, and I'm glad it moved. If anything else comes up for sale, you're welcome to reply here.\n\n{NAME}\n{ADDRESS}")
        return out
    delivered = "for confirming your terms" in (item.get("body") or "")  # a list of leads sent to a partner that agreed
    if kind.startswith("introduction"):
        how, words = outcome(text)
        if how:
            out.update(topics=[how], outcome=how, outcome_words=words)
        if how == "sold":
            out["note"] = "They report a sale. Enter the fee and sale date on the introduction, then send the invoice."
            return out
        if how == "passed" and not HAND.search(text):
            out["note"] = "They passed on this one. Their reason is kept, so later leads can fit them better."
            out["answer"] = f"Hello,\n\nThank you for telling me. That helps me send you better leads. I'll be in touch when I have one that fits.\n\nDo you know another dealer who handles this kind of machine? The name is enough. Please keep the seller's details to yourself. I'll ask the seller before I contact anyone else.\n\n{NAME}\n{ADDRESS}"
            return out
    lane_source = kind.startswith("lane") and item.get("role") == "source" and item.get("lane") != "Real estate wholesaling"
    asks = re.sub(r"[^.!\n]+", lambda m: " " if HARMLESS.search(m[0]) else m[0], text) if seller else re.sub(r"\b(?:of|on) (?:the |each |any |their )?(?:[\w'-]+ ){0,3}contract\b", " ", text, flags=re.I)  # "10% of the first year contract" is a rate
    if re.search(r"\bis (?:this|that|it) (?:an? )?(?:ai|bot|chatgpt|automated)\b|\bare you (?:an? )?(?:ai|bot|robot|chatgpt|real|human)\b|\breal (?:person|human)\b[^.\n]{0,15}\?", text, re.I):
        out["note"] = "They ask whether a person or a program wrote this. Answer it yourself, truthfully."
        return out
    if re.search(r"\breferences?\b[^.\n]{0,20}\?|\b(?:are you|do you (?:have|carry)) (?:bonded|insur\w+)", text, re.I):
        out["note"] = "They ask for references or insurance. Only you know what is true, so answer it yourself."
        return out
    if not re.search(r"\?", text) and re.search(r"\b(?:run|bring|take|discuss|check|talk) (?:this |it |that )?(?:by|up with|to|with|over with) (?:our|my|the)\b(?! (?:\w+ )?(?:auction\w*|dealer|list|trustee|receiver|bank|court|lender))|\brun (?:this|it|that|them|these|those)(?: \w+){0,2} (?:by|past) \w+|\blet me (?:talk|speak|check|discuss)\b[^.\n]{0,15}\b(?:with|to)\b(?! you)|\b(?:need|get|await\w*|pending|wait\w* (?:for|on))\b[^.\n]{0,25}\bapproval\b|\b(?:he|she|they|owner|manager)(?:'s|'re| is| are) (?:out|away|off|traveling|on vacation)\b", text, re.I) and not HAND.search(asks) and not offers(text):
        out["note"] = "They are asking someone inside the company, so nothing needs answering yet."
        return out
    registering = (item.get("id") or "").startswith("register-")  # the seller isn't named to them yet
    if (kind.startswith("introduction") or delivered) and not registering and not re.search(r"\bw-?9\b|\bnda\b|\bsign", text, re.I):
        if re.search(r"\bhow (?:do|should|would|can) (?:you|we|i)\b[^.\n]{0,20}\bpa(?:y|id)\b|\b(?:bank|ach|wire|routing|check payable|remit)\b|\binvoice\b|(?:will|'ll|going to) pay (?:you\b|your|the fee)", text, re.I):
            out["note"] = "They want to pay, or ask how. Send the invoice from Finder desk, and give payment details only to an address on the buyer's own site."
            return out
        for topic, pattern, words in DEAL:
            if re.search(pattern, text, re.I):
                out["topics"] = [topic]
                out["note"] = {"disputed": "They say no fee is due, or a lower one than agreed. Run `proof` with the company's name for the dated record, then answer it yourself.",
                               "known": "They say they knew the seller already. Run `proof` with the company's name before you give up the claim.",
                               "credited": "They seem to credit you with this lead. Check, then press Buyer credited me.",
                               "no contact": "The seller isn't answering them. Write to the seller in your thread with them."}.get(topic, "")
                if words:
                    out["answer"] = "Hello,\n\n" + ("" if words.startswith("Thank") else "Thank you for getting back to me.\n\n") + words + f"\n\n{NAME}\n{ADDRESS}"
                return out
        out["note"] = "Nothing prepared fits what they wrote."
        return out
    if registering:
        if re.search(r"\b(?:registered|acknowledg\w+|approved|accepted|new to us|(?:is|are) protected|go ahead|please (?:send|share|introduce)|lead (?:number|id))\b", text, re.I) and not re.search(r"(?:\b(?:not|before|until|once|unless)|n't)\b[^.\n]{0,40}\b(?:registered|approved|accepted|new)\b", text, re.I):
            out["topics"] = ["registered"]
            out["note"] = "They seem to have registered the lead. Check that they say so in writing, sign the agreement if there is one, then press the button that they agreed. The introduction comes with the next daily run."
            return out
        if re.search(r"\b(?:who|which|what|name)\b[^.?\n]{0,30}\b(?:company|seller|plant|owner|it|this)\b", text, re.I):
            out["topics"] = ["seller first"]
            out["note"] = "They want the name first. Naming it before they register it can cost you the fee."
            out["answer"] = f"Hello,\n\nThank you for getting back to me. I'll name the company as soon as you confirm in writing that the lead is registered to me. The state, the kind of plant and the equipment are in my first email. Is that enough to register it?\n\n{NAME}\n{ADDRESS}"
            return out
        if re.search(r"\b(?:photos?|pictures?|serials?|years?|hours|condition|asking price|more (?:detail|info)\w*|specs?)\b", text, re.I) and not HAND.search(text):
            out["topics"] = ["details"]
            out["answer"] = f"Hello,\n\nThank you for getting back to me. What I have so far is in my first email. The seller can give you the rest directly once you've registered the lead and I've introduced you. Could you register it on that basis?\n\n{NAME}\n{ADDRESS}"
            return out
    if HAND.search(asks) and not (seller and re.search(SELLER[0][1], text, re.I) and not papers(re.sub(r"\bbank\b", " ", said, flags=re.I))):
        asked = papers(said)
        out["note"] = ("They ask for " + " and ".join(asked) + ", so this one is yours to answer. " + " ".join(f"For {n}: {how}." for n, _, how in PAPERS if n in asked) if asked
                       else "They mention paperwork, a signature, or tax or bank details, so this one is yours to answer.")
        return out
    partner = kind.startswith("lane") and item.get("role") == "payer" and item.get("lane") != "Real estate wholesaling"
    if lane_source:
        for topic, pattern, words in SOURCE:
            if re.search(pattern, text, re.I) and ("{source}" not in words or item.get("source")):
                out["topics"].append(topic)
                parts = [words.replace("{source}", item.get("source") or "")]
                if topic in CLOSED:
                    out["topics"] = [topic]
                    out["answer"] = f"Hello,\n\n{parts[0]}\n\n{NAME}\n{ADDRESS}"
                    return out
                out["answer"] += ("\n\n" if out["answer"] else "") + parts[0]
        when = later_on(body, today or dt.date.today()) if WAIT.search(text) else None
        if when:
            out["topics"].append("later")
            out["later_until"] = str(when)
            out["answer"] += ("\n\n" if out["answer"] else "") + f"That's fine, there is no rush on my side. I'll check back with you around {when:%B} {when.day}."
        elif YES.search(SOFT.sub(" ", text)) or re.search(r"\bopen to\b|\bhappy to\b", text, re.I) and not mixed(text):
            out["topics"].append("yes")
            out["answer"] += ("\n\n" if out["answer"] else "") + "To introduce you, I need the name and work email of the right person, and your OK to share them. Please also answer any question in my first email. I'll share only that, and only with the company I named there."
        if out["answer"]:
            out["answer"] = f"Hello,\n\nThank you for getting back to me.\n\n{out['answer']}\n\n{NAME}\n{ADDRESS}"
        else:
            out["note"] = "Nothing prepared fits what they wrote."
        return out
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
    naming = (item.get("id") or "").startswith("names-")  # they were asked to approve buyers by name, and every doubt about one counts
    if mixed(text) and not naming:
        out["note"] = "They seem to say yes and also ask you to stop or limit something. Read it before you answer."
        return out
    others = [e for e in EMAIL.findall(text) if e.lower() != item.get("to", "").lower()]
    parts = []
    if seller and not naming:
        if not facts(said, item.get("to", "")).get("equipment") and re.search(_pattern(SELLER, "undecided"), text, re.I) and not re.search(WAIT, text):
            out["topics"].append("undecided")
            parts.append(next(words for t, _, words in SELLER if t == "undecided"))
        text = re.sub(r"\bnot sure\b[^.\n]*", lambda m: m[0][m[0].find(" but ") + 1:] if UNSURE_DETAIL.match(m[0]) and " but " in m[0] else " ", text, flags=re.I)
        if offers(text) or facts(said, item.get("to", "")).get("equipment") and not re.search(r"\bnot sure\b", UNSURE_DETAIL.sub(" ", said), re.I):
            text += "\nyes"  # machines to sell are a yes, even without the word. They are never a yes to buyers named to them
    if seller and not naming and HALF_SOLD.search(text):
        text += "\nyes"
    sent_on = re.sub(r"\b(?:please )?(?:send|direct|forward|address|e-?mail)\b[^.?\n@]{0,60}\bto (?=\S+@)", "contact ", text, flags=re.I)  # "please send this to ann@" is a pointer, not a yes
    if seller and not YES.search(SOFT.sub(" ", sent_on)) and (them := referral(sent_on, item, sender)):
        # The queue writes to the colleague; this only thanks the person who pointed there.
        out.update(topics=["referral"], referred=them, note=f"They pointed to {them}. A first email to that person comes with the next daily run, for you to send.",
                   answer=f"Hello,\n\nThank you for pointing me to the right person. I'll write to them directly.\n\n{NAME}\n{ADDRESS}")
        return out
    if WRONG.search(text) and not others:
        out["topics"] = ["wrong person"]
        out["answer"] = f"Hello,\n\nThank you for telling me. Could you point me to the person or department that handles this? If you'd rather not, that's fine too.\n\n{NAME}\n{ADDRESS}"
        return out
    live = offers(text) or bool(HALF_SOLD.search(text))
    named = (item.get("buyer_names") or {}) if naming else {}
    choices = buyer_choices(text, named) if named else {}
    if choices:
        out["buyer_choices"] = choices
    for topic, pattern, words in SELLER if seller else PARTNER if partner else BUYER:
        if re.search(pattern, text, re.I):
            if topic == "undecided" or topic in ("site terms", "on purchase", "wants", "seller first") and PAYS.search(text):
                continue  # already answered above, or answered with the fee terms below
            if choices and topic == "forwarded":
                continue  # "don't share it with that one" is about a buyer
            if live and topic in ("handled", "not closing", "no fee", "forwarded", "staff not told") or topic in ("no fee", "public", "known", "forwarded") and not seller and re.search(r"\d\s?%|\$\s?\d|\bpercent\b", text):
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
    closed = bool(CLOSED & set(out["topics"]))
    when = later_on(body, today or dt.date.today()) if not closed and WAIT.search(text) else None
    if when:
        out["topics"].append("later")
        out["later_until"] = str(when)
        parts.append(f"That's fine, there is no rush on my side. I'll check back with you around {when:%B} {when.day}. If anything changes before then, just reply here.")
    if naming and not closed:
        gone = [named[b] for b, say in choices.items() if say == "no"]
        doubt = [named[b] for b, say in choices.items() if say == "unclear"]
        if doubt:
            out["note"] = f"Read this one: it isn't clear whether they accept {', '.join(doubt)}. " + (f"They ruled out {', '.join(gone)}. " if gone else "") + "Those introductions are held even if you press Seller said yes."
        elif gone and len(gone) == len(named):
            out["note"] = "They ruled out every buyer named, so nothing will be introduced."
        elif gone and not when and not parts and FINE.search(text):
            out["topics"].append("approved")
            out["note"] = f"They agree, but not to {', '.join(gone)}, which won't be introduced. Press Seller said yes for the rest."
            parts.append(f"Thank you. I'll leave out {' and '.join(gone)}, and pass on your equipment list and contact details to the rest. You'll hear from them directly.")
        elif gone:
            out["note"] = f"They ruled out {', '.join(gone)}, which won't be introduced. Check whether they agree to the rest."
        elif not when and not parts and re.search(r"\b(?:yes|ok(?:ay)?|sure|fine|go ahead|sounds good|happy with|approved?|please do)\b", text, re.I):
            out["topics"].append("approved")
            out["note"] = "They seem to agree to the buyers. Check, then press Seller said yes."
            parts.append("Thank you. I'll pass on your equipment list and contact details now, and you'll hear from them directly.")
    elif seller and not when and not closed and (parts or YES.search(SOFT.sub(" ", text))):
        if YES.search(SOFT.sub(" ", text)) and "in charge" not in out["topics"]:
            out["topics"].append("yes")
        if not WAITS & set(out["topics"]):
            parts.append(ask_for_rest(said, item.get("to", "")))
    elif re.search(NO_FEE, text, re.I) and not seller and not closed:
        out["note"] = "They say they pay no fee and also name a rate. Read it before you answer."
    elif (partner or kind.startswith("buyer")) and not closed and not when and (PAYS.search(stated_terms(text)) or PAYS.search(stated_terms(earlier)) and len(fee_gaps(earlier + "\n" + text)) < len(fee_gaps(earlier))):
        rest = fee_gaps(earlier + "\n" + text, questions=True, partner=partner)
        out["topics"].append("fee terms")
        if rest:
            out["note"] = "They state a fee but leave open " + ", ".join(fee_gaps(earlier + "\n" + text, partner=partner)) + ". The prepared answer asks for that. Wait for it before you press Terms confirmed in writing."
            parts.append("Thank you for the terms. So we both have them in writing, could you also confirm:\n\n" + "\n".join(f"{n}. {q}" for n, q in enumerate(rest, 1)))
        else:
            out["note"] = "They answered every question about the fee. If the terms suit you, press Terms confirmed in writing."
            parts.append("That covers everything I asked. I'll write to you when " + ("someone" if partner else "a seller") + " has agreed to be introduced.")
    if not parts and not naming and re.match(r"\W*(?:ok(?:ay)?|sounds good|sure|fine|great|perfect|works for (?:me|us)|will do|yes(?:,? we do)?)\W*(?:thanks|thank you)?\W*$", text, re.I):
        if seller:
            out["topics"].append("yes")
            parts.append(ask_for_rest(said, item.get("to", "")))
        elif kind.startswith("buyer") or partner:
            out["topics"].append("leads")
            parts.append("Thank you. Before I send anyone to you, could you answer the numbered questions in my first email? The fee, what it is calculated on, and when it is paid matter most, so we both have them in writing.")
    if not parts and not naming and not seller and re.search(r"\bwe (?:do |will |can |would )?pay (?:an? |our )?(?:finder|referral|commission|fee)|\byes\b[^.\n]{0,20}\bwe (?:do|pay)\b", text, re.I):
        out["topics"].append("pays")
        parts.append("Thank you, that's good to know. Before I send anyone to you, could you give me the usual rate or range, what it is calculated on, and when you pay it?")
    if others:
        out["note"] = f"They gave another contact: {others[0]}. Check who should get the answer."
    if not parts:
        if not seller and re.search(r"\d\s?%|percent|\$\s?\d", stated_terms(said)):
            out["note"] = "They seem to state a fee. If it covers what you asked, press Terms confirmed in writing."
        if not out["note"] and not seller and re.search(r"\bexclusiv|\bfirst (?:look|refusal|dibs|shot|crack)\b", text, re.I):
            out["note"] = "They want leads nobody else gets. That is your decision: it means one buyer per seller."
        if not out["note"] and re.search(r"(?:fill|complete|submit)\w*\b[^.?\n]{0,30}\b(?:form|application)\b", text, re.I):
            out["note"] = "They ask you to fill in a form, so this one is yours."
        if not out["note"] and partner and re.search(r"\b(?:sign up|register|apply|enrol\w*|join)\b", text, re.I):
            out["note"] = "They ask you to sign up. Read the fee, the payment date and how long a referral stays yours first, then do it yourself."
        if not out["note"] and re.search(r"\bi(?:'ll| will) (?:get back|respond|reply|check|be in touch|let you know)|let me check", text, re.I):
            out["note"] = "They will come back to you, so nothing needs answering yet."
        out["note"] = out["note"] or "Nothing prepared fits what they wrote."
        return out
    opening = "" if CLOSED & set(out["topics"]) or parts[0].startswith("Thank") else "Thank you for getting back to me.\n\n"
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
        if later := s.get("later_until") or "":
            if str(today) >= later:  # they named this time themselves
                out[key] = {"nudged": True, "answered_on": "", "later_until": "", "note": "They asked to be written to around now. This is the only reminder.",
                            "answer": f"Hello,\n\nYou suggested I check back around now. Is this a better time? If so, a short answer here is enough to go ahead. If not, no reply is needed and I'll close this on my side.\n\n{NAME}\n{ADDRESS}"}
            continue
        kind = (s.get("item") or {}).get("kind", "")
        if quiet < QUIET_DAYS or str(today) <= (s.get("away_until") or ""):
            continue
        ask = ("Is an introduction to used-machinery buyers still useful to you? If so, a rough equipment list and the right contact are all I need."
               if kind.startswith("plant") else "Is this still something you'd like to do? If so, a short answer to my last message is enough to go ahead.")
        if kind.startswith("introduction"):
            out[key] = {"nudged": True, "answered_on": "", "note": f"They have been quiet for {quiet} days. This is the only reminder.",
                        "answer": f"Hello,\n\nCould you tell me where the lead I introduced stands, and confirm that it is credited to me? One line is enough.\n\n{NAME}\n{ADDRESS}"}
            continue
        out[key] = {"nudged": True, "answered_on": "", "note": f"They have been quiet for {quiet} days. This is the only reminder.",
                    "answer": f"Hello,\n\n{ask} If not, no reply is needed and I'll close this on my side.\n\n{NAME}\n{ADDRESS}"}
    return out
