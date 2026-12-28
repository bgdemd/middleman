"""Finder's-fee agreement and invoice text. Drafts for a lawyer to check, not legal advice."""
import datetime as dt


def agreement(finder, buyer, state="Massachusetts", rate="the rate in Buyer's published finder's fee program", tail_months=12):
    return f"""FINDER'S FEE AGREEMENT (DRAFT: have a lawyer review before signing)

Finder: {finder}
Buyer: {buyer}

1. Role. Finder introduces Buyer to owners of used machinery ("Leads"). Finder is an independent contractor. Finder does not buy, take title to, hold, inspect or warrant machinery, does not conduct auctions, and does not hold anyone's money.
2. Credit. A Lead is credited to Finder when Finder names it to Buyer in writing, unless Buyer shows within 3 business days, with a dated record, that it was already in active talks with that owner.
3. Fee. If Buyer or an affiliate buys, brokers or auctions machinery from a credited Lead within {tail_months} months, Buyer pays Finder {rate}. This covers later deals with the same owner in that period.
4. Payment. Buyer pays within 30 days after its transaction closes and gives Finder the figures used to calculate the fee.
5. Non-circumvention. Buyer will not avoid the fee by dealing through another person or entity.
6. Disclosure. Finder may tell the owner that Buyer pays Finder a fee.
7. Confidentiality. Buyer uses Lead details only to evaluate and complete a transaction.
8. Exclusions. No fee is due on real estate, vehicles that need a dealer licence, securities, or the sale of a business.
9. Term. Either party may end this on 10 days' written notice. Sections 2 to 7 continue for Leads already named.
10. Law. {state} law governs. This is the whole agreement and changes must be in writing.

Finder: ____________________  Date: ________
Buyer:  ____________________  Date: ________
"""


def invoice(number, finder, buyer, lead, amount, basis, issued, days=30):
    if amount <= 0:
        raise ValueError("amount must be positive")
    due = issued + dt.timedelta(days=days)
    return f"""INVOICE {number}
Issued: {issued}    Due: {due}

From: {finder}
To:   {buyer}

Finder's fee for introduction: {lead}
Basis: {basis}

TOTAL DUE: ${amount:,.2f}
"""
