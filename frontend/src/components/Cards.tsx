import { useEffect, useState } from "react";

import type { Order, OrderStatus } from "../lib/api";
import type { ChatError, ConfirmNeeded, PlacedOrder, Preview } from "../lib/chat";
import { ACK_LABELS, rupees, STATUS_LABELS, time } from "../lib/format";
import { trackOrder, type TrackState } from "../lib/tracking";

/** The order preview. Confirm only sends "yes": Genie's code gate decides whether it orders. */
export function PreviewCard({
  preview,
  active,
  busy,
  onConfirm,
  onChange,
}: {
  preview: Preview;
  active: boolean;
  busy: boolean;
  onConfirm: () => void;
  onChange: () => void;
}) {
  return (
    <section className={`card preview ${active ? "" : "card-inactive"}`} aria-label="Order preview">
      <header className="card-head">
        <span className="card-kicker">Order preview</span>
        {preview.restaurant && <h3>{preview.restaurant}</h3>}
      </header>
      <ul className="preview-items">
        {preview.items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
      <dl className="facts">
        <div>
          <dt>Total</dt>
          <dd className="total">{rupees(preview.total)}</dd>
        </div>
        {preview.eta_minutes ? (
          <div>
            <dt>Arrives in</dt>
            <dd>about {preview.eta_minutes} min</dd>
          </div>
        ) : null}
        {preview.delivery_address && (
          <div className="wide">
            <dt>Deliver to</dt>
            <dd>{preview.delivery_address}</dd>
          </div>
        )}
      </dl>
      {preview.warnings.map((warning) => (
        <p key={warning.code} className="note note-warn">
          {warning.message}
        </p>
      ))}
      {preview.required_acknowledgements.length > 0 && (
        <p className="note note-warn">
          This order is {preview.required_acknowledgements.map((a) => ACK_LABELS[a] ?? a).join(" and ")}, so
          Genie will ask you once more before placing it.
        </p>
      )}
      {active ? (
        <div className="card-actions">
          <button type="button" className="button primary" disabled={busy} onClick={onConfirm}>
            Confirm order
          </button>
          <button type="button" className="button ghost" disabled={busy} onClick={onChange}>
            Change something
          </button>
        </div>
      ) : (
        <p className="muted small">This preview is no longer current.</p>
      )}
    </section>
  );
}

/** The second question for a large or over-budget order, written by Genie's code, not the model. */
export function ConfirmCard({
  confirm,
  active,
  busy,
  onConfirm,
  onChange,
}: {
  confirm: ConfirmNeeded;
  active: boolean;
  busy: boolean;
  onConfirm: () => void;
  onChange: () => void;
}) {
  const reasons: string[] = [];
  if (confirm.required_acknowledgements.includes("acknowledge_high_value"))
    reasons.push(`It is above the ${rupees(confirm.high_value_limit)} limit for a single confirmation.`);
  if (confirm.required_acknowledgements.includes("acknowledge_over_budget") && confirm.budget)
    reasons.push(`It is over your budget of ${rupees(confirm.budget)}.`);
  return (
    <section className={`card confirm ${active ? "" : "card-inactive"}`} aria-label="Second confirmation">
      <header className="card-head">
        <span className="card-kicker">One more check</span>
        <h3>Place this order for {rupees(confirm.total)}?</h3>
      </header>
      <ul className="reasons">
        {reasons.map((reason) => (
          <li key={reason}>{reason}</li>
        ))}
      </ul>
      {active ? (
        <div className="card-actions">
          <button type="button" className="button warn" disabled={busy} onClick={onConfirm}>
            Yes, place it for {rupees(confirm.total)}
          </button>
          <button type="button" className="button ghost" disabled={busy} onClick={onChange}>
            Change something
          </button>
        </div>
      ) : (
        <p className="muted small">Answered.</p>
      )}
    </section>
  );
}

const STEPS: OrderStatus[] = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

const TRACK_NOTES: Partial<Record<TrackState, string>> = {
  connecting: "Connecting…",
  live: "Live",
  reconnecting: "Reconnecting…",
  done: "",
};

/** A placed order, with its status pushed live from the server. */
export function OrderCard({ placed }: { placed: PlacedOrder }) {
  const [order, setOrder] = useState<Order | null>(null);
  const [state, setState] = useState<TrackState>("connecting");
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(
    () =>
      trackOrder(placed.order_id, {
        onStatus: setOrder,
        onState: (next, message) => {
          setState(next);
          setProblem(message ?? null);
        },
      }),
    [placed.order_id],
  );

  const status = order?.status ?? (placed.status as OrderStatus);
  const timeline = order?.timeline ?? [];
  const steps = status === "CANCELLED" ? timeline.map((step) => step.status) : STEPS;
  return (
    <section className="card order" aria-label="Order tracking">
      <header className="card-head">
        <span className="card-kicker">
          Order {placed.order_id.slice(0, 8)}
          {TRACK_NOTES[state] && (
            <span className={`live live-${state}`}>
              <i aria-hidden="true" /> {TRACK_NOTES[state]}
            </span>
          )}
        </span>
        <h3>{STATUS_LABELS[status] ?? status}</h3>
        <p className="muted">
          {placed.restaurant_name} · {rupees(placed.total)}
          {order?.estimated_delivery_at && status !== "DELIVERED" ? ` · arriving by ${time(order.estimated_delivery_at)}` : ""}
        </p>
      </header>
      <ol className="timeline">
        {steps.map((step) => {
          const at = timeline.find((s) => s.status === step);
          const reached = at?.reached ?? step === "PLACED";
          return (
            <li key={step} className={`${reached ? "reached" : ""} ${step === status ? "current" : ""}`}>
              <span className="dot" aria-hidden="true" />
              <span className="timeline-label">{STATUS_LABELS[step]}</span>
              {at && <span className="timeline-time">{reached ? time(at.at) : `~${time(at.at)}`}</span>}
            </li>
          );
        })}
      </ol>
      {problem && <p className="note note-error">{problem}</p>}
    </section>
  );
}

export function ErrorNote({ error, onRetry }: { error: ChatError; onRetry?: () => void }) {
  const [wait, setWait] = useState(error.retryAfter && error.retryAfter <= 120 ? error.retryAfter : 0);
  useEffect(() => {
    if (wait <= 0) return;
    const timer = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(timer);
  }, [wait]);
  const busy = error.code === "GENIE_BUSY";
  return (
    <div className={`note ${busy ? "note-busy" : "note-error"}`} role="alert">
      <p>{error.message}</p>
      {error.retryable && onRetry && (
        <button type="button" className="button small" disabled={wait > 0} onClick={onRetry}>
          {wait > 0 ? `Try again in ${wait}s` : "Try again"}
        </button>
      )}
    </div>
  );
}
