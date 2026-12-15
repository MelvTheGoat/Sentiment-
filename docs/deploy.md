# Deploying earnings-sentiment

The app ships as one Docker image. The same image runs two things:

| Process | Command | What it does |
|---|---|---|
| **API** | `earnings-sentiment serve` (the default) | Serves the HTTP API on `$PORT`. |
| **Worker** | `earnings-sentiment worker` | Runs the daily job: new filings, prices, scores, returns. |

You also need a **Postgres** database. Nothing in the code is tied to one host,
so the steps are the same everywhere:

1. Create a Postgres database. Copy its connection URL.
2. Deploy the image (or point the host at this repo's `Dockerfile`) as a web
   service. Set the environment variables below. Health check path: `/health`.
3. Deploy the same image a second time as a background worker, with the
   command `earnings-sentiment worker`.

## Environment variables

Only the first two are required. See `.env.example` for the full list.

| Variable | Example | Notes |
|---|---|---|
| `DATABASE_URL` | `postgresql://user:pass@host:5432/db` | `postgres://` URLs work too. |
| `SEC_USER_AGENT` | `earnings-sentiment you@example.com` | SEC requires a name and contact email. |
| `CORS_ORIGINS` | `https://your-site.com` | Comma-separated websites allowed to call the API. |
| `PORT` | `8000` | Most hosts set this for you. |
| `WORKER_RUN_AT` | `18:30` | Daily run time, New York time. |
| `TRADING_COST_BPS` | `10` | Cost per trade used in the scorecard. |
| `LLM_SCORER_ENABLED` | `false` | Leave off unless you want to pay for LLM calls. |
| `ANTHROPIC_API_KEY` | | Only if the LLM scorer is on. Store it as a secret. |

Store secrets in your host's secret settings. Never commit them.

## The first run

On an empty database, the worker's first run downloads the full history
(about 1,300 documents and 6 years of prices) and scores it. Plan for
about **an hour** on a small CPU instance, mostly FinBERT. After that, each
daily run takes a minute or two.

To do the first load by hand instead (for example as a one-off job):

```bash
earnings-sentiment backfill      # companies, filings, Fed statements, prices
earnings-sentiment score         # word list + FinBERT
earnings-sentiment evaluate --no-report   # fills in returns for the scorecard
```

## Sizing

| Process | Memory | Notes |
|---|---|---|
| API | 512 MB | Does not load FinBERT. |
| Worker | 2 GB | FinBERT runs on the CPU. |
| Postgres | smallest plan | The full dataset is under 100 MB. |

The image is large (about 3 GB unpacked, about 900 MB to download)
because it includes PyTorch and the FinBERT weights. That keeps start-up
fast and avoids downloads at run time.

**License note:** the FinBERT weights (ProsusAI/finbert) are licensed
CC BY-NC-SA 4.0, which allows non-commercial use only. If you publish
the image or run it for a business, check those terms first. The
Loughran-McDonald word list is free for academic use only, too.

## Host-by-host notes

### Render

- **Postgres**: New > PostgreSQL. Copy the "Internal Database URL".
- **API**: New > Web Service > this repo. Runtime: Docker. Health check path:
  `/health`. Add the environment variables.
- **Worker**: New > Background Worker > same repo, Docker. Docker command:
  `earnings-sentiment worker`. Same environment variables.

### Railway

- Add a Postgres plugin. Reference its `DATABASE_URL` in your service variables.
- Add a service from this repo. Railway finds the `Dockerfile` and sets `PORT`.
- Add a second service from the same repo. Set its start command to
  `earnings-sentiment worker`.

### Fly.io

```bash
fly launch --no-deploy            # creates fly.toml from the Dockerfile
fly postgres create               # then: fly postgres attach <db-name>
fly secrets set SEC_USER_AGENT="earnings-sentiment you@example.com"
```

In `fly.toml`, set `internal_port = 8000` and add two process groups:

```toml
[processes]
  app = "earnings-sentiment serve"
  worker = "earnings-sentiment worker"
```

Then `fly deploy`, and `fly scale memory 2048 --process-group worker`.

### A plain VPS (or your laptop)

```bash
git clone <this repo> && cd <repo>
cp .env.example .env              # set SEC_USER_AGENT and CORS_ORIGINS
docker compose up -d --build      # api + worker + postgres
curl http://localhost:8000/health
```

Put a reverse proxy (Caddy, Nginx) in front of port 8000 for HTTPS.

## Running the worker as a scheduled job instead

Some hosts charge less for scheduled jobs than for always-on workers. In
that case, skip the worker service and schedule this command once a day
(after the US market close, for example 23:30 UTC):

```bash
earnings-sentiment update
```

It runs the same steps once and exits with an error code if any step failed.

## Checking it works

- `GET /health` returns `"status": "ok"` and non-zero counts after the first run.
- `GET /docs` shows the interactive API docs. `GET /openapi.json` is the
  machine-readable schema for building the website.

## If the word list will not download

The Loughran-McDonald word list is hosted on Google Drive. Its public
link is popular and sometimes returns "Quota exceeded". When that
happens:

- The Docker build still succeeds. The app downloads the list the first
  time it scores, and keeps it in `MODEL_DIR`.
- If scoring fails with "Could not download the word list", wait a day
  and try again. Or download the CSV yourself from the authors' site
  (search "Loughran-McDonald Master Dictionary") and set
  `LM_DICTIONARY_URL` to your own copy. That can be a URL you control or
  a file path inside the container.
