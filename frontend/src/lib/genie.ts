import { ApiError, stream } from "./api";
import type { Action } from "./chat";

/** Send one message to Genie and turn its event stream into chat actions. */
export async function sendToGenie(
  conversationId: string | null,
  message: string,
  dispatch: (action: Action) => void,
  signal?: AbortSignal,
): Promise<void> {
  const body = JSON.stringify(conversationId ? { conversation_id: conversationId, message } : { message });
  try {
    for await (const event of stream("/api/genie/chat", { method: "POST", body, signal })) {
      dispatch({ type: "event", event });
    }
  } catch (error) {
    if ((error as Error).name === "AbortError") return;
    if (error instanceof ApiError) {
      dispatch({ type: "fail", code: error.code, message: error.message, retryAfter: error.retryAfterSeconds });
      return;
    }
    dispatch({ type: "fail", code: "NETWORK_ERROR", message: "Something went wrong. Try again." });
    return;
  }
  dispatch({ type: "ended" }); // a stream that stops without "done" was cut off
}
