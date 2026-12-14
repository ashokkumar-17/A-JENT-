# A-Jent

An autonomous job and internship exploration tool that discovers fresh
listings, scores them against a resume, and sends matching opportunities to
your preferred notification channel.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)
![Flask](https://img.shields.io/badge/Dashboard-Flask-000000.svg)
![Matching](https://img.shields.io/badge/Matching-TF--IDF%20%2B%20cosine-2E8B57.svg)

## Executive Summary

A-Jent runs scheduled searches against public job sources and ATS endpoints.
It extracts resume text, calculates local TF-IDF cosine similarity, filters
results by seniority and location, deduplicates previously seen listings, and
delivers new matches through email, Zapier, Telegram, or Discord.

## System Architecture — Six-Layer Hybrid Agent Architecture

This architecture follows the six-layer design: Presentation, Application,
Hybrid Agent Intelligence, Domain Services, Data, and Infrastructure.
The specialist agents coordinate domain services; deterministic Python
components remain responsible for job acquisition, resume processing,
ranking, matching, deduplication, and notifications. Llama 3.3 provides
reasoning and orchestration rather than replacing the scoring engine.

```mermaid
flowchart TB
  USER([User])

  subgraph L1["1. PRESENTATION LAYER"]
    direction LR
    DASH[Flask Dashboard]
    CHAT[AI Chat Interface]
    PREF[User Preferences]
  end

  subgraph L2["2. APPLICATION LAYER"]
    direction TB
    API[REST API Gateway]
    PROFILE[Profile Manager]
    AUTH[Authentication]
    API --> PROFILE
    API --> AUTH
  end

  subgraph L3["3. HYBRID AGENT INTELLIGENCE"]
    direction TB
    ORCH[Llama Orchestrator]
    PLANNER[Task Planner]
    ROUTER[Agent Router]
    subgraph SPECIALISTS["Specialist Agents"]
      direction LR
      DISC[Discovery Agent]
      EXPLAIN[Explanation Agent]
      RESUME_AGENT[Resume Agent]
      MATCH_AGENT[Matching Agent]
    end
    ORCH --> PLANNER --> ROUTER
    ROUTER --> DISC
    ROUTER --> EXPLAIN
    ROUTER --> RESUME_AGENT
    ROUTER --> MATCH_AGENT
  end

  subgraph L4["4. DOMAIN SERVICES"]
    direction TB
    subgraph CORE["Core Job and Resume Services"]
      direction LR
      ACQ[Job Acquisition]
      RANK[Ranking Engine]
      PROCESS[Resume Processor]
      HYBRID[Hybrid Matching]
    end
    DEDUPE[Deduplication]
    NOTIFY[Notification Service]
    RANK --> DEDUPE
    DEDUPE --> NOTIFY
  end

  subgraph L5["5. DATA LAYER"]
    direction LR
    OBJECT[(Object Storage)]
    REDIS[(Redis)]
    MONGO[(MongoDB)]
    CHROMA[(ChromaDB)]
  end

  subgraph L6["6. INFRASTRUCTURE"]
    direction LR
    LLAMA_API[Cloud Llama 3.3 API]
    CELERY[Celery Workers]
    MONITOR[Monitoring and Logging]
  end

  USER --> DASH
  USER --> CHAT
  USER --> PREF
  DASH --> API
  CHAT --> API
  PREF --> API

  API --> ORCH
  PROFILE --> MONGO
  AUTH --> MONGO

  DISC --> ACQ
  EXPLAIN --> RANK
  RESUME_AGENT --> PROCESS
  MATCH_AGENT --> HYBRID
  ACQ --> RANK
  PROCESS --> HYBRID
  RANK --> HYBRID
  HYBRID --> DEDUPE

  ACQ --> OBJECT
  PROCESS --> OBJECT
  DEDUPE <--> MONGO
  RANK <--> REDIS
  HYBRID <--> CHROMA
  NOTIFY --> MONGO

  ORCH <--> LLAMA_API
  ACQ --> CELERY
  PROCESS --> CELERY
  CELERY --> MONITOR
  API --> MONITOR
  ORCH --> MONITOR
  NOTIFY --> MONITOR
```

### Layer responsibilities

| Layer | Components | Responsibility |
|---|---|---|
| 1. Presentation | Flask Dashboard, AI Chat Interface, User Preferences | User interaction, resume/job-search configuration, and match review |
| 2. Application | REST API Gateway, Profile Manager, Authentication | Expose application APIs, manage user profiles, and enforce authentication |
| 3. Hybrid Agent Intelligence | Llama Orchestrator, Task Planner, Agent Router, Discovery Agent, Explanation Agent, Resume Agent, Matching Agent | Interpret requests, plan work, and route tasks to specialist agents |
| 4. Domain Services | Job Acquisition, Ranking Engine, Resume Processor, Hybrid Matching, Deduplication, Notification Service | Execute job ingestion, resume processing, deterministic ranking/matching, duplicate checks, and notifications |
| 5. Data | Object Storage, Redis, MongoDB, ChromaDB | Store uploaded files, application records, cache/queue state, and optional vector data |
| 6. Infrastructure | Cloud Llama 3.3 API, Celery Workers, Monitoring and Logging | Provide model inference, background execution, and operational observability |

### End-to-end request flow

1. The user interacts through the Flask Dashboard, AI Chat Interface, or User Preferences.
2. The REST API Gateway validates the request and invokes profile and authentication services as required.
3. The Llama Orchestrator and Task Planner interpret the request; the Agent Router selects the relevant specialist agent.
4. Specialist agents call domain services: Discovery uses Job Acquisition, Resume uses Resume Processor, Matching uses Hybrid Matching and Ranking Engine, and Explanation uses ranking/match results.
5. Domain services read and write the appropriate data stores. Deduplication checks whether a listing has already been processed.
6. New eligible matches are passed to Notification Service; background tasks run through Celery Workers.
7. Monitoring and Logging capture application, agent, worker, and notification activity.

### Hybrid AI execution boundary

- **Llama 3.3** handles natural-language interpretation, planning, routing, and explanations through the cloud model API.
- **Python domain services** perform fetching, parsing, normalization, ranking, matching, deduplication, persistence, and notification delivery.
- **Ranking and matching remain deterministic:** TF-IDF/cosine similarity and configured filters calculate the numeric match score; the language model does not invent or silently overwrite it.
- **Controlled autonomy** keeps consequential actions within explicit application permissions and user settings.


## Feature Highlights

- Public-source discovery for remote, internship, entry-level, and junior roles, using documented APIs and permitted feeds.
- Resume-aware matching without requiring an external AI API key.
- Duplicate suppression so the same listing is not repeatedly delivered.
- Optional company tracking through Greenhouse and Lever endpoints.
- Multiple notification backends with direct Gmail fallback.
- Flask dashboard for reviewing agent activity and persisted job data.

## Why Not LinkedIn / Indeed

A-JENT does not automate LinkedIn or Indeed scraping or Indeed applications. Use official partner/API access only where you have authorization. The legacy LinkedIn adapter remains as a disabled compatibility stub; Indeed is not called by the browser-source pipeline or public auto-apply dispatcher. If you get official access later (Indeed Publisher API,
LinkedIn Talent Solutions), those use real API keys and slot in as one more
`fetch_*` function each, same pattern as the ones already here.

What's included instead casts a genuinely wide net: RemoteOK, Arbeitnow,
Jobicy, and Himalayas are all general job boards with public JSON APIs.
Greenhouse and Lever are the two most common ATS platforms — thousands of
companies host their real career pages there with a public, unauthenticated
JSON endpoint (not scraping — it's the intended public interface), so you
can track specific companies you care about directly.

## Tech Stack

| Component | Technology | Purpose |
| :--- | :--- | :--- |
| Agent | Python | Scheduling, fetching, scoring, and notifications |
| Matching | scikit-learn TF-IDF and cosine similarity | Resume-to-listing relevance |
| Dashboard | Flask, HTML, CSS, JavaScript | Local monitoring and review |
| Persistence | MongoDB with JSON fallback state | Users, subscriptions, and seen jobs |
| Browser automation | Playwright | Optional permitted source-specific workflows |

## Setup and Run

### Prerequisites

- Python 3.10 or newer (Python 3.11 is recommended).
- Windows 10/11, macOS, or Linux.
- MongoDB is optional for local single-user development; the application has JSON-file fallback storage.
- A PDF or DOCX resume.

### Windows setup (PowerShell — no Docker or WSL terminal)

Open PowerShell in the repository folder:

```powershell
py -3.11 --version
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks virtual-environment activation, run this in the same PowerShell window, then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Optional agent/infrastructure dependencies (Celery, Redis client, ChromaDB and S3 client) can be installed with:

```powershell
pip install -r requirements-architecture.txt
```

Copy the environment template:

```powershell
Copy-Item .env.example .env
```

For a local no-Docker start, leave Redis, Celery and S3 disabled/unconfigured. Use embedded ChromaDB only if you installed the optional requirements and set `CHROMA_PERSIST_DIR=./data/chroma`. MongoDB can be omitted while using the JSON fallback. Add your hosted Llama provider's base URL, API key and model to `.env` only when you want live Llama responses. Never commit `.env` or real credentials.

Place your resume in the repository root as `resume.pdf` or `resume.docx`, or set `RESUME_PATH` to its location.

### Run one search cycle

```powershell
python job_search_agent.py --once
```

### Start the dashboard

```powershell
python dashboard/app.py
```

Open the dashboard at the URL printed by Flask in the terminal. The documented default is `http://127.0.0.1:8765`; use the actual startup output if configuration changes the port.

### Run tests

```powershell
python -m pip install pytest
pytest -q
```

## Optional Configuration

Edit `GREENHOUSE_COMPANY_SLUGS` / `LEVER_COMPANY_SLUGS` at the top of
`job_search_agent.py`. Find a company's slug from their careers URL:
`boards.greenhouse.io/stripe` → `"stripe"`, `jobs.lever.co/netflix` →
`"netflix"`.

### Direct Gmail

### Option A - Direct Gmail (simplest, no Zapier needed for email)

1. Turn on 2-Step Verification on your Google account, if it isn't already:
   https://myaccount.google.com/security
2. Generate an **App Password**: https://myaccount.google.com/apppasswords
   - This is a 16-character password Google generates specifically for
     apps/scripts like this one. It is **not** an API key and **not** your
     real password — it only allows SMTP mail sending, and you can revoke
     it any time from the same page.
3. Set these before running the agent:
   ```bash
   export GMAIL_ADDRESS="you@gmail.com"
   export GMAIL_APP_PASSWORD="xxxxxxxxxxxxxxxx"   # the 16-char app password, no spaces
   export GMAIL_TO_ADDRESS="you@gmail.com"          # optional, defaults to GMAIL_ADDRESS
   ```
4. That's it — the agent will email you directly via Gmail's SMTP server.
   No Zapier step required for this path.

### Option B - Via Zapier (adds Sheets/Slack logging, other automations)

Keep this if you still want the Zap for logging matches to a spreadsheet or
pinging Slack alongside the email — see "Build the Zap" below. If both
Zapier and direct Gmail are configured, Zapier is tried first and direct
Gmail is the automatic fallback if the webhook ever fails.

To force *only* direct Gmail even when a Zapier URL is set:
```bash
export FORCE_DIRECT_GMAIL=true
```

### Zapier

1. zapier.com → **Create Zap**.
2. **Trigger**: "Webhooks by Zapier" → **Catch Hook**. Copy the generated URL.
3. **Action**: **Gmail** (already connected) → **Send Email**.
   - Subject: `New job match: {{title}} at {{company}}`
   - Body: include `{{title}}`, `{{company}}`, `{{url}}`, `{{source}}`,
     `{{match_score}}` — map these once you've sent a test payload through.
4. Turn the Zap **ON**.

Want a running log too? Add a second action: **Google Sheets → Create
Spreadsheet Row** with the same fields. Prefer Slack? Swap Gmail for
**Slack → Send Channel Message**.

### Other notification channels

Telegram and Discord can be enabled with the corresponding values in
`.env.example` and `config.yaml`.

## Run 24/7

- Linux: use `job_agent.service` with systemd.
- Windows: use the Task Scheduler instructions in `schedule_windows.md`.
- Foreground: run `python job_search_agent.py` for a simple long-running loop.

## Tuning

```bash
export ZAPIER_WEBHOOK_URL="https://hooks.zapier.com/hooks/catch/123456/abcdef/"
```

- `SIMILARITY_THRESHOLD` (0–1): raise it for fewer, more precise matches;
  lower it for broader results. Start at the default 0.12 and adjust after
  watching a few cycles.
- `LEVEL_FILTERS`: restricts to internship/entry-level/junior/new-grad
  postings. Set to `[]` to see everything above the similarity bar
  regardless of seniority.
- `CHECK_INTERVAL_HOURS`: how often it checks. Job boards don't update
  faster than hourly, so 1–3 hours is plenty and avoids hammering the free
  APIs.
- `seen_jobs.json`: the dedupe memory. Delete it to force a fresh full
  re-scan and re-notification of everything currently matching.

## Folder Structure

```
a-jent/
├── job_search_agent.py       # Search, score, filter, and notify
├── setup_wizard.py           # Interactive configuration helper
├── db.py                     # Persistence and user/subscription operations
├── config.yaml               # Non-secret application defaults
├── dashboard/                # Flask dashboard and browser assets
├── scrapers/                 # Source-specific scraper modules
├── requirements.txt          # Python dependencies
├── schedule_windows.md       # Windows scheduling instructions
└── job_agent.service         # Linux systemd service definition
```

Runtime data, credentials, resumes, browser profiles, logs, uploads, and user
records are excluded by `.gitignore`.


## Hybrid Llama 3.3 AI architecture

A-JENT adds a controlled hybrid-agent layer on top of its existing Flask job
discovery and resume-matching application. The design keeps deterministic
Python services responsible for application data and side effects, while
hosted Llama 3.3 provides natural-language reasoning and assistance.

### Architecture layers

| Layer | Components | Responsibility |
|---|---|---|
| Presentation | Existing Flask dashboard, AI chat widget | User interaction and chat |
| Application | Flask REST API, session authentication, CSRF | Request validation and access control |
| Agent intelligence | Task planner, orchestrator, agent router | Route requests to the appropriate specialist |
| Specialist agents | Discovery, Resume, Matching, Explanation | Focused job-search and resume assistance |
| Domain services | Existing job sources, resume parser, explainable matcher, notifications | Actual job and resume operations |
| Data and infrastructure | Existing MongoDB/JSON storage; optional Redis, ChromaDB, S3, Celery | Persistence, retrieval and background processing |

### Request flow

1. Sign in through the existing A-JENT dashboard.
2. Open the AI Assistant and send a message.
3. The browser sends the message to `POST /api/ai/chat` with the existing
   session cookie and CSRF token.
4. The API obtains the user identity from the Flask session; it does not accept
   a user ID supplied in the chat request.
5. The task planner selects the Discovery, Resume, Matching, Explanation, or
   general Orchestrator route.
6. When configured, the router sends the prompt to the hosted Llama 3.3
   chat-completions endpoint.
7. The API returns the answer and route metadata. Conversation persistence in
   MongoDB is best-effort.

### API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/ai/health` | Model configuration and optional service health |
| POST | `/api/ai/chat` | Authenticated AI assistant conversation |
| GET | `/api/ai/preferences` | Read controlled-autonomy preferences |
| PUT | `/api/ai/preferences` | Validate command mode and controlled autonomy |

The chat endpoint requires an authenticated session and a valid CSRF token.
Unauthenticated requests receive HTTP 401. Empty or overlong messages receive
HTTP 400.

### Configure Llama 3.3

The hosted model is configured through an OpenAI-compatible API endpoint.
Copy the example environment file and set the provider values:

```env
LLAMA_API_BASE_URL=https://YOUR_PROVIDER/v1
LLAMA_API_KEY=YOUR_SECRET_API_KEY
LLAMA_MODEL=llama-3.3-70b-versatile
LLAMA_TIMEOUT_SECONDS=45
```

Use the exact base URL and model identifier supplied by your inference
provider. Keep the API key private; do not commit real credentials.

Install the base dependencies and optional architecture adapters:

```bash
pip install -r requirements.txt
pip install -r requirements-architecture.txt
```

Optional infrastructure settings:

| Variable | Purpose |
|---|---|
| `MONGODB_URI` | Existing MongoDB connection; also enables best-effort chat history persistence |
| `REDIS_URL` | Optional Redis connection |
| `CELERY_BROKER_URL` | Celery task broker |
| `CELERY_RESULT_BACKEND` | Celery task result backend |
| `CHROMA_PERSIST_DIR` | Optional local ChromaDB persistence directory |
| `S3_BUCKET` | Optional S3-compatible object-storage bucket |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Object-storage credentials |

### Run and validate

Start the application using the repository's existing Flask startup instructions.
After signing in, open the dashboard AI Assistant. Check service configuration
at `GET /api/ai/health`.

Run the task-planner tests with:

```bash
pytest tests/test_agent_runtime.py
```

### Autonomy and security boundaries

- Operation mode is command-based and autonomy is controlled.
- The assistant is advisory-only: it does not submit job applications or send
  emails or notifications.
- Existing Flask session authentication and CSRF protection are retained.
- Provider secrets are read from environment variables and are not returned by
  the health endpoint.
- Use HTTPS, a strong production Flask `SECRET_KEY`, and managed secret storage.
- Redis, ChromaDB, S3-compatible storage, and Celery are optional integrations;
  configure and deploy them before relying on them in production.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the detailed technical design and
[the pull request](https://github.com/23Q91A67F8-ai/A-JENT/pull/1) for the
implementation changes.

## Matching evaluation limitations

A-JENT's explainable matcher uses deterministic, weighted heuristics. Its
numeric score is a ranking aid, not a probability that an employer will
interview or hire a candidate. The current offline evaluation fixture contains
50 candidate/job pairs across five candidate profiles and 25 job records. It
is useful for regression checks and comparing ranking behavior, but it is too
small and curated to establish production accuracy or generalize to the wider
job market. Do not describe its metrics as real-world model accuracy.

Before tuning weights or claiming improved relevance, expand the benchmark
with independently reviewed, representative job listings and candidate
profiles, document label provenance, avoid candidate/job leakage between
tuning and evaluation sets, and report confidence intervals alongside
Precision@K and Recall@K. Keep the current weights unchanged until that
evaluation exists.

## Public job-platform MCP integration

A-JENT can acquire listings from the supported public job platforms through
Model Context Protocol (MCP) tools. The MCP adapter discovers tools from the
configured server at runtime and only calls read-only job search/list tools
for Remotive, Himalayas, Greenhouse, Lever, and Ashby. Tool results are
normalized into A-JENT's existing job record format; Python still owns
filtering, deduplication, TF-IDF/cosine scoring, persistence, and notifications.

### Configure MCP (optional)

1. Create or rotate your MCP provider API key in the provider dashboard.
2. Copy .env.example to .env and set JOBS_MCP_ENABLED=true.
3. Set JOBS_MCP_API_KEY locally in .env, or as a secret in your hosting
   provider. Never commit the key or paste it into source files.
4. Set JOBS_MCP_QUERY and JOBS_MCP_LOCATION for the search criteria.
5. For Greenhouse, Lever, and Ashby company-board tools, provide comma-separated
   company slugs in the matching JOBS_MCP_*_COMPANY_SLUGS variable.
6. Set JOBS_MCP_URL to the exact Streamable HTTP endpoint supplied by the provider.
7. Restart A-JENT and check /api/ai/health for non-secret configuration status.
8. Run a real search and verify returned provider counts before treating the integration as connected.

When JOBS_MCP_ENABLED=true and the endpoint plus API key are validly configured, A-JENT uses MCP for the supported five providers instead of calling their legacy direct HTTP adapters. If MCP is disabled or incomplete, the local source adapters remain available. Once MCP is configured, connection/tool failures return no listings for those five MCP providers rather than silently switching back to direct HTTP calls. The
integration sends only the configured job query, location, board slugs, and
result limit; it does not send resume text, account identifiers, or passwords.
The current pack does not provide LinkedIn, Indeed, or Naukri search.

The provider's available tools and rate limits can change. A-JENT distinguishes configuration from connectivity: the health status reports whether the endpoint and credential are configured, plus the last in-process MCP check result when available. A provider is only considered connected after its tools are discovered and at least one live read-only tool call succeeds. JOBS_MCP_ENABLED=true alone does not prove a working provider connection.
