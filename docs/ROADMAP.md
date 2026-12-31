# Roadmap

Top unfinished item first. One finished item per hourly run.

- [x] Automatic sending behind the page's switch, reply sorting, results by lane
- [x] Page reader and web search (Exa's hosted MCP), state closing list (warn-scraper)
- [x] Auction check for every queued plant (PMG Indiana, Borden and others were already being auctioned)
- [x] Auction check: remember each plant's last clean check for 7 days, so the free search limit is enough
- [x] More buyers: EZ Systems (30% of gross profit), IndiQuip (10%, food and packaging), KD Machinery and First Place Machinery (plastics), PanPac (printing, form only). Revelation refuses leads from public notices, so it is never contacted
- [x] Send window by the recipient's time zone, spread over the day
- [x] Whole company stops once anyone there answers
- [x] Reply reading with Zapier's parser, company matching with RapidFuzz (docs/TOOLS.md)
- [x] Prepared answers for the common replies, filled in with that deal's facts
- [x] Second follow-up: decided against. The first one promises "I won't write again", and that promise is kept
- [x] Results on Finder desk by lane and last 7 days
- [x] Out-of-office replies: read the return date and hold the follow-up until after it
- [x] Deal board on Finder desk: each company's stage and the next step, like a CRM pipeline
- [x] Weekly report: what was sent, what worked, what changes next week
- [x] Spam score for every email (SpamAssassin)
- [x] Watch buyers' fee pages for changed terms (all kinds of deal, 59 pages)
- [x] Fill in the buyer introduction automatically once a seller agrees: take the equipment list and contact from their reply
- [x] Warn when a buyer's rules exclude a deal (EZ Systems: publicly listed equipment; King Surplus: register before naming the company)
- [x] Deal value estimate from an equipment list (KD Machinery's published medians, 30 models), used only to put the likely best-paying buyer first
- [x] Prices for injection molding machines
- [ ] Prices for packaging and food lines: no good public source found on 2026-12-30
- [x] Prepared answers for partners in the other lanes
- [x] Keep a buyer's stated terms, word for word, and show them at the introduction
- [x] US holidays
- [ ] After the first 40 real emails: compare lanes and rewrite whatever gets no answers
- [x] Read equipment lists attached as Excel, Word, CSV or PDF (MarkItDown)
- [x] Mark deals that go quiet, with one prepared reminder
- [x] Full dress rehearsal: one made-up deal from first email to invoice, run as a single test
- [x] No kind of machinery depends on one buyer (`coverage`)
- [x] New lead type: plants replacing machinery
- [x] "Not yet" replies: remember the date they name and prepare one check-in then
- [x] Referrals: a first email to the colleague they name
- [x] `history`: everything on file about one company
- [x] Hold plants whose source hasn't been read for 45 days
- [x] Ask buyers how each introduction went, so a closed sale is never missed
- [x] Money: fee owed, due date from the buyer's own terms, overdue reminder, record per buyer (`money`)
- [x] Buyer scorecard in `money`: answer time, and why leads were passed on, in their words
- [x] A seller who already sent a list is asked only for what is missing
- [x] `deals`: open deals that are stuck, and why
- [x] Show `deals` warnings on Finder desk
- [x] A buyer who passed on similar machinery comes after the others, with its reason shown
- [x] One first email per email domain, across plants, brands and lanes
- [x] `duplicates` and `sources`
- [x] A kind of deal pauses by itself when its emails bounce or nobody answers
- [x] Get each lead's credit confirmed in writing, and warn before it runs out
- [x] Weekly report shows fees owed and stuck deals
- [x] Finder desk: show which kinds of deal are paused and why
- [x] The seller approves the buyers by name before any introduction
- [x] `buyers`: who fits a plant, and why others don't
- [x] Name and job title from the reply's signature
- [x] `plan`: the coming days' emails, and when new companies run out
- [x] `leads --similar`: other sites of owners on file, and makers of the same products
- [x] Weekly report shows why companies said no
- [x] `export`: everyone written to, as a CSV for another CRM
- [x] Contact finder and lead finder; found links stay listed until dealt with
- [x] Contact finder also covers plants with only a web form: four companies moved from by-hand to automatic
- [x] Tests on GitHub after every push
- [x] Read replies, bounces and unclear sends in one step (`inbox`), always before follow-ups
- [x] Fee and sale date on Finder desk
- [x] Rehearse three weeks in one test: sending hour by hour, replies, bounces, out-of-office, follow-ups (`tests/test_week.py`)
- [x] `turn` command: the hourly sending steps in order, refusing to skip one
- [x] Finder desk with 300 companies in progress: opens in under a tenth of a second, nothing cut off
- [x] Property listings are opened again before anyone is emailed (`listings`); it caught one already pending
- [x] Every address is confirmed on the page it came from, monthly (`inboxes`): 95 of 95 confirmed on 2026-12-30, across every kind of deal
- [x] Help-desk acknowledgements no longer count as answers, and more questions have prepared answers (who are you, is this a scam, can you visit, passed it on, we don't pay fees)
- [x] Finder desk writes the invoice once the fee is entered, and opens it as a Gmail draft

- [x] New kind of deal: closing hospitals and surgery centers. One buyer publishes 10% of what it pays, with no cap, and contacts the center itself
- [x] Specialist buyers for textile, woodworking and powder metal plants
- [x] Specialist buyers that pay finders for mining, aviation, generator, lab and computer equipment (asked first; leads are gathered once one says yes)
- [x] Sellers choose which buyers they meet, shown on Finder desk

## For the daily lead run

- [ ] Leads: Amy's Kitchen (Santa Rosa), Foster Farms (Fresno), Leprino (Lemoore), Danone (Chatsworth), Sealy (Trinity), Mars Petcare (Henderson), IAC (Cottondale), Insteel (Upper Sandusky), Stanley Black & Decker (Hampstead), Servatron (Spokane Valley), Rugged Liner (Owosso), Mullican (Ronceverte): find a published email or form
- [ ] Leads: the rest of plantclosing.report's free list and the 45-plant early-2027 list at ailayoffs.substack.com
