/**
 * Live order tracking: GET /api/orders/{id}/events, reconnecting until the order is finished.
 *
 * Each stream ends after about 50 seconds (Vercel limits how long a function runs) with
 * end: "reconnect", and the next connection starts with the current status, so nothing is missed.
 * A dropped connection is retried with a growing pause; a 404 or 401 stops for good.
 */

import { ApiError, stream, type Order } from "./api";
import { json, type SSEEvent } from "./sse";

export type TrackState = "connecting" | "live" | "reconnecting" | "done" | "error";

export interface TrackOptions {
  onStatus: (order: Order) => void;
  onState: (state: TrackState, message?: string) => void;
  connect?: (orderId: string, signal: AbortSignal) => AsyncIterable<SSEEvent>;
  sleep?: (ms: number, signal: AbortSignal) => Promise<void>;
  maxBackoffMs?: number;
}

const defaultConnect = (orderId: string, signal: AbortSignal) =>
  stream(`/api/orders/${encodeURIComponent(orderId)}/events`, { signal });

const defaultSleep = (ms: number, signal: AbortSignal) =>
  new Promise<void>((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener("abort", () => {
      clearTimeout(timer);
      resolve();
    });
  });

const FATAL = new Set([401, 403, 404]);

/** Start tracking. Returns a function that stops it. */
export function trackOrder(orderId: string, options: TrackOptions): () => void {
  const controller = new AbortController();
  const connect = options.connect ?? defaultConnect;
  const sleep = options.sleep ?? defaultSleep;
  const maxBackoff = options.maxBackoffMs ?? 15_000;

  (async () => {
    let failures = 0;
    options.onState("connecting");
    while (!controller.signal.aborted) {
      let reason: string | null = null;
      try {
        for await (const event of connect(orderId, controller.signal)) {
          if (event.event === "status") {
            const order = json<Order>(event);
            if (order) options.onStatus(order);
            failures = 0;
            options.onState("live");
          } else if (event.event === "end") {
            reason = json<{ reason: string }>(event)?.reason ?? null;
          }
        }
      } catch (error) {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && FATAL.has(error.status)) {
          options.onState("error", error.message);
          return;
        }
      }
      if (controller.signal.aborted) return;
      if (reason === "final") {
        options.onState("done");
        return;
      }
      if (reason === "reconnect") continue; // a planned end: reconnect at once
      failures += 1; // dropped or failed
      options.onState("reconnecting");
      await sleep(Math.min(1000 * 2 ** (failures - 1), maxBackoff), controller.signal);
    }
  })();

  return () => controller.abort();
}
