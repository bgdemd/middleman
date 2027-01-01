# Adding a lane to Finder desk

Finder desk is the one approval page. A lane is a kind of middleman deal (cars, B2B sales, and so on). Save one file; the equipment thread loads it. Don't write to the page's database or to this code.

Save to `/mnt/project-files/<your folder>/lane.json`, then message the equipment thread.

```json
{
  "lane": "cars",
  "name": "Cars",
  "items": [
    {
      "key": "acme-motors-terms",
      "channel": "email",
      "role": "payer",
      "title": "Acme Motors",
      "company": "Acme Motors",
      "to": "info@example.com",
      "phone": "",
      "subject": "Referral terms",
      "body": "Hello,\n\n...\n\n{{NAME}}\n{{ADDRESS}}\n\nThis is a business solicitation. If you would rather not hear from me, reply \"no thanks\" and I won't write again.",
      "source": "https://page-you-actually-read",
      "why": ["Publishes a $300 referral fee", "Accepts individuals"],
      "score": 80,
      "payout": "$5,000 on a $100,000 order (5%)",
      "low": false,
      "topic": "your referral program"
    }
  ]
}
```

- `key` stable for ever. Changing it makes a second first contact possible.
- `channel` `email`, or `form` (body is pasted into the form at `source`). Prefer email: forms cost the user time. Phone calls are not accepted; leave phone-only companies out.
- `payout` what one deal could pay the user and what that needs, in plain words. If the pay isn't published, start with "Unknown". Label estimates and assumptions.
- `low` true if one deal can't plausibly reach $5,000. It then sits in a closed section at the bottom and is never sent unless ticked.
- `hold` (optional) a reason to keep the item off the page.
- `seen_on` (optional, for listings) the day the listing was last open. After 10 days it is held until someone opens it again and updates this.
- `role` `payer` if they would pay Brock, `source` if they have the lead, goods or customer.
- `urgent` (optional) true for a buyer whose answer is needed within days, for example because a big site is about to close. It goes out with the first machinery buyers.
- `score` 0 to 100. Medical equipment, real estate wholesaling, company records and companies for investors get 100 more (`FIRST` in `dealflow/lanes.py`), so together with factory machinery they always come before the other kinds. `topic` finishes the sentence "I wrote on January 5 about ...".
- `after` (optional) the `key` of another item in your file. This item stays locked on the page until that one is marked agreed, then unlocks at once.
- Leave `[ADD ...]` in a body only where Brock must fill something in. The page blocks sending until it is gone.

The medical lane's lists of closing sites aren't written here. They are built from `data/medical_sites.csv` (see `docs/MEDICAL.md`), and a payer's optional `sites_key` names its list.

## Rejected automatically
Missing `{{NAME}}`, `{{ADDRESS}}`, "business solicitation" or "won't write again" (emails and forms). Press inboxes. "I have a buyer", "guarantee", false urgency, claiming a licence, "we will buy". Subjects over 90 characters.

## Yours to check
- You opened the source page. Emails and phones come from the company's own site: no guesses, no individuals' private details, no consumer inboxes.
- The message is true, says who pays Brock, and doesn't claim experience or clients Brock lacks.
- The site's terms allow the way you collected it.
- Licence risk: leave out anything where an unlicensed person can't be paid, and say so in your reply to Brock.

## Limits
Twenty emails per lane a day, 25 emails in total. One follow-up after 7 days. A "no" to one lane blocks that company in all lanes.
