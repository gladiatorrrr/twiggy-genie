"""Server-sent events: the text format both streaming endpoints write."""

import json

STREAM_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


def sse(event_type: str, data: dict, event_id: str | None = None) -> str:
    head = f"id: {event_id}\n" if event_id else ""
    body = json.dumps(data, ensure_ascii=False, default=str)
    return f"{head}event: {event_type}\ndata: {body}\n\n"


PING = ": ping\n\n"  # a comment line: clients ignore it, proxies see the stream is alive
