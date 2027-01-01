# Tools considered

Star counts are from public trackers read on 2026-12-30.

| Tool | What it is | Popularity | Licence | Decision |
|---|---|---|---|---|
| [Agent Reach](https://github.com/Panniantong/agent-reach) | Web reading and search for agents | not recorded | MIT | Used. The approach behind `read` and `search`. Its logged-in channels are not used, because they can get accounts restricted. |
| [Exa MCP](https://exa.ai) | Hosted search and page reading | hosted service | service | Used without a key. Has an hourly limit. |
| [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) | Fuzzy text matching | 4.2k stars, about 147M downloads | MIT | Added. `known` finds a company under another spelling. |
| [email-reply-parser](https://github.com/zapier/email-reply-parser) | Cuts quoted text out of replies | 528 stars, by Zapier | MIT | Added. It handled wrapped "wrote:" lines and inline answers that our own code misread. |
| [warn-scraper](https://github.com/biglocalnews/warn-scraper) | State closing notices | 45 stars, Stanford's Big Local News | Apache-2.0 | Used for Wisconsin. Michigan's reader fails and Ohio's site isn't reachable from here. |
| [Apache SpamAssassin](https://spamassassin.apache.org) | Spam scoring | the standard open source spam filter, Ubuntu package | Apache-2.0 | Added. `spam` scores every queued email on this machine. Nothing is sent out. |
| [changedetection.io](https://github.com/dgtlmoon/changedetection.io) | Watches web pages for changes | well known, star count not read | Apache-2.0 | Idea only. It needs a server running all day. `terms` does the one job needed here: it watches buyers' fee pages. |
| [Twenty](https://github.com/twentyhq/twenty) | CRM with an API and MCP server | well known, star count not read | AGPL-3.0 and others | Not added. Finder desk already holds the deal stages, and Twenty needs its own server. |
| [KD Machinery price guide](https://www.kdmachinery.com/price-guide/) | Median sale prices for 30 machine models | from its own completed sales | facts, credited | Added as `data/prices.csv`. Used only to choose which buyer to ask first. |
| [Open Factory auction index](https://open-factory.com/articles/used-cnc-auction-index/) | How fast used CNC machines lose value, from 144 auction lots | not recorded | CC BY 4.0, credited | Added. Its yearly rate marks down older machines in `value.py`. |
| [MarkItDown](https://github.com/microsoft/markitdown) | Reads Excel, Word, CSV and PDF files | about 202k stars, by Microsoft | MIT | Added. `read-list` turns a seller's attached equipment list into lines. Runs in a separate process with limits. |
| [Docling](https://github.com/docling-project/docling) | Same job, with AI models | well known, count not read | MIT | Not added. Much heavier than one equipment list needs. |
| [holidays](https://github.com/vacanza/holidays) | Public holidays by country | not read | MIT | Added. No email goes out on US federal holidays. |
| [Meadoworks value guide](https://www.meadoworks.com/resources/used-injection-molding-machine-value-guide) | Price ranges for used injection molding machines | dealer and appraiser | facts, credited | Added. The low end of each size range is used in `value.py`. |
| [Hammer History](https://hammerhistory.com/packaging-filling) | Auction prices for packaging and food machines | not read | not stated | Not added. Mostly small European items such as labelers and strappers, so it would mislead for a whole plant. |
| [textstat](https://github.com/textstat/textstat) | Readability scores | 1.4k stars | MIT | Not added. The emails are fixed templates, so a score changes nothing day to day. |
| [email-validator](https://github.com/JoshData/python-email-validator) | Checks that an address can get mail | not recorded | Unlicense | Not added. Its useful part needs DNS, which isn't reachable here, and it then calls every address bad. |
| [listmonk](https://github.com/knadh/listmonk) | Newsletter sender | 24.9k stars | AGPL-3.0 | Not added. Needs its own server and mail account, and is built for lists that signed up. |
| [Mautic](https://github.com/mautic/mautic) | Marketing automation | 11.3k stars | GPL | Not added. Same reason. |
| [OpenOutreach](https://github.com/eracle/OpenOutreach) | Finds and emails people | not recorded | Apache-2.0 | Workflow only. Its lead data is paid. |

# Products studied

| Feature | Seen in | Here |
|---|---|---|
| Business hours in the recipient's time zone | [Smartlead](https://www.smartlead.ai/faq/scheduling-and-sending-windows), [Instantly](https://help.instantly.ai/en/articles/6222396-campaign-options) | `zones.py` |
| Spread the daily quota over the day | Smartlead | `zones.share` |
| Stop on reply, and stop for the whole company | Instantly | `outbox.talking` |
| Limit emails per company per day | Instantly | one a day per domain |
| Slow start, stop on bounces | Instantly | `outbox` |
| Sort replies, person approves when unsure | [Instantly](https://help.instantly.ai/articles/11774076-ai-reply-agent) | `replies.py` |
| Watch for a signal, then write | [Clay](https://university.clay.com/docs/signals) | closing notices |
| Prepared answers a person approves | Instantly, Smartlead | `answers.py`, Send answer on Finder desk |
| Spam check before sending | Instantly, Smartlead | `spam.py` |
| Mark deals that go quiet | [Pipedrive](https://support.pipedrive.com/en/article/the-rotting-feature) | days without a step on Finder desk, one prepared reminder (`nudge`) |
| Contact waterfall: try sources in turn | Clay, Apollo | `contacts.py`, public pages only |
| "Not now" replies paused until the date they name | [Reply.io](https://how.reply.io/learn/reply-classification) | `later_on`, `nudge` |
| A referral becomes a new contact | Reply.io, [Smartlead's "Wrong Person"](https://helpcenter.smartlead.ai/en/articles/51-how-to-create-and-use-lead-categories-in-smartlead) | `referred`, queued as its own email |
| One page per company with every contact | HubSpot, Pipedrive | `history` |
| Old data refreshed before use | [Apollo](https://www.apollo.io/product/enrichment-job-change-alerts) | 45-day hold in `queue.py` |
| Track what became of each introduction | [Axial](https://guide.axial.net/articles/how-do-i-market-a-deal-on-axial/) | `status_check`, 21, 45 and 90 days |
| Expected and overdue fees | [Pipedrive forecast](https://support.pipedrive.com/en/article/probability-in-pipedrive), commission trackers | `money`. No win percentages: there is no history to base them on yet |
| Warnings on open deals: no activity, stalled, too few contacts | [Gong](https://help.gong.io/docs/understanding-ai-deal-monitor) | `deals` |
| Listing details that attract buyers: year, maker, model, condition | [Machinio](https://www.machinio.com/blog/optimizing-your-listings-the-basics) | `missing`: asks the seller only for what is left |
| Duplicate records | [HubSpot](https://knowledge.hubspot.com/records/manage-duplicate-records) | `duplicates` |
| Results by where a lead came from | HubSpot and other CRMs | `sources` |
| Lead registered, confirmed, and followed until it closes | [Allbound](https://allbound.com/features/deal-registration), PartnerStack | `credit_check`, credit end dates in `deals` |
| Failing campaigns stop by themselves | Instantly, Smartlead | `paused`, `resume` |
| The seller approves each buyer before details are shared | [Axial](https://guide.axial.net/articles/how-do-i-market-a-deal-on-axial/) | `names-` emails |
| Why a buyer does or doesn't match | Axial | `buyers` |
| Contact details read from email signatures | [HubSpot](https://knowledge.hubspot.com/connected-email/automatically-populate-contact-properties-with-hubspot-ai) | `signature` |
| Preview of upcoming sends, and a warning when a campaign runs out of leads | [Instantly](https://help.instantly.ai/en/articles/6222396-campaign-options), Smartlead | `plan`, weekly report |
| Export to another CRM | HubSpot, Pipedrive | `export` |
| Lookalike companies | [Clay](https://university.clay.com/lessons/find-company-lookalikes-clay-101), [Apollo](https://knowledge.apollo.io/hc/en-us/articles/38277053309965-Lookalikes-Overview) | `leads --similar` |
| Reasons deals were lost | HubSpot | weekly report |
| Alerts when a company's news changes | [Owler](https://www.owler.com), Crunchbase | `news` |
| Buyer mandates decide who sees a deal first | Axial | `wants.py` |
| Requested documents tracked until they are sent | deal rooms such as DealRoom | `papers`, chased by `deals` |
| Dead address replaced by a working one | [Apollo](https://www.apollo.io/product/enrichment-job-change-alerts), Clay | `bounce`, `contacts` |
| Tasks and dates coming up | HubSpot, Pipedrive | `agenda`, weekly report |
| How long answers take | HubSpot, Smartlead | weekly report, from 10 answers on |
| Terms checked for gaps before a deal goes on | contract tools such as Ironclad | `fee_gaps` |
| Full email timeline on each record | HubSpot, Pipedrive | `log`, `history` |
| Audit trail of a registered deal | Allbound, PartnerStack | `proof` |
| Funnel: how many deals reach each stage | HubSpot, Pipedrive | weekly report |
| Pickup deadline on a listing | auction sites and marketplaces | `out_by` |
| Lead scores learned from past results | HubSpot, Apollo | `score`, `sources` |
| Snoozed records come back | HubSpot, Pipedrive | LOOK AGAIN in `news` |
| Wanted ads matched with sellers | [EquipNet](https://www.equipnet.com/wanted_equipment/), [Loeb](https://loebequipment.com/equipment-wanted/) | `wanted` |
| One seller split between specialist buyers | marketplaces | `kinds_listed` |
| Follow-ups differ by who is waiting | [Pipedrive](https://support.pipedrive.com/en/article/the-rotting-feature), Instantly | `buyer_follow_up`, `names_reminder` |
| Buyers the seller already knows are excluded | Axial, M&A deal platforms | `seller.talking_to` |
| Liens, leases and photos disclosed with the listing | EquipNet, auction sites | `seller.claims`, `seller.photos` |
| Both sides report on a deal, and differences are flagged | partner portals such as Allbound, marketplaces | `asked-` and `claim-` items |
| Limits on how often one contact is written to | [HubSpot](https://www.hubspot.com), Salesloft | `NAMES_ROUNDS`, `CHECK_IN_DAYS` in `queue.py` |
| No new leads to a partner who doesn't confirm the old ones | partner portals | `UNCONFIRMED` in `queue.py` |
| Results by step: first email against follow-up | [Instantly](https://instantly.ai), Smartlead | `replies.steps`, weekly report |
| AI writes the answer, within set facts and rules | [Instantly](https://help.instantly.ai/articles/11774076-ai-reply-agent) | `write-answer`, sent by the person |
| A short list of the best matched buyers, not all of them | [Axial](https://guide.axial.net/articles/how-do-i-market-a-deal-on-axial/) | `value.best_first`, `NAMES_MAX` in `queue.py` |
| A lead moves on when a partner doesn't act on it | lead routing in [HubSpot](https://www.hubspot.com), partner portals | `SILENT_DAYS`, `LEADS_A_DAY` in `queue.py` |
| Best time to reach out, and a warning before it passes | timing signals in [Clay](https://university.clay.com/docs/signals), Grata | `plan.slipping` |
| Partners recruited all the time, not only leads | PartnerStack | `scout` |
| Results by campaign | all | Finder desk, Results |
| A/B subject lines | all | Not built. Smartlead advises 200 sends before judging, which is weeks away at 10 to 25 a day. |
| Open and click tracking | all | Left out on purpose. It needs hidden images or rewritten links, which hurt delivery. |
| Several rotating inboxes | all | Left out. It exists to get around per-inbox limits and needs paid accounts. |
