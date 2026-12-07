# Daily AI & Tech Brief — free personal automation

## What you are getting
Python source + GitHub Actions workflow + Gemini agent system prompt + tests.
Runs at **02:30 UTC / 08:00 Asia/Kolkata**, fetches a rolling 24 hours of published
news, and sends up to three WhatsApp messages. This means yesterday 08:00 to today
08:00 if the job starts on time, not yesterday's midnight-to-midnight calendar day.

**Honest limitation:** no solution here guarantees exactly 08:00 delivery, permanent
free-tier availability, or guaranteed WhatsApp delivery. GitHub can delay/drop cron
runs. CallMeBot's official signup page currently says its bot is full (checked
7 Dec 2026). If you already have a working CallMeBot key, use it. Otherwise use
Telegram until slots reopen. Telegram is an explicit fallback, not fulfillment of
the WhatsApp-only requirement. No API keys were supplied, so real Gemini generation
and phone delivery have not been tested in your account. This package is not deployed.

## Architecture

```mermaid
flowchart TD
    A[08:00 IST GitHub schedule] --> B[RSS and public API collectors]
    B --> C[24-hour filter and URL dedupe]
    C --> D[Gemini editorial AI agent]
    H[Committed insight history] --> D
    D --> E[Validate source IDs and render]
    E --> W[CallMeBot WhatsApp]
    W -->|Detected failure| T[Telegram fallback]
    W --> J[Save delivery journal]
    T --> J
    J --> H
```

The explicit `GeminiEditorialAgent` step selects, ranks, semantically deduplicates,
summarizes, and writes the editorial text. Python validates IDs and applies the
WhatsApp layout, preserving original links and repository statistics. This is a
bounded agent step with supplied evidence, not an autonomous browsing loop.

## Why GitHub Actions
No always-on laptop/server or card needed. Choose a **public repository on standard
Ubuntu runners** for free compute. n8n Cloud is not a permanent free hosting solution;
self-hosted n8n needs an always-on machine. Nothing is installed on your WhatsApp
account and no WhatsApp Web session is automated.

Your repository will expose code, selected public-news digest text, and insight
history. Secrets remain GitHub secrets. Do not include personal news preferences or
other sensitive content in the committed state. Use a private repository only after
checking your account's current included compute allowance; this setup does not
rely on an old hardcoded private-repository minutes allowance.

## Services and free limits

| Service | Free limit / restriction | This project uses |
|---|---|---|
| GitHub Actions | Standard hosted runners in PUBLIC repos are free; larger runners are billed. Usage/abuse limits still apply. Public schedules may disable after 60 days without repository activity. | One <=15-minute Ubuntu job/day; no artifacts/cache storage; normal daily state commits |
| Gemini Developer API / AI Studio | `gemini-3.1-flash-lite` Standard has free input/output. RPM/TPM/RPD vary by model/project: view your actual quotas in AI Studio. No single universal numeric allowance is promised. Free-tier data may improve Google products. | Normally one request/day, at most two attempts, 60 seconds apart; max 65 source items and 10 repos; max 6,500 output tokens |
| CallMeBot | Free personal text messages to yourself. No guaranteed numeric daily quota or SLA published on setup page; new registration currently full. | Normally 2–3 messages/day, 4 seconds apart |
| Telegram Bot API | Free standard messaging; avoid >1 message/sec in one chat, ~30/sec bulk; text max 4,096 chars. No paid broadcasts used. | Up to three fallback messages, four seconds apart |
| GitHub REST | Unauthenticated 60/hour; authenticated user commonly 5,000/hour; Actions GITHUB_TOKEN 1,000/hour/repo. Search: 10/min unauthenticated, 30/min authenticated. | Three release-list requests and at most one search per run, plus retries |
| GitHub Trending HTML | Public, no promised scraping quota/SLA; markup may change | One page/day, REST fallback |
| HN Algolia API | 10,000 requests/hour/IP | Two requests/day plus retries |
| Hugging Face Hub | Anonymous per five minutes: 500 API / 3,000 resolver / 100 page requests; subject to change | Models + papers API and blog RSS |
| Publisher RSS, arXiv RSS, Product Hunt RSS, Anthropic news HTML | Public reads, no uniform numerical allowance; publishers may block or remove endpoints | One read/source/day, up to three tries |
| Python + packages | Open-source; no metered service | Runs inside the free runner |

