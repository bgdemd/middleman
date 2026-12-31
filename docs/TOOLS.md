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
| [warn-transformer](https://github.com/biglocalnews/warn-transformer) and its [published data](https://github.com/biglocalnews/warn-github-flow) | Closing notices from about 40 states in one clean file | 6 stars, but Stanford's Big Local News runs it and updates it daily to weekly | Apache-2.0 | Added. `notices` reads the published file, so nothing is installed. `notices --medical` lists hospitals and surgery centers for the medical lane; expect only a few a month. It misses recent notices from a few states. Michigan is read from its own site, because warn-scraper 1.2.182 stops at a new column there. Check North Dakota and New Mexico by hand. |
| [dateparser](https://github.com/scrapinghub/dateparser) | Reads dates in ordinary words | well known, by Zyte, star count not read | BSD-3-Clause | Added. Out-of-office replies saying "Monday" or "5 January" now hold the follow-up. Our own pattern missed both. |
| [tldextract](https://github.com/john-kurkowski/tldextract) | Finds the real domain in a web address | well known, star count not read | BSD-3-Clause | Not added. It only helps with endings like .co.uk, and the plants are in the US. |
| [gitleaks](https://github.com/gitleaks/gitleaks) | Finds passwords and keys in a repository | well known, star count not read | MIT | Added to the check that runs on every push. The program is pinned by checksum. |
| [pip-audit](https://github.com/pypa/pip-audit) | Known security holes in installed packages | by the Python Packaging Authority | Apache-2.0 | Run by hand before versions change. On 2026-12-31 it found one: Pillow 13.0.0, CVE-2026-137940, no fix out yet. It needs Pillow's ImageMath, which nothing here calls. |
| [edgartools](https://github.com/dgunning/edgartools) | Company filings, including plant closing costs (8-K item 2.05) | well known, star count not read | MIT | Not added yet. sec.gov isn't reachable from here. |
| [trafilatura](https://github.com/adbar/trafilatura), [extruct](https://github.com/scrapinghub/extruct) | Pull text and contact data out of raw web pages | well known, star count not read | Apache-2.0, BSD | Not added. Pages already arrive as clean text through Exa. |
| [phonenumbers](https://github.com/daviddrysdale/python-phonenumbers) | Phone number parsing | well known, star count not read | Apache-2.0 | Not added. The system never phones anyone. |
| [extract-emails](https://github.com/dmitriiweb/extract-emails) | Crawls sites for addresses | not read | not checked | Not added. It crawls sites directly, which this network doesn't allow. `contacts` does the job from search results. |
| [Tesseract](https://github.com/tesseract-ocr/tesseract) | Reads text off pictures | the standard open source OCR engine, star count not read | Apache-2.0 | Added. `read-list` now reads scanned PDFs and photos of an equipment list, with [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) drawing the pages. Every line must be checked, since digits can be misread. |
| [Hypothesis](https://github.com/HypothesisWorks/hypothesis) | Makes up odd input for tests | well known, star count not read | MPL-2.0 | Added to the tests only. It checks that no reply crashes the reply reader and that an opt-out always counts. |
| [OCRmyPDF](https://github.com/ocrmypdf/OCRmyPDF), [pytesseract](https://github.com/madmaze/pytesseract) | Wrappers around Tesseract | well known, star count not read | MPL-2.0, Apache-2.0 | Not added. Calling Tesseract directly takes a few lines and adds no packages. |
| [Ruff](https://github.com/astral-sh/ruff) | Finds mistakes in Python code | well known, star count not read | MIT | Added to the push check, for names that don't exist. It would have caught a crash in `known --city` that the tests missed. |
| [coverage.py](https://github.com/coveragepy/coveragepy) | Shows which code no test runs | well known, star count not read | Apache-2.0 | Used by hand, not installed for the daily run. It showed the commands themselves were mostly untested, so `tests/test_commands.py` now runs nearly all of them offline. |
| [CourtListener API](https://www.courtlistener.com/help/api/) | Federal court records, by the nonprofit Free Law Project | well known, star count not read | hosted service | Not added. Fetching a docket needs an account token and a paid court login, the site isn't reachable from here, and a bankrupt plant's machinery is normally sold under court supervision, where a finder's fee is hard to agree. |
| [EPA ECHO](https://echo.epa.gov/tools/web-services) | Public records of regulated plants | US government | public service | Not added. The site isn't reachable from here, and it says which plants exist, not which are closing. |
| [flufl.bounce](https://gitlab.com/flufl/flufl.bounce) | Finds the failed address in bounce emails, used by GNU Mailman | well known, star count not read | Apache-2.0 | Not installed, because it needs the raw email and Gmail gives us plain text. Its 117 real sample emails were run through our own reader instead. That found mail filters whose bounces were missed, and one delay notice read as an opt-out. Both are fixed. |
| [mail-parser-reply](https://github.com/alfonsrv/mail-parser-reply) and [Crisp's email-reply-parser](https://github.com/crisp-oss/email-reply-parser) | Cut quoted text out of replies, in many languages | not read | not checked | Not added. The parser we have covers English mail, and Crisp's is JavaScript. Crisp's repository also collects the sample emails of Discourse and [Mailgun's Talon](https://github.com/mailgun/talon), 140 in all. Run through our reader, they showed that a machine list typed as "-Haas mill", or anything under a drawn line, was dropped as a signature. Fixed in `replies.py`. |
| [Bandit](https://github.com/PyCQA/bandit) | Looks for security mistakes in Python code | well known, star count not read | Apache-2.0 | Run once by hand on 2026-12-31, not added. It gave three warnings, none real: a hash used only to shorten names, and two web addresses that are fixed in the code. Ruff's wider checks found nothing real either. |
| [GDELT](https://www.gdeltproject.org) | Index of the world's news, a new file every 15 minutes | well known in research | free for any use, credit and link required (given here and in `gdelt.py`) | Added in `gdelt.py`, as part of `leads`. No key and no search limit, and nothing we look for is sent out. It also finds closing hospitals for the medical lane. Headlines about new machinery were tried too, and none of the 70 read was useful. Two weeks of news gave 20 headlines after filtering, eight or so about American factories closing, one of them new to us with a named plant (Leggett & Platt, Leitchfield KY). |
| [gdelt-doc-api](https://github.com/alex9smith/gdelt-doc-api) and [GNews](https://github.com/ranahaani/GNews) | News search clients | not read | not checked | Not added. Both need sites that aren't reachable from here, and GDELT's own files give the same news. |
| [ReportLab](https://pypi.org/project/reportlab/) | Makes PDF files | long-standing, star count not read | BSD | Added. `invoice` and `agreement` take `--pdf FILE`, so a buyer gets a proper document. The words are the same as the text. |
| [fpdf2](https://github.com/py-pdf/fpdf2), [WeasyPrint](https://github.com/Kozea/WeasyPrint) | Make PDF files | well known, star count not read | LGPL-3.0, BSD | Not added. ReportLab does the job with a freer licence than fpdf2 and fewer packages than WeasyPrint. |
| [Inbox Zero](https://github.com/elie222/inbox-zero) | Sorts and drafts email with AI | about 13k stars | listed as unlicensed | Not added. It needs its own server and database, and `inbox` and `answers.py` already do this for deal mail. |
| Auction scrapers on Apify (IronPlanet, GovPlanet, Surplex, NetBid) | Used machinery lots and bids | hosted, paid by use | service | Not added. They cost money, and mostly cover construction, military and European lots rather than US factory machines. |
| [pillow-heif](https://github.com/bigcat88/pillow_heif) | Opens iPhone photos | star count not read | BSD-3-Clause | Added. `read-list` reads .heic photos, and turns photos taken sideways the right way up first. |
| [zizmor](https://github.com/zizmorcore/zizmor) | Security check for GitHub workflows | star count not read | MIT | Run by hand on 2026-12-31: no findings. Run it again when the workflow changes. |
| [Crawl4AI](https://github.com/unclecode/crawl4ai), [Scrapling](https://github.com/D4Vinci/Scrapling) | Crawl web pages | well known, star count not read | Apache-2.0, BSD-3-Clause | Not added. Both visit sites directly, which this network allows for only a few. Exa already returns the page text. |
| [Splink](https://github.com/moj-analytical-services/splink), [dedupe](https://github.com/dedupeio/dedupe) | Match the same company across lists | well known, star count not read | MIT | Not added. Built for large tables. RapidFuzz and `names.py` cover a few hundred companies. |
| [markdownify-mcp](https://github.com/zcaceres/markdownify-mcp), [WebReaper](https://github.com/alex-on-ai/WebReaper) | MCP servers that turn pages and files into text | about 3k and 150 stars | MIT | Not added. MarkItDown and Exa already do both jobs. |
| Industry code finders ([naics](https://pypi.org/project/naics), [pyisic](https://pypi.org/project/pyisic/) and similar) | Industry codes for companies | small projects, not looked at closely | not checked | Not added. None found on 2026-12-31 that is popular and works from a company's name alone. The word lists in `notices.py` do the sorting. |

## Updating versions
Change the version in `requirements.txt`, install into a fresh environment, run the tests, then `pip-audit -r requirements.txt`. Read the package's release notes for anything the live run uses.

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
| Results by campaign | all | Finder desk, Results |
| A/B subject lines | all | Not built. Smartlead advises 200 sends before judging, which is weeks away at 10 to 25 a day. |
| Open and click tracking | all | Left out on purpose. It needs hidden images or rewritten links, which hurt delivery. |
| Several rotating inboxes | all | Left out. It exists to get around per-inbox limits and needs paid accounts. |
