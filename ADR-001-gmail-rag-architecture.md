# ADR-001: Architecture for auto-updating Gmail RAG

**Status:** Proposed
**Date:** 2026-06-12
**Deciders:** Collin

## Context

Build a retrieval-augmented generation (RAG) system over a personal Gmail inbox (~under 10k emails) that automatically indexes new mail. Constraints set by the owner:

- Runs entirely on a local machine (no cloud hosting)
- Email content must not leave the machine — local-only embeddings
- New mail should appear in the index within a few minutes (polling acceptable)
- Python stack

These constraints rule out cloud vector databases (Pinecone), hosted embedding APIs (OpenAI, Voyage), and Gmail push notifications via Pub/Sub (requires a public HTTPS endpoint, i.e. cloud infrastructure).

## Decision

Use **ChromaDB (persistent local mode) + sentence-transformers embeddings + incremental Gmail API sync via `history.list` polling**, packaged as a single Python service with a scheduled sync loop.

## Options Considered

### Option A: ChromaDB + sentence-transformers + Gmail API history polling (chosen)

| Dimension | Assessment |
|-----------|------------|
| Complexity | Low |
| Cost | Free |
| Scalability | Comfortable to ~1M chunks; far beyond inbox size |
| Team familiarity | High — pure Python, pip-installable |

**Pros:**
- ChromaDB persists to local disk, stores embeddings + text + metadata together, no separate index/document store to keep in sync
- `users.history.list` with a stored `historyId` returns only changes since last sync — polling every 2–5 min is cheap and stays trivially within Gmail API quota
- sentence-transformers (`all-MiniLM-L6-v2` or `BAAI/bge-small-en-v1.5`) runs on CPU; embedding 10k emails takes minutes
- Handles deletes/label changes (history records include `messagesDeleted`)

**Cons:**
- Polling latency is bounded by the interval, not truly real-time
- `historyId` expires if the syncer is offline for ~a week — needs a fallback full re-sync path

### Option B: FAISS + separate SQLite metadata store

| Dimension | Assessment |
|-----------|------------|
| Complexity | Medium |
| Cost | Free |
| Scalability | Excellent (overkill here) |
| Team familiarity | Medium |

**Pros:** fastest raw vector search; fine-grained index control.
**Cons:** FAISS stores only vectors — you must build and keep consistent a separate document/metadata store, handle ID mapping, and serialize indexes yourself. Real work for no benefit at <10k emails.

### Option C: IMAP IDLE + sqlite-vec

| Dimension | Assessment |
|-----------|------------|
| Complexity | Medium |
| Cost | Free |
| Scalability | Adequate |
| Team familiarity | Low–Medium |

**Pros:** IMAP IDLE gives push-like notifications without cloud infra; sqlite-vec is a single-file dependency.
**Cons:** IMAP gives no equivalent of `historyId` — change detection (especially deletes) is manual UID bookkeeping; long-lived IDLE connections drop and need reconnect logic; loses Gmail label/thread semantics that the API exposes cleanly.

## Trade-off Analysis

The deciding factor is **sync correctness with minimum moving parts**. Gmail's `history.list` API is purpose-built for incremental sync and pairs naturally with a poll loop, which the freshness requirement explicitly permits. Option C's push-like latency isn't needed, and its bookkeeping burden is where hobby projects die. Option B's performance headroom is irrelevant at this scale. Chroma's "one store for vectors + text + metadata" eliminates the consistency problems that make B and C fragile.

## Consequences

- **Easier:** setup (pip install), backup (copy one directory), re-indexing (re-run embed over stored text)
- **Harder:** sub-minute freshness would require re-architecting around IMAP IDLE or Pub/Sub
- **Revisit if:** inbox grows past ~100k emails (consider sqlite-vec or Qdrant local), or a hosted deployment is wanted (revisit privacy constraint)

## Architecture Sketch

```
┌────────────┐   poll every 2-5 min    ┌──────────────┐
│ Gmail API  │ ──── history.list ────▶ │ Sync worker  │
│ (OAuth)    │                         │ (Python)     │
└────────────┘                         └──────┬───────┘
                                              │ clean → chunk → embed
                                              ▼      (sentence-transformers, CPU)
                                       ┌──────────────┐
                       query ────────▶ │  ChromaDB    │
                  (CLI / local API)    │  (on disk)   │
                                       └──────────────┘
```

Key implementation notes: store `historyId` after each successful sync; on `404` from `history.list` (expired ID), fall back to full `messages.list` re-sync; chunk by email (subject + body), splitting bodies over ~1k tokens; strip quoted reply chains before embedding; store thread ID, sender, and date as metadata for filtered retrieval.

## Action Items

1. [ ] Set up Google Cloud project + OAuth credentials (desktop app flow, `gmail.readonly` scope)
2. [ ] Initial backfill: `messages.list` → fetch → clean → embed → upsert to Chroma; record `historyId`
3. [ ] Sync loop: poll `history.list` on an interval; handle added/deleted messages; fallback re-sync on expired `historyId`
4. [ ] Retrieval interface: query function with top-k + metadata filters; wire to preferred LLM front end
5. [ ] Evaluate retrieval quality on ~20 real queries before tuning chunking/embedding model