**Cost guardrails:** use an AI Studio Free-tier project with NO billing linked; do
not enable paid tier, paid grounding, or paid model fallbacks. The script never
changes billing. Set no payment method on GitHub and use public standard runners.
If a quota or eligibility check fails, the automation fails/alerts; it does not buy
capacity. Exact future prices cannot be guaranteed by code. Existing internet and
phone connectivity are assumed; this adds no service subscription charges.

## Delivery comparison

| Option | Advantage | Limitation / risk | Decision |
|---|---|---|---|
| Meta Cloud API test number | Official developer test environment | Test recipients/templates are restricted, temporary tokens expire, free-form replies need a 24-hour customer-service window. A daily outbound news digest cannot rely on you replying every day; templates outside the window need approval and production pricing applies. A test greeting is not an arbitrary daily digest template. | Not used |
| CallMeBot | Simple personal WhatsApp text API; no daily manual action after activation | Currently full for new registrations; no SLA or reliable end-device receipt. Third party sees phone/message. Service/sender can be blocked; recipient-account risk cannot be quantified or promised zero. Do not use for bulk/commercial messaging. | Primary if you have a working key |
| Telegram bot | Official bot API, no daily conversation window; free for this volume | Different app, not WhatsApp; user must start bot once | Automatic fallback on detected WhatsApp API failure |

CallMeBot success means **accepted/queued**, not verified delivery. If it silently
accepts then never delivers, the script cannot detect that and will not trigger
fallback. This is the unavoidable limit of this provider. It does not log into
your personal WhatsApp account; avoid WhatsApp Web bot libraries and session hacks.

## Setup (one-time manual setup, then automatic)

### 1. Create your repository
1. Unzip this package. Create a new **public** GitHub repository, e.g. `daily-ai-brief`.
2. Upload the contents of the `daily-ai-brief` folder to the repository root. Ensure
   `.github/workflows/daily.yml` is included (hidden folders can be missed).
3. Keep the workflow on the default branch, usually `main`.
4. Settings → Actions → General → Workflow permissions → **Read and write permissions**.
   If organization policies or branch protection block the daily state commit, use
   a separate personal repository where this bot may commit to the default branch.

### 2. Get a free Gemini API key
1. Visit https://aistudio.google.com/apikey and sign in.
2. Create/select a project on the **Free tier**, without attaching billing.
3. Create the key. Never paste it into code, chat, or a public repository.
4. Check https://aistudio.google.com/rate-limit and confirm the selected model has
   free quota. Default: `gemini-3.1-flash-lite`, verified as free in Standard pricing.
5. If unavailable in your project, select a model explicitly showing free input
   AND output at https://ai.google.dev/gemini-api/docs/pricing. Set repository
   variable `GEMINI_MODEL` to its exact model ID. `gemini-2.5-flash-lite` is another
   documented free option, subject to availability. Do not choose a paid model.

### 3. WhatsApp setup
1. Open https://www.callmebot.com/blog/free-api-whatsapp-messages/.
2. If it says full, there is no legitimate signup bypass. Configure Telegram below.
3. When available, save the **current number on that page**. Do not trust old tutorials.
4. Send exactly: `I allow callmebot to send me messages`.
5. Wait for its activation reply and API key. This is the one-time consent step.
6. Save your phone in international format, e.g. `+919876543210`, as a secret.

### 4. Telegram fallback (strongly recommended)
1. In Telegram open official `@BotFather`, send `/newbot`, follow its instructions.
2. Save the token, open your new bot, and press **Start** / send `/start`.
3. Locally, call `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates` and read
   `result[].message.chat.id` for YOUR message. Never share this token-bearing URL.
   You can use the Python snippet below to avoid putting it in browser history:

