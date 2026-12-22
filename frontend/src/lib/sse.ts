/**
 * Server-sent events over fetch.
 *
 * The browser's EventSource cannot send an Authorization header or a POST body, and both Genie
 * (POST /api/genie/chat) and order tracking need the bearer token. So this reads the response
 * body as a stream and parses the event-stream format itself, following the WHATWG spec:
 * lines end with \n, \r\n or \r; a blank line ends an event; lines starting with ":" are
 * comments (keep-alive pings); "data" lines are joined with \n.
 */

export interface SSEEvent {
  event: string;
  data: string;
  id?: string;
}

export class SSEParser {
  private buffer = "";
  private event = "";
  private data: string[] = [];
  private id: string | undefined;

  /** Feed decoded text; returns the events completed by it. */
  feed(text: string): SSEEvent[] {
    this.buffer += text;
    const done: SSEEvent[] = [];
    for (;;) {
      const match = /\r\n|\r|\n/.exec(this.buffer);
      if (!match) break;
      // A \r at the very end may be the first half of a \r\n split across two chunks.
      if (match[0] === "\r" && match.index === this.buffer.length - 1) break;
      const line = this.buffer.slice(0, match.index);
      this.buffer = this.buffer.slice(match.index + match[0].length);
      const event = this.line(line);
      if (event) done.push(event);
    }
    return done;
  }

  /** The stream ended. A last \r ends its line after all; an event still without its closing
   * blank line is dropped, as the spec says. */
  end(): SSEEvent[] {
    const done: SSEEvent[] = [];
    if (this.buffer.endsWith("\r")) {
      const event = this.line(this.buffer.slice(0, -1));
      if (event) done.push(event);
    }
    this.buffer = "";
    this.event = "";
    this.data = [];
    return done;
  }

  private line(line: string): SSEEvent | null {
    if (line === "") {
      if (this.data.length === 0 && !this.event) return null;
      const event = { event: this.event || "message", data: this.data.join("\n"), id: this.id };
      this.event = "";
      this.data = [];
      return event;
    }
    if (line.startsWith(":")) return null;
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "event") this.event = value;
    else if (field === "data") this.data.push(value);
    else if (field === "id") this.id = value;
    return null;
  }
}

/** Read a response body as events. UTF-8 is decoded in streaming mode, so a ₹ split across
 * two network chunks still comes out whole. */
export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<SSEEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  const parser = new SSEParser();
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      yield* parser.feed(decoder.decode(value, { stream: true }));
    }
    yield* parser.feed(decoder.decode());
    yield* parser.end();
  } finally {
    reader.releaseLock();
  }
}

/** Parse an event's JSON data, or null if it is not JSON. */
export function json<T>(event: SSEEvent): T | null {
  try {
    return JSON.parse(event.data) as T;
  } catch {
    return null;
  }
}
