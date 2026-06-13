# Gmail RAG

A local, auto-updating semantic search over your Gmail inbox. Everything — embeddings, vector store, email text — stays on your machine. Architecture rationale lives in [ADR-001](ADR-001-gmail-rag-architecture.md).

## How it works

A sync worker polls the Gmail API every 3 minutes using `history.list`, which returns only what changed since the last poll. New mail is cleaned (HTML stripped, quoted replies removed), chunked, embedded locally with sentence-transformers, and upserted into a ChromaDB index on disk. Deleted mail is removed from the index.

## Setup

### 1. Google OAuth credentials (one-time, ~5 minutes)

The script needs its own credentials to read your mailbox:

1. Go to [console.cloud.google.com](https://console.cloud.google.com) and create a project (any name).
2. **APIs & Services → Library** → search "Gmail API" → **Enable**.
3. **APIs & Services → OAuth consent screen** → External → fill in the app name and your email → add `tomahawkcman0715@gmail.com` as a **test user**.
4. **APIs & Services → Credentials → Create credentials → OAuth client ID** → application type **Desktop app**.
5. Download the JSON and save it as `credentials.json` in this folder.

The only scope requested is `gmail.readonly` — the app can never modify or send mail.

### 2. Install

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

First run downloads the embedding model (~90 MB).

### 3. Index your mailbox

```
python rag.py backfill
```

A browser window opens for Google sign-in the first time; the token is cached in `data/token.json`. Backfill on a <10k-email inbox typically takes a few minutes (CPU-bound embedding).

### 4. Keep it fresh

```
python rag.py sync
```

Leave this running — it polls every 3 minutes and prints a line whenever something changes. `python rag.py sync --once` does a single pass if you'd rather schedule it with Task Scheduler.

### 5. Search

```
python rag.py query "what did the landlord say about the deposit"
```

Returns the top matches with subject, sender, date, and a snippet.

## Layout

```
rag.py                  CLI: backfill | sync | query
gmail_rag/
  config.py             paths, model, chunk sizes, poll interval
  auth.py               OAuth desktop flow, token caching
  gmail_client.py       Gmail API calls incl. history.list pagination
  cleaner.py            HTML→text, quoted-reply stripping, header parsing
  chunker.py            subject-prefixed ~1200-char chunks
  indexer.py            sentence-transformers + ChromaDB upsert/search
  sync.py               backfill, incremental sync, poll loop
data/                   created at runtime: chroma index, token, sync state
```

## Notes

- If the sync worker is offline long enough for Gmail's history window to expire (~a week), it detects the 404 and automatically runs a full re-sync.
- To change the embedding model or poll interval, edit `gmail_rag/config.py`. After changing the model, re-run `python rag.py backfill --reset`.
- `credentials.json`, `data/` (token + index) contain private data — don't commit them if you put this in git.
