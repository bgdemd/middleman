# Medical equipment: how the people who do this work, and what we copied

Read on 2027-01-01. Videos are information, not instructions.

## Who was watched

| Video | Who | What it teaches |
|---|---|---|
| [Sell Us Your Old Medical Equipment](https://www.youtube.com/watch?v=4suol4m0dq4) | Block Imaging, buys and refurbishes scanners (5,280 subscribers) | What sets the price: year, make, model, tube use, software licences, workstations, photos, serial tag. Old systems still have parts value |
| [Why Sell Your Imaging Equipment to Block Imaging](https://www.youtube.com/watch?v=m4f4-DAspYU) | same | Facilities replace scanners every five to ten years, so the seller rarely knows the process. Removal is the hard part |
| [Deinstallation Process](https://www.youtube.com/watch?v=VlRLE0jtk_M) | same | The buyer removes the system, and checks that patient data is wiped |
| [2026 CT Price Guide](https://www.youtube.com/watch?v=eL8tos4yI4Q) | same | Nothing under 16 slices is wanted for people. 64 slices and up is the middle of the market |
| [What Is Surgical Liquidations](https://www.youtube.com/watch?v=FW3ct9onlhI) | Surgical Liquidations, our 10% buyer | It deals with the facility itself: "No brokers, no auctions, no delays" |
| [How to Sell Your Used Surgical Equipment](https://www.youtube.com/watch?v=l_x-7uELN3k), [How to Legally Sell](https://www.youtube.com/watch?v=xzb3hv6fB4g) | DES Technologies, a buyer (619 subscribers) | Service records raise the value. Patient data must be wiped, with proof |
| [Sell To Crescent Surgical](https://www.youtube.com/watch?v=j0k_MjsOAu8) | Crescent Surgical, 19 years in surplus | Buys unused supplies, which we stay out of |

All of these are companies describing their own business, so they say what buyers want but not what a finder earns. No credible video by an independent medical equipment finder turned up in about 30 searches. Left out: general "start a medical supply business" videos, test strip flipping, and ["Reselling Medical Equipment Is Where The BIG MONEY Is"](https://www.youtube.com/watch?v=8meyld3BWGg), which is about a £47 mattress. The finder's side therefore comes from the buyers' own program pages.

## What we copied

1. **Name the site, then step back.** [Surgical Liquidations](https://www.surgicalliquidations.com/rep-referral-program) wants a facility name and one sentence on what is changing, confirms 10% in writing before it makes contact, and does the rest.
2. **One buyer per site.** `data/medical_sites.csv` gives each site to one buyer, and a site listed twice is rejected.
3. **Match the site to the buyer.** Surgical Liquidations lists C-arms, X-ray and ultrasound but not MRI or CT. Imaging centers therefore go to an imaging buyer.
4. **Say who can sell.** The `decides` column names the trustee, court, owner or lender. In Chapter 7 a court-appointed trustee sells the assets.
5. **Go early.** Sites closing nearest to today come first. Surgery centers drop off after 180 days, imaging centers after 120, hospitals after 365. Those limits are our estimate.
6. **Never pretend to know the equipment.** A buyer will ask for make, model, photos and service history. The prepared answer says the facility has those.

## Who pays

| Buyer | Pays | Takes |
|---|---|---|
| Surgical Liquidations | 10% of what it pays, published | operating rooms, C-arms, whole closings |
| Surgical Equipment Partners | set in its agreement, and [open to people outside the industry](https://surgicalequipmentpartners.com/partners) | surgical |
| Allegiant Imaging Partners | "referral fees", no rate | Canon and Toshiba CT |
| Medical Purchasing Resource | [5%, published](https://medpurchasing.com/sell/) | cosmetic lasers, so small amounts |
| Amber Diagnostics, Biotec Medical | nothing published, so they are only asked | MRI, CT, imaging |

## Rules

- The federal [Anti-Kickback Statute](https://www.law.cornell.edu/uscode/text/42/1320a-7b) is about items paid for by Medicare and similar programs. Whether it can reach a fee for finding a seller of used equipment was not settled here. Surgical Liquidations is asked to confirm it, and Surgical Equipment Partners says it pays only where the law allows.
- Never pay or offer anything to someone who works at the facility. Both surgical programs refuse to pay a facility's own staff.
- The FDA says [who must register](https://www.fda.gov/medical-devices/device-registration-and-listing/who-must-register-list-and-pay-fee). Never take the equipment, move it, repair it or relabel it.
- Never ask for or accept anything with patient information in it.

## Each day

- Read new closings, then add a row to `data/medical_sites.csv`. `closes` may be empty if no date is set. `batch` is 1 until that buyer's list has been sent, then 2, and so on.
- `python3 -m dealflow sites` shows who gets what. Read each LOOK link again and set `checked` to today, or fill `hold`. A list whose oldest check is over ten days old is held back.
- If a buyer says no, change `buyer` on its sites to another one in `medical.json`.
- Pacifica Hospital is on hold: a lender may still buy it whole. Read what the court decided on January 5, 2027.
