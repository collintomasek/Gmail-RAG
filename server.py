"""
Local web UI for Gmail RAG.

  python server.py          starts on http://localhost:5050
  python server.py --port 8080
"""
import argparse
import os
import re
import time
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from gmail_rag.indexer import search

COUNT_PATTERNS = re.compile(
    r"\b(how many|count|number of|total number|tally)\b", re.IGNORECASE
)

app = Flask(__name__, template_folder="templates")
TEMPLATES = Path(__file__).parent / "templates"


def is_count_query(query: str) -> bool:
    return bool(COUNT_PATTERNS.search(query))


def extract_gmail_search_query(query: str) -> str:
    """Use Claude Haiku to convert a natural language question to a Gmail search string."""
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        return COUNT_PATTERNS.sub("", query).strip()
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)
        msg = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=50,
            system=(
                "Convert the user's question into a Gmail search query string. "
                "Return ONLY the search query, nothing else. No explanation. "
                "Examples:\n"
                "  'how many newsletters do I have' -> 'newsletter'\n"
                "  'how many single use password emails' -> 'one-time password OR OTP OR \"single use\" OR \"single-use\" password'\n"
                "  'how many emails from Amazon' -> 'from:amazon.com'"
            ),
            messages=[{"role": "user", "content": query}],
        )
        return msg.content[0].text.strip()
    except Exception:
        return COUNT_PATTERNS.sub("", query).strip()


def count_emails(gmail_query: str) -> int:
    """Count emails matching a Gmail search query by paginating message IDs (no content fetched)."""
    from gmail_rag.auth import gmail_service
    service = gmail_service()
    total = 0
    page_token = None
    while True:
        resp = (
            service.users()
            .messages()
            .list(userId="me", q=gmail_query, pageToken=page_token, maxResults=500)
            .execute()
        )
        total += len(resp.get("messages", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return total


def handle_count_query(query: str, top_k: int = 8) -> dict:
    """Route a count question to Gmail API and return a plain-language answer + relevant hits."""
    gmail_query = extract_gmail_search_query(query)
    count = count_emails(gmail_query)
    if count == 0:
        summary = "No emails matched '{}' in your inbox.".format(gmail_query)
    elif count == 1:
        summary = "You have 1 email matching '{}' in your inbox.".format(gmail_query)
    else:
        summary = "You have {:,} emails matching '{}' in your inbox.".format(count, gmail_query)
    hits = search(query, top_k=top_k)
    for h in hits:
        h["score"] = float(h["score"])
    return {"hits": hits, "summary": summary, "count": count, "gmail_query": gmail_query}


def summarize(query, hits):
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        return ""
    try:
        import anthropic
        snippets = []
        for i, h in enumerate(hits, 1):
            m = h["metadata"]
            body = h["text"].split("\n\n", 1)[-1][:600]
            snippets.append(
                "[{}] From: {} | Subject: {} | Date: {}\n{}".format(
                    i, m["sender"], m["subject"], m["date"], body
                )
            )
        context = "\n\n---\n\n".join(snippets)
        client = anthropic.Anthropic(api_key=api_key)
        msg = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=300,
            system=(
                "You are a helpful assistant summarizing a person's email inbox. "
                "Based only on the email excerpts provided, give a concise 2-3 sentence "
                "answer to the user's question. If the emails do not contain a clear answer, "
                "say so briefly. Do not make things up."
            ),
            messages=[
                {
                    "role": "user",
                    "content": "Question: {}\n\nRelevant emails:\n\n{}".format(query, context),
                }
            ],
        )
        return msg.content[0].text
    except Exception as e:
        return "(Summary unavailable: {})".format(e)


@app.route("/")
def index():
    return send_from_directory(TEMPLATES, "index.html")


@app.route("/search", methods=["POST"])
def search_endpoint():
    body = request.get_json(force=True)
    query = (body.get("query") or "").strip()
    top_k = int(body.get("top_k") or 8)
    if not query:
        return jsonify({"error": "empty query", "hits": [], "summary": ""})
    t0 = time.time()
    try:
        if is_count_query(query):
            result = handle_count_query(query, top_k=top_k)
        else:
            hits = search(query, top_k=top_k)
            for h in hits:
                h["score"] = float(h["score"])
            summary = summarize(query, hits)
            result = {"hits": hits, "summary": summary}
    except Exception as e:
        return jsonify({"error": str(e), "hits": [], "summary": ""})
    ms = round((time.time() - t0) * 1000)
    result["ms"] = ms
    return jsonify(result)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=5050)
    args = ap.parse_args()
    print("Open http://localhost:{} in your browser".format(args.port))
    app.run(port=args.port, debug=False)
