import { ApiError, type Order } from "./api";
import type { SSEEvent } from "./sse";
import { trackOrder, type TrackState } from "./tracking";

const status = (s: string): SSEEvent => ({ event: "status", data: JSON.stringify({ id: "o1", status: s }) });
const end = (reason: string): SSEEvent => ({ event: "end", data: JSON.stringify({ reason }) });

/** Each connection plays the next script: a list of events, or an error to throw. */
function scripted(scripts: (SSEEvent[] | Error)[]) {
  let calls = 0;
  const connect = async function* () {
    const script = scripts[calls++];
    if (!script) return new Promise<never>(() => undefined); // nothing more: hang
    if (script instanceof Error) throw script;
    yield* script;
  };
  return { connect, calls: () => calls };
}

async function track(scripts: (SSEEvent[] | Error)[]) {
  const { connect, calls } = scripted(scripts);
  const statuses: string[] = [];
  const states: TrackState[] = [];
  const waits: number[] = [];
  let finished!: () => void;
  const settled = new Promise<void>((resolve) => (finished = resolve));
  const stop = trackOrder("o1", {
    connect,
    sleep: async (ms) => void waits.push(ms),
    onStatus: (order: Order) => statuses.push(order.status),
    onState: (state) => {
      states.push(state);
      if (state === "done" || state === "error") finished();
    },
  });
  await Promise.race([settled, new Promise((resolve) => setTimeout(resolve, 50))]);
  stop();
  return { statuses, states, waits, calls: calls() };
}

describe("trackOrder", () => {
  it("reconnects at once after a planned end, and stops when the order is final", async () => {
    const result = await track([
      [status("PLACED"), end("reconnect")],
      [status("ACCEPTED"), status("PREPARING"), end("reconnect")],
      [status("PREPARING"), status("DELIVERED"), end("final")],
    ]);
    expect(result.statuses).toEqual(["PLACED", "ACCEPTED", "PREPARING", "PREPARING", "DELIVERED"]);
    expect(result.states.at(-1)).toBe("done");
    expect(result.calls).toBe(3);
    expect(result.waits).toEqual([]); // planned ends need no pause
  });

  it("retries a dropped connection with a growing pause", async () => {
    const result = await track([
      new ApiError(0, "NETWORK_ERROR", "offline"),
      new ApiError(503, "ERROR", "unavailable"),
      [status("PLACED")], // closed without an end event: a drop
      [status("DELIVERED"), end("final")],
    ]);
    expect(result.waits).toEqual([1000, 2000, 1000]); // a status in between resets the pause
    expect(result.states).toContain("reconnecting");
    expect(result.states.at(-1)).toBe("done");
  });

  it("gives up for good on 404", async () => {
    const result = await track([new ApiError(404, "ORDER_NOT_FOUND", "No such order")]);
    expect(result.states.at(-1)).toBe("error");
    expect(result.calls).toBe(1);
  });

  it("stops when asked", async () => {
    const result = await track([[status("PLACED")], [status("PLACED")]]);
    expect(result.statuses[0]).toBe("PLACED");
    expect(result.states).not.toContain("done");
  });
});
