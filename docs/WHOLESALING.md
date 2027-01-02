# Real estate wholesaling: how it runs here, and where each rule comes from

Read on 1 January 2027. Not legal advice. Law pages were read through a summarizing tool, so a Texas or Arizona lawyer must check the wording before the first contract.

## The honest state of it
No evidence was found that a new, unfunded wholesaler who only emails makes money at this. Every working method found leans on phone calls, cash or both. Treat it as a small test, and review it after 100 emails to agents.

## The steps
1. **Buyer first.** Ask buyers three things: do they take assigned contracts on listed houses, where, and how they set a price. `draft-answer` and `inbox` read the reply, show what was answered and ask only for the rest. Agents in an area are written to only after a buyer there is marked agreed.
2. **Older listings only.** As-is houses for sale at least 21 days (`listed_on`).
3. **Ask the agent** if the owner would accept an assignable contract. The plan to assign for a fee is stated in the first email. It is a question, not an offer.
4. **Price it.** `python3 -m dealflow house FILE` gives the most to offer: repaired value times the buyer's own percentage, less repairs, fee and costs, and never above 75% of the asking price.
5. **Contract.** Written by a lawyer in that state. Brock signs it himself, after reading it.
6. **Offer the contract, not the house,** to that buyer. `house FILE` writes the email only when everything below is on file.
7. **Buyer's deposit goes to the title company,** never to us. No deposit three days before the cancel-by date: send the written cancellation.

## The file for `house`
    {"address": "", "state": "TX or AZ", "asking": 0, "repaired_value": 0, "repairs": 0, "buyer_percent": 70, "fee": 0, "costs": 0,
     "comps": ["address, sale date, price", "...", "..."], "problems": "",
     "contract_price": 0, "signed_on": "2027-01-31", "owner_told_on": "2027-01-30", "assignment_allowed": true, "marketing_allowed": true,
     "cancel_by": "2027-02-10", "deposit": 0, "loss_capped": true, "title_company": "", "buyer_deposit_on": ""}
Keep it outside the repository. Write only what a document shows.

## Where the rules come from
| Rule | Source | How far to trust it |
|---|---|---|
| Tell the owner and the buyer in writing that the contract is being assigned and that we don't hold title. Without it, Texas treats the sale of a contract as brokerage | [Occ. Code 1101.0045](https://codes.findlaw.com/tx/occupations-code/occ-sect-1101-0045/), [Prop. Code 5.0205](https://codes.findlaw.com/tx/property-code/prop-sect-5-0205/) | Law |
| Arizona: tell both before any binding agreement, or they can cancel. An owner who wasn't told keeps the deposit | [A.R.S. 44-5101](https://www.azleg.gov/ars/44/05101.htm) | Law |
| Arizona's 2026 bill to limit unlicensed wholesalers died | [BillTrack50](https://www.billtrack50.com/billdetail/1959382) | Tracker, not the legislature's own page |
| The contract needs its own assignment clause, and no standard Texas form covers it | [Lone Star Land Law](https://lonestarlandlaw.com/?p=1613) | Texas attorney |
| The standard Texas form doesn't limit the loss to the deposit | [TREC 20-19](https://www.trec.texas.gov/sites/default/files/pdf-forms/20-19_3.pdf) | Official form |
| The standard Arizona form wants proof of funds with a cash offer. Never send someone else's as ours | [AAR sample, November 2025](https://www.aaronline.com/sample-residential-resale-real-estate-purchase-contract-form-november-2025) | Official form, February 2026 version not fully read |
| Real deposit, a short inspection period, the owner's written permission to market the contract, and the profit stated | [Jerry Norton](https://www.youtube.com/watch?v=Tij28RaIMgg), contract walk-through, 2026 | Sells training and funding. He advises a lawyer too |
| Say you are assigning, and don't call yourself the buyer if you can't buy | [Jerry Norton](https://www.youtube.com/watch?v=t0d-5IC3GsM), 2026 | Same |
| At most 75% of a public asking price, not on day one, and come back after a price cut | [Flip With Rick](https://www.youtube.com/watch?v=COZMQiKm040), 2023 | Sells a community. He argues that listed houses are "brutally hard" to wholesale |
| Ask the buyer what it wants first, and pass on the true numbers | [Pace Morby](https://www.youtube.com/watch?v=7qDrcZXc9s4), 2025 | Sells a course. Results are his own claims |
| Repaired value times about 70%, less repairs | [BiggerPockets](https://biggerpockets.com/blog/70-percent-rule) | A guideline. We use the buyer's own number |
| Look up a buyer's past purchases in county records | [BiggerPockets forum](https://www.biggerpockets.com/forums/93/topics/786284-how-do-i-verify-buyers-for-wholesaling) | Practitioners |

The 21 days, three nearby sales and three-day alert are our choices, not proven numbers.

## Left out, and why
- Bird dogging (being paid for introducing a house someone else holds under contract). Pace Morby doesn't mention licences, and it looks like brokerage without one. Check with a lawyer first.
- Buying the house or a double closing: needs cash.
- Calls and callers: the rule here is email only.
- Hidden text to slip past Gmail, scaring agents into a discount, and calling unknown buyers "my partners": all seen in videos, all deceptive.
- Homeowners facing foreclosure. Arizona's attorney general [sued operators](https://www.azag.gov/press-release/attorney-general-mayes-sues-real-estate-operators-and-title-companies-defrauding) in 2025.

## Not read
YouTube stopped serving transcripts after a few videos. Most wanted: Arizona's real estate department (RSb0koH5a40), attorney William Bronchick (wbJzsbNhPdU), and Flip With Rick on cold email (X8e90qn6_qU).
