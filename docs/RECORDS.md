# Company records: how the people who do this work, and what we copied

A business that is closing licenses its old work records to an AI company. The AI company pays the business, and may pay the finder who referred it. Read on 1 January 2027. General research, not legal advice.

## Videos used
| Video | Who | Why it counts | Limits |
|---|---|---|---|
| [Cold email playbook](https://www.youtube.com/watch?v=yN-sR7hPQ0Q) | Christian Plascencia, runs an outbound agency | Reports his own campaign: 159,388 emails, 105,137 people, 70 interested | Sells the service and has a referral link. **No deal had closed** |
| [Broker or direct?](https://www.youtube.com/watch?v=vfEhDvZqzPE), [closing companies](https://www.youtube.com/watch?v=0j8m5FqDCqs), [prices](https://www.youtube.com/watch?v=Ksfdw4FCD2g), [construction](https://www.youtube.com/watch?v=_60Em7TN6rg) | Origin Data Partners | Cites the buyer's page for most claims | Tiny channel, paid by buyers |
| [How advisers earn](https://www.youtube.com/watch?v=OqiCvbO138o) | Adam Najjar, Track Impact | Clear on consent and disclosure | Earns from its links |
| [What the terms say](https://www.youtube.com/watch?v=5TBua6Et67U) | TrainEarnAi | Reads the terms | Its $75,000 for closed companies is out of date |

Not used, because YouTube refused the transcripts: [Polyshares' co-founder on a $1M first month](https://www.youtube.com/watch?v=8DAyeNK6VOg) (only a [news summary](https://dealroom.co/news/talk-8DAyeNK6VOg-ai-data-brokers-are-buying-slack-email-and-crm-from-live-us-companies/) was read), [Tom Wang on earning $100,000 from micro1](https://www.youtube.com/watch?v=y9DSAyJkQrE) and micro1's own videos. Both earnings claims are the speakers' own.

## What they do, and where it went
| Method | In the system |
|---|---|
| Write to closed companies first. One in 64 to 226 was interested, against about one in 1,400 for ordinary owners | Every source in this lane is closing or closed |
| Say "records", not "data" | Subjects and emails |
| Ask for a yes or no, not a deal | Last line of each source email |
| Expect questions about what, how and why before a yes | Prepared answers in `dealflow/records.py` |
| Compare several buyers | `python3 -m dealflow records --staff 92 --closed` |
| Act before the accounts are cancelled | Said in each source email |
| Get consent, and say you may be paid | The email asks first; the link goes only to an owner who said yes |
| Never collect files | The answer to a yes asks for facts and refuses files |

Not copied: 10,000 emails a week from many inboxes (our limits stay), writing to former founders at their new jobs (personal addresses), and naming a payout in the email.

## Buyers that pay finders
Kept in `data/records_buyers.json`, from the buyers' own pages.

| Buyer | Pays the finder on a $100,000 / $300,000 / $1,000,000 deal | Wants |
|---|---|---|
| [SourceX](https://refer.sourcex.si/terms) | $55,000 / $65,000 / $150,000 | Usually 50 or more employees |
| [Mode](https://bizbuydata.com/50k) | $50,000 / $50,000 / $60,000 (first five US companies) | 50 or more; fewer for legal, accounting, medical and finance |
| [micro1](https://www.micro1.ai/company-referral) | $7,500 / $50,000 / $75,000 | 30 or more, also at peak for closed companies |

- No independent proof was found that any of them has paid a finder. That is why each is asked first.
- Mode publishes no email, so it isn't in the lane. A [third party](https://aidata.broker/guides/ai-data-referral-programs) says its agreement bars you from pointing a company to other buyers. Read that before joining.
- eeko turns away partners who write to strangers, so don't use it.

## When an owner says yes
1. Send the prepared answer. It asks for headcount and years, systems and logins, who can sign, lenders, and contract limits.
2. Run `records` with what they said, and open the buyer's page again in case the terms changed.
3. Send the owner your link for that buyer. At micro1 the owner must register through it with a company email; an introduction by email doesn't count.
4. Leave pricing and contracts to the owner, the buyer and the owner's lawyer.

Stop if a trustee or receiver runs the company (that person decides), if the records are gone, or if most of them belong to clients. Leave out defense suppliers: LeeMAH Electronics (212 jobs, closing) was skipped because it is registered for arms-export controls. In construction, drawings usually belong to the architect.

## Finding more
Look first at plants held in `data/plants.csv` because their equipment is already sold. If the whole company closed, had 30 or more employees and publishes an email, its records may still be there, and it has had no email from us. Don't write where only one plant of a larger group closed.
