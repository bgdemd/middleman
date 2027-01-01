# What experienced middlemen do, and what we took from them

Read on 2026-12-31 and 2027-01-01. Each speaker's own claims are marked as claims. Nothing here is legal advice.

## Built in
| What they do | Who | What changed here |
|---|---|---|
| Write short. Most replies came at 100 words or fewer, and pitching cut replies by up to 57% | [Gong](https://www.gong.io/resources/labs/does-cold-email-even-work-any-more-heres-what-the-data-says/), over 28 million cold emails | First emails to plants, machinery buyers, business brokers and investors are at most 125 words. Ours must also say who pays whom, so the limit is a little above 100 |
| Ask for one easy thing. Low-stakes requests got answers, and most emails that worked were under 70 words | [A business searcher](https://searchfunder.com/post/2025-in-review-what-82000-emails-taught-us-about-off-market-search), 82,035 emails, 3.87% answered | At most three questions. What is left open in a payer's answer is asked in the next email, which `fee_gaps` already writes |
| No question mark in the subject. Naming the owner's town did best: 6.4% answered against 4.7% | [The same author](https://searchfunder.com/post/the-best-lever-in-outreach-is-already-sitting-in-your-list), 86,625 owners | Plant subjects already name the town. The buyer subject lost its question mark |
| No finance jargon | The same author | `wording` lists it |
| Ask the buyer what it wants before looking | [Pace Morby](https://www.youtube.com/watch?v=7qDrcZXc9s4), [Suhit Amin](https://www.youtube.com/watch?v=9HG3AhWVpbg) | Kept as one of the three questions to every buyer and investor |

`python3 -m dealflow wording` checks every first email in every kind of deal. Run it after changing any wording. These studies cover other senders and other offers, so our own results decide after the first 40 emails.

## Already here
- Agree the fee, how long it lasts and when it is paid in writing first ([Philip VanDusen](https://www.youtube.com/watch?v=S88odDjDzbk)). He also asks the client how it went, because the payer may not say. `seller_check` does that.
- Skip anyone who is already represented, so you aren't a middleman to a middleman (Suhit Amin). Plants with an auctioneer are held.
- Only introduce, and take no part in price, documents or money. [Laura Anthony](https://www.youtube.com/watch?v=BDPrF0atvrI), a securities attorney, says courts disagree on what counts as brokering a sale of shares, and advises the careful side.

## Left out, and why
- Following up again and again (Suhit Amin). Our first email promises one reminder, and that promise is kept.
- Phone calls first ([Noah Graff](https://www.youtube.com/watch?v=iWWX9b-5x3E), used-machine dealer). The rule here is email only. He says calls work better, so this has a cost.
- Letters before email, which [one buyer of two companies](https://searchfunder.com/post/thought-piece-proprietary-sourcing-methods-that-delivered-2-acquisitions) used. They cost money and time per letter. Worth a test for company owners if email gets no answers.
- Being paid for introducing a property sale without holding the contract (Pace Morby's "bird dog"). He doesn't mention licences, and a state may require one.

## How far to trust these
Strongest: Gong's numbers, though Gong sells sales software. Noah Graff sells machines for a living. Weaker: Pace Morby and Suhit Amin sell courses, and their income figures are their own claims. The searcher's page doesn't name its author, and two of its figures don't agree, so only the plain counts are used.

YouTube refused further transcript downloads after 17, so the picks still to read are listed in the project folder `video-methods/`.
