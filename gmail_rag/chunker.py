"""Split a parsed email into embedding-sized chunks."""
from . import config


def chunk_email(parsed: dict) -> list[dict]:
    """Return [{id, text, metadata}, ...] for one parsed email.

    The subject is prepended to every chunk so retrieval works even when
    the matching chunk is deep in the body.
    """
    header = f"Subject: {parsed['subject']}\nFrom: {parsed['sender']}\n\n"
    body = parsed["body"] or "(empty body)"
    size, overlap = config.CHUNK_SIZE, config.CHUNK_OVERLAP

    pieces: list[str] = []
    start = 0
    while start < len(body):
        end = start + size
        if end < len(body):
            # prefer to break on a paragraph/sentence boundary near the end
            window = body[start:end]
            cut = max(window.rfind("\n\n"), window.rfind(". "))
            if cut > size // 2:
                end = start + cut + 1
        pieces.append(body[start:end].strip())
        if end >= len(body):
            break
        start = max(end - overlap, start + 1)

    metadata = {
        "message_id": parsed["message_id"],
        "thread_id": parsed["thread_id"],
        "subject": parsed["subject"][:300],
        "sender": parsed["sender"][:300],
        "date": parsed["date"][:100],
        "internal_ts": parsed["internal_ts"],
    }
    return [
        {
            "id": f"{parsed['message_id']}_{i}",
            "text": header + piece,
            "metadata": {**metadata, "chunk": i},
        }
        for i, piece in enumerate(pieces)
        if piece
    ]
