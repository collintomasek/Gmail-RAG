"""Backfill and incremental sync (history.list polling)."""
import json
import time

from . import config, gmail_client
from .auth import gmail_service
from .chunker import chunk_email
from .cleaner import parse_message
from .gmail_client import HistoryExpiredError
from .indexer import delete_message, index_chunks, reset_collection


def _load_state() -> dict:
    if config.STATE_FILE.exists():
        return json.loads(config.STATE_FILE.read_text(encoding="utf-8"))
    return {}


def _save_state(state: dict) -> None:
    config.STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _index_message(service, message_id: str) -> int:
    msg = gmail_client.get_message(service, message_id)
    if msg is None:
        return 0
    parsed = parse_message(msg)
    return index_chunks(chunk_email(parsed))


def backfill(reset: bool = False) -> None:
    """Index the whole mailbox, then record the historyId snapshot."""
    service = gmail_service()
    if reset:
        reset_collection()
    # Capture history BEFORE listing, so anything that arrives mid-backfill
    # is picked up by the first incremental sync.
    history_id = gmail_client.current_history_id(service)
    total = 0
    for i, mid in enumerate(gmail_client.list_all_message_ids(service), 1):
        total += _index_message(service, mid)
        if i % 100 == 0:
            print(f"  {i} messages processed, {total} chunks indexed...")
    _save_state({"history_id": history_id, "last_sync": time.time()})
    print(f"Backfill complete: {total} chunks indexed. historyId={history_id}")


def sync_once() -> bool:
    """One incremental pass. Returns False when a full re-sync was needed."""
    state = _load_state()
    if not state.get("history_id"):
        print("No sync state found - running initial backfill.")
        backfill()
        return True
    service = gmail_service()
    try:
        added, deleted, new_history_id = gmail_client.list_history(
            service, state["history_id"]
        )
    except HistoryExpiredError:
        print("History window expired - running full re-sync.")
        backfill(reset=True)
        return False
    chunks = 0
    for mid in added:
        chunks += _index_message(service, mid)
    for mid in deleted:
        delete_message(mid)
    _save_state({"history_id": new_history_id, "last_sync": time.time()})
    if added or deleted:
        print(
            f"Synced: +{len(added)} messages ({chunks} chunks), "
            f"-{len(deleted)} deleted."
        )
    return True


def sync_loop(interval: int = config.SYNC_INTERVAL_SECONDS) -> None:
    print(f"Watching inbox (every {interval}s). Ctrl+C to stop.")
    while True:
        try:
            sync_once()
        except KeyboardInterrupt:
            raise
        except Exception as e:  # transient network/API errors: log and retry
            print(f"Sync error (will retry): {e}")
        time.sleep(interval)
