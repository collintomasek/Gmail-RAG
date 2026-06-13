"""Turn a raw Gmail API message payload into clean text + metadata."""
import base64
import re
from html.parser import HTMLParser


class _HTMLToText(HTMLParser):
    _SKIP = {"script", "style", "head"}
    _BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "blockquote"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self._SKIP:
            self._skip_depth += 1
        elif tag in self._BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self._SKIP and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data):
        if not self._skip_depth:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    p = _HTMLToText()
    p.feed(html)
    return "".join(p.parts)


def _decode(data: str) -> str:
    return base64.urlsafe_b64decode(data.encode()).decode("utf-8", errors="replace")


def _walk_parts(payload: dict) -> tuple[str | None, str | None]:
    """Depth-first search for the best body: (text_plain, text_html)."""
    plain = html = None
    stack = [payload]
    while stack:
        part = stack.pop()
        mime = part.get("mimeType", "")
        data = part.get("body", {}).get("data")
        if data:
            if mime == "text/plain" and plain is None:
                plain = _decode(data)
            elif mime == "text/html" and html is None:
                html = _decode(data)
        stack.extend(part.get("parts", []))
    return plain, html


_QUOTE_HEADER = re.compile(
    r"^On .{0,120}wrote:\s*$|^-{2,}\s*Original Message\s*-{2,}|^From:\s.+@",
    re.IGNORECASE,
)


def strip_quoted_replies(text: str) -> str:
    """Cut the email at the first quoted-reply marker; drop '>' quote lines."""
    lines = []
    for line in text.splitlines():
        if _QUOTE_HEADER.match(line.strip()):
            break
        if line.lstrip().startswith(">"):
            continue
        lines.append(line)
    cleaned = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def parse_message(msg: dict) -> dict:
    """Extract clean text and metadata from a messages.get(format='full') result."""
    headers = {
        h["name"].lower(): h["value"]
        for h in msg.get("payload", {}).get("headers", [])
    }
    plain, html = _walk_parts(msg.get("payload", {}))
    body = plain if plain else (html_to_text(html) if html else "")
    body = strip_quoted_replies(body)
    return {
        "message_id": msg["id"],
        "thread_id": msg.get("threadId", ""),
        "subject": headers.get("subject", "(no subject)"),
        "sender": headers.get("from", ""),
        "date": headers.get("date", ""),
        "internal_ts": int(msg.get("internalDate", 0)) // 1000,
        "body": body,
    }
