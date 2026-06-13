"""Thin wrapper around the Gmail API endpoints this project uses."""
from typing import Iterator

from googleapiclient.errors import HttpError


def current_history_id(service) -> str:
    """The mailbox's current historyId — capture BEFORE a backfill so the
    incremental sync window starts where the backfill snapshot was taken."""
    profile = service.users().getProfile(userId="me").execute()
    return str(profile["historyId"])


def list_all_message_ids(service, query: str = "") -> Iterator[str]:
    """Yield every message id in the mailbox (paginated)."""
    page_token = None
    while True:
        resp = (
            service.users()
            .messages()
            .list(userId="me", q=query, pageToken=page_token, maxResults=500)
            .execute()
        )
        for m in resp.get("messages", []):
            yield m["id"]
        page_token = resp.get("nextPageToken")
        if not page_token:
            break


def get_message(service, message_id: str) -> dict | None:
    """Fetch a full message. Returns None if it was deleted in the meantime."""
    try:
        return (
            service.users()
            .messages()
            .get(userId="me", id=message_id, format="full")
            .execute()
        )
    except HttpError as e:
        if e.resp.status == 404:
            return None
        raise


class HistoryExpiredError(Exception):
    """startHistoryId is too old — caller must do a full re-sync."""


def list_history(service, start_history_id: str) -> tuple[set[str], set[str], str]:
    """Changes since start_history_id.

    Returns (added_ids, deleted_ids, new_history_id).
    Raises HistoryExpiredError when Gmail no longer has that history window.
    """
    added: set[str] = set()
    deleted: set[str] = set()
    new_history_id = start_history_id
    page_token = None
    while True:
        try:
            resp = (
                service.users()
                .history()
                .list(
                    userId="me",
                    startHistoryId=start_history_id,
                    historyTypes=["messageAdded", "messageDeleted"],
                    pageToken=page_token,
                    maxResults=500,
                )
                .execute()
            )
        except HttpError as e:
            if e.resp.status == 404:
                raise HistoryExpiredError(start_history_id) from e
            raise
        new_history_id = str(resp.get("historyId", new_history_id))
        for record in resp.get("history", []):
            for item in record.get("messagesAdded", []):
                added.add(item["message"]["id"])
            for item in record.get("messagesDeleted", []):
                deleted.add(item["message"]["id"])
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    # A message added then deleted within the window needs no work.
    both = added & deleted
    return added - both, deleted, new_history_id