```python
import getpass, requests
k = getpass.getpass('Telegram bot token: ')
r = requests.get(f'https://api.telegram.org/bot{k}/getUpdates', timeout=20).json()
for u in r.get('result', []):
    m = u.get('message', {})
    if 'chat' in m:
        print(m['chat']['id'], m['chat'].get('first_name', ''))
```

### 5. Add GitHub secrets and variables
Settings → Secrets and variables → Actions → New repository secret:

| Secret | Required |
|---|---|
| `GEMINI_API_KEY` | Yes |
| `CALLMEBOT_PHONE` | For WhatsApp |
| `CALLMEBOT_API_KEY` | For WhatsApp |
| `TELEGRAM_BOT_TOKEN` | For fallback/Telegram |
| `TELEGRAM_CHAT_ID` | For fallback/Telegram |

No personal GitHub token needed: workflow supplies its scoped `github.token`.
Under Variables, set `DELIVERY=whatsapp` (default), or `telegram` if CallMeBot signup
is unavailable. Optional `GEMINI_MODEL` overrides the documented default.

### 6. Test before enabling real delivery
Locally, with Python 3.12:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python digest.py --fetch-only
```

`--fetch-only` needs no secrets. It writes `out/sources.json` and prints source counts.
For a Gemini preview, set the API key securely in your environment (not committed),
then run `python digest.py --dry-run`; inspect `out/digest.txt`. It does not send or
change history. Local execution does not automatically read `.env` files.

In GitHub: Actions → Daily AI brief → Run workflow. Leave `dry_run=true` first; inspect
logs for success. The generated preview is on the runner only (no artifacts uploaded).
To inspect its full text, use the local dry-run above. Then run with `dry_run=false`
and check your phone. This is a real send. Re-running on the same IST date resumes
pending parts or skips an already completed digest. A dry-run still uses Gemini quota.

The daily cron is already in YAML: `30 2 * * *` = **08:00 IST**. No DST adjustment
is needed for India. It is a scheduled start time, not a delivery deadline.

## Evidence and content rules
- News uses publication timestamps inside the last rolling 24 hours. Missing dates
  and future dates are excluded. Blog updates alone are not treated as new releases.
- News collectors: TechCrunch, Verge, MIT, HF, Google AI, OpenAI, DeepMind, Product
  Hunt, arXiv; HN front page + Show HN; HF models and papers; Anthropic news page.
- Anthropic is parsed as dated news cards; no invented official RSS feed. If markup
  changes or has no machine-readable dates, it is reported unavailable.
- HF models qualify by `createdAt`, NOT `lastModified`. Trending models older than
  24 hours are not mislabelled as new releases. Paper dates are publication dates.
- GitHub release watchlist is in `RELEASE_REPOS`: Ollama, Transformers, LangGraph.
  Edit it to change scope; this is NOT an exhaustive scan of every GitHub release.
- GitHub Trending daily is primary, with observed daily stars when present. If it
  fails, GitHub Search ranks recently pushed repositories by total stars. That
  fallback is explicitly labelled and does not claim actual daily growth.
- The model chooses only supplied IDs. Renderer supplies real fetched URLs, language,
  and stars. Content is based on RSS excerpts/API descriptions, not full paywalled
  articles. Strict link validation prevents invented links; it cannot prove every
  generated interpretation is correct or every fetched link still resolves.
- Up to 65 source items are balanced across sources. Gemini handles semantic story
  deduplication; Python handles repeated URLs and duplicate selected source IDs.
- Insight history retains 365 entries, rejecting exact repeated topic labels/source
  IDs and instructing Gemini to avoid semantic repetitions. Semantic/all-time
  non-repetition is not mathematically guaranteed with a small rolling history.
  No suitable fresh item means an honest "no fresh insight" message.

## Prompt and sample
The complete editable agent prompt is in `system_prompt.txt`.
`SAMPLE.txt` is a **format illustration**, not an actual latest-news digest. Real
output uses the data collected on the run date. Empty sections are valid on quiet
news days and partial source outages; the script does not invent items to reach 10.

## Failure handling and reliability
Collectors retry network/429/5xx errors up to three times, with bounded backoff.
Gemini has two total attempts including failures/invalid JSON, spaced 60 seconds.
Invalid model output is rejected before any message is sent. Source failures are
listed in the digest; total evidence outage fails the job instead of claiming no news.

Delivery sends are not blindly retried: a timeout can happen after a message was
already accepted. WhatsApp failure switches the entire digest to Telegram, so a
partial WhatsApp delivery can overlap with Telegram. Accepted parts are journaled
and persisted even after application failure; a same-day rerun resumes them.
Crash after a provider accepts but before state persistence can still duplicate a
message. Neither provider offers exactly-once guarantees here.

The workflow sends a failure alert via Telegram first, then WhatsApp. If both fail,
GitHub Actions still marks the run failed. Enable GitHub's failed-workflow email
notifications. A dropped cron run or runner outage cannot execute its own alert;
independent monitoring would be required to detect that. No false promise of 100%
uptime or alert delivery.

## Troubleshooting

| Symptom | Fix |
|---|---|
| CallMeBot signup full | Use Telegram and retry the official signup page later |
| CallMeBot returns 200 but job switches to Telegram | Provider may return an error page or changed acceptance wording; verify response locally without printing keys; do not equate all 200 responses with delivery |
| WhatsApp queue accepted but no phone message | Provider has no end-device receipt here; check provider status or set `DELIVERY=telegram` |
| Gemini 429 | Check project quotas; avoid extra test runs, reduce source cap; do not add billing to fix it |
| Gemini 404/403 | Check exact model ID, project access, key and regional eligibility; choose only another verified free model |
| Prompt too large | Lower source cap 65 / excerpt length 450 in `collect`; lower retained history if necessary |
| Invalid JSON/too-long text | One retry happens automatically; inspect prompt and model compatibility; failures never send unvalidated text |
| Missing publisher / empty releases | Check `out/sources.json`; RSS/date format or site may have changed. Weekend/quiet day is possible |
| Telegram chat not found | Start the bot first; use the correct chat ID belonging to your own message |
| Nothing at exactly 08:00 | GitHub scheduling is best-effort; inspect Actions and default-branch schedule |
| Schedule disabled | Re-enable in Actions; GitHub can disable idle public repos after 60 days |
| git push fails | Allow contents:write and remove incompatible branch restrictions on this dedicated repo; reruns can duplicate if state was not persisted |
| Same-day test sends nothing | Today's run already completed; this is intentional. Prefer dry-run previews; do not delete history casually |
| More than three messages | Extremely long source URLs can exceed budget; the run fails instead of truncating URLs. Lower news/release counts and text caps |

## Official references (checked 7 Dec 2026)
- Gemini pricing: https://ai.google.dev/gemini-api/docs/pricing
- Gemini live quotas: https://ai.google.dev/gemini-api/docs/rate-limits
- CallMeBot setup: https://www.callmebot.com/blog/free-api-whatsapp-messages/
- CallMeBot FAQ: https://www.callmebot.com/faq/
- GitHub Actions billing: https://docs.github.com/en/billing/concepts/product-billing/github-actions
- GitHub schedule caveats: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows
- GitHub REST limits: https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
- GitHub Search limits: https://docs.github.com/en/rest/search/search
- Telegram FAQ: https://core.telegram.org/bots/faq
- Telegram sendMessage: https://core.telegram.org/bots/api#sendmessage
- HN Algolia: https://hn.algolia.com/api
- HF quotas: https://huggingface.co/docs/hub/en/rate-limits
- Meta setup: https://developers.facebook.com/docs/whatsapp/cloud-api/get-started
- WhatsApp overview: https://whatsappbusiness.com/blog/how-to-get-started-with-whatsapp-business-api/
