# Finder's-fee pipeline

## Setup
Nothing to install: copy this folder, then run the commands below. The approval page is Finder desk, which needs the Gmail connector. To run a second copy, publish `page/index.html` as an artifact and declare `db` and `mcp` (Gmail: `send_message`, `search_threads`).

## What it does
Finds US factories that are closing, pairs them with machinery buyers that publicly say they pay finders, and prepares every email for one approval. The finder never buys, holds or auctions anything.

    python3 -m dealflow run                  # rebuild the queue into out/; needs data/state.json, or --first-run
    python3 -m dealflow import-state FILE    # what the person has done, from the page
    python3 -m dealflow sync FILE            # page writes needed after a run
    python3 -m dealflow fee 250000           # King Surplus published schedule
    python3 -m dealflow agreement "Me" "Buyer Inc"
    python3 -m dealflow invoice 001 "Me" "Buyer Inc" "Plant X" 11000 "5%/4% of $250,000"
    python3 -m pytest -q

Standard library only (pytest for tests). Python 3.10+.

- `data/plants.csv` closing plants, each with a source link. `data/payers.csv` buyers. `data/payer_rules.json` region, exclusivity and fee schedule. `data/suppressed.txt` (optional) one address, domain or phone number a line.
- `data/lanes/*.json` finished drafts for other kinds of deal, in the format of `docs/LANES.md`. These copies carry edits (payout, order, locks), so merge a thread's newer `lane.json` by key and never copy it over them.
- `data/state.json` what the person has done, exported from the approval page. The engine only reads it.
- `page/index.html` the approval page. It uses an artifact database (`queue`, `state`, `meta/board`, `settings/me`) and the viewer's Gmail connector.

## Daily job
1. Search for new closing plants and contacts. Append only rows read on a source page. Never guess an email. Before a plant goes on the page, search its name and city with "equipment auction"; if a sale is announced, put that in the `hold` column. Skip companies already in a lane file (Clemens Construction, Healy Long & Jevin, Empire Merchants North): one company gets one first email. Aim for big jobs: whole-plant closings, 100 or more employees, heavy machinery. A deal should be able to reach $5,000, which at King Surplus rates means $100,000 paid to the seller. Find an email first, then a web form (`form_url`, https). A plant that can only be phoned is parked. Good lists to scan: storeclosurewatch.com (weekly roundups, food plants), shopexits.com/closures and /auctions, Plant Services "Factory Fallout". They point to closings; read the original notice before adding a row.
2. `python3 -m pytest -q` if code changed. Then, right before the run, export the page's `state` collection to a file (all rows: follow the cursor, 100 a page unless you ask for more) and `python3 -m dealflow import-state FILE` (`--empty` only if the page really has no state).
   `python3 -m dealflow run`. Exit code 1 means some rows were rejected: the queue is still good, but fix the rows it names.
3. Export the `queue` collection to a file, run `python3 -m dealflow sync FILE` (`--empty` if the page has none; at most 50 writes a call), apply the writes it prints, then write `out/board.json` to `meta/board`. Never write to `state` or `settings`.

## Rules built in
Real name, postal address, solicitation notice and opt-out in every email. Opt-outs are permanent and cover the whole company. No phone calls, ever. Twenty emails per lane a day, 25 in total, and five factory web forms. Items marked `low` (can't reach $5,000) go last and are not sent unless ticked. One follow-up. Buyers never see a plant's name until the seller agrees and the buyer confirms terms. No press inboxes. Text that claims a buyer, promises a result or fakes urgency is blocked.

Buyer tiers in `payers.csv`: `fee_published` pays a published fee. `ask` buys machinery outright but publishes no fee, so it only gets a question, and gets leads only after its item is marked agreed. `buyer_only` is on file and never contacted.

## Not established
Whether every state treats a one-off finder of machinery as unlicensed. Buyers marked with no published amount pay only what they agree in writing.
