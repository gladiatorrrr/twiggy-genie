import { readEvents, SSEParser } from "./sse";

const feedAll = (chunks: string[]) => {
  const parser = new SSEParser();
  return chunks.flatMap((chunk) => parser.feed(chunk));
};

describe("SSEParser", () => {
  it("parses one event", () => {
    expect(feedAll(['event: text\ndata: {"delta":"hi"}\n\n'])).toEqual([
      { event: "text", data: '{"delta":"hi"}', id: undefined },
    ]);
  });

  it("joins an event split across any chunk boundary", () => {
    const text = 'event: cart\ndata: {"total":343}\n\nevent: done\ndata: {}\n\n';
    for (let cut = 1; cut < text.length; cut++) {
      const events = feedAll([text.slice(0, cut), text.slice(cut)]);
      expect(events.map((e) => e.event)).toEqual(["cart", "done"]);
      expect(events[0].data).toBe('{"total":343}');
    }
  });

  it("handles several events in one chunk", () => {
    const events = feedAll(["event: a\ndata: 1\n\nevent: b\ndata: 2\n\nevent: c\ndata: 3\n\n"]);
    expect(events.map((e) => [e.event, e.data])).toEqual([["a", "1"], ["b", "2"], ["c", "3"]]);
  });

  it("accepts CRLF and CR line endings, even a CRLF split in two", () => {
    expect(feedAll(["event: a\r\ndata: 1\r\n\r\n"])[0]).toMatchObject({ event: "a", data: "1" });
    const parser = new SSEParser();
    expect(parser.feed("event: b\rdata: 2\r\r")).toEqual([]); // the last \r may start a \r\n
    expect(parser.end()).toEqual([{ event: "b", data: "2", id: undefined }]);
    const split = feedAll(["event: c\r", "\ndata: 3\r", "\n\r", "\n"]);
    expect(split).toHaveLength(1);
    expect(split[0]).toMatchObject({ event: "c", data: "3" });
  });

  it("ignores comments such as keep-alive pings", () => {
    expect(feedAll([": ping\n\n", "event: status\n: inside\ndata: x\n\n"])).toEqual([
      { event: "status", data: "x", id: undefined },
    ]);
  });

  it("joins data lines, keeps the id, and defaults the event name", () => {
    const [event] = feedAll(["id: PLACED\ndata: one\ndata: two\n\n"]);
    expect(event).toEqual({ event: "message", data: "one\ntwo", id: "PLACED" });
  });

  it("strips only one space after the colon", () => {
    expect(feedAll(["data:  two spaces\n\n"])[0].data).toBe(" two spaces");
    expect(feedAll(["data:none\n\n"])[0].data).toBe("none");
  });

  it("drops an event the stream cut off before its blank line", () => {
    const parser = new SSEParser();
    expect(parser.feed("event: text\ndata: partial")).toEqual([]);
    parser.end();
    expect(parser.feed("\n\n")).toEqual([]);
  });
});

describe("readEvents", () => {
  const body = (chunks: Uint8Array[]) =>
    new ReadableStream<Uint8Array>({
      start(controller) {
        chunks.forEach((chunk) => controller.enqueue(chunk));
        controller.close();
      },
    });

  it("decodes a ₹ split between two network chunks", async () => {
    const bytes = new TextEncoder().encode('event: text\ndata: {"delta":"₹343"}\n\n');
    const rupee = bytes.indexOf(0xe2); // the first of ₹'s three bytes
    const events = [];
    for await (const event of readEvents(body([bytes.slice(0, rupee + 1), bytes.slice(rupee + 1)]))) {
      events.push(event);
    }
    expect(JSON.parse(events[0].data)).toEqual({ delta: "₹343" });
  });
});
