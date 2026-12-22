import { useEffect, useState } from "react";
import { Link } from "react-router";
import {
  Bike,
  ChefHat,
  CircleCheck,
  CircleX,
  Clock,
  House,
  MapPin,
  Receipt,
  ReceiptIndianRupee,
  RotateCw,
  ShieldCheck,
  Store,
  TriangleAlert,
} from "lucide-react";

import type { Order, OrderStatus } from "../lib/api";
import type { ChatError, ConfirmNeeded, PlacedOrder, Preview } from "../lib/chat";
import { ACK_LABELS, rupees, STATUS_LABELS, time } from "../lib/format";
import { ALLERGEN_NOTE } from "../lib/results";
import { trackOrder, type TrackState } from "../lib/tracking";

/** "2 x Paneer Tikka [D0101]" -> its parts, only for display. */
export function previewLine(item: string): { quantity: string; name: string; id: string } {
  const match = /^(\d+)\s*[x×]\s*(.+?)(?:\s*\[(\w+)\])?$/.exec(item.trim());
  return match ? { quantity: match[1], name: match[2], id: match[3] ?? "" } : { quantity: "", name: item, id: "" };
}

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
    <section className={`card checkout ${active ? "" : "card-inactive"}`} aria-label="Order preview">
      <header className="card-head">
        <span className="card-kicker">
          <ReceiptIndianRupee size={14} aria-hidden="true" /> Checkout
        </span>
        {preview.restaurant && (
          <h3>
            <Store size={17} aria-hidden="true" /> {preview.restaurant}
          </h3>
        )}
      </header>
      <ul className="bill-items">
        {preview.items.map((item) => {
          const line = previewLine(item);
          return (
            <li key={item}>
              {line.quantity && <span className="qty">{line.quantity}×</span>}
              <span>{line.name}</span>
              {line.id && <small className="muted">{line.id}</small>}
            </li>
          );
        })}
      </ul>
      <dl className="bill">
        <div className="bill-total">
          <dt>To pay</dt>
          <dd className="total">{rupees(preview.total)}</dd>
        </div>
        {preview.eta_minutes ? (
          <div>
            <dt>
              <Clock size={14} aria-hidden="true" /> Arrives in
            </dt>
            <dd>about {preview.eta_minutes} min</dd>
          </div>
        ) : null}
        {preview.delivery_address && (
          <div>
            <dt>
              <MapPin size={14} aria-hidden="true" /> Deliver to
            </dt>
            <dd>{preview.delivery_address}</dd>
          </div>
        )}
      </dl>
      {preview.warnings.map((warning) => (
        <p key={warning.code} className="note note-warn">
          <TriangleAlert size={15} aria-hidden="true" /> {warning.message}
        </p>
      ))}
      {preview.required_acknowledgements.length > 0 && (
        <p className="note note-warn">
          This order is {preview.required_acknowledgements.map((a) => ACK_LABELS[a] ?? a).join(" and ")}, so
          Genie will ask you once more before placing it.
        </p>
      )}
      <p className="allergen-note">
        <ShieldCheck size={13} aria-hidden="true" /> {ALLERGEN_NOTE}
      </p>
      {active ? (
        <div className="card-actions sticky-actions">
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
        <span className="card-kicker">
          <TriangleAlert size={14} aria-hidden="true" /> One more check
        </span>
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
const STEP_ICONS: Record<OrderStatus, typeof Receipt> = {
  PLACED: ReceiptIndianRupee,
  ACCEPTED: Store,
  PREPARING: ChefHat,
  OUT_FOR_DELIVERY: Bike,
  DELIVERED: House,
  CANCELLED: CircleX,
};
const STEP_SHORT: Record<OrderStatus, string> = {
  PLACED: "Placed",
  ACCEPTED: "Accepted",
  PREPARING: "Preparing",
  OUT_FOR_DELIVERY: "Out for delivery",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};

const TRACK_NOTES: Partial<Record<TrackState, string>> = {
  connecting: "Connecting…",
  live: "Live",
  reconnecting: "Reconnecting…",
  done: "",
};

/** "12:05" left until the estimate, or null once it has passed. */
export function countdown(until: string | null | undefined, now: number): string | null {
  if (!until) return null;
  const seconds = Math.round((new Date(until).getTime() - now) / 1000);
  if (!Number.isFinite(seconds) || seconds <= 0) return null;
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${String(seconds % 60).padStart(2, "0")}`;
}

/** A placed order, with its status pushed live from the server. */
export function OrderCard({ placed, showLink = true }: { placed: PlacedOrder; showLink?: boolean }) {
  const [order, setOrder] = useState<Order | null>(null);
  const [state, setState] = useState<TrackState>("connecting");
  const [problem, setProblem] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());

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
  const finished = status === "DELIVERED" || status === "CANCELLED";
  useEffect(() => {
    if (finished) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [finished]);

  const timeline = order?.timeline ?? [];
  const cancelled = status === "CANCELLED";
  const steps = cancelled ? timeline.map((step) => step.status) : STEPS;
  const index = Math.max(0, steps.indexOf(status));
  const progress = cancelled ? 100 : (index / (STEPS.length - 1)) * 100;
  const left = finished ? null : countdown(order?.estimated_delivery_at, now);
  const restaurant = order?.restaurant_name ?? placed.restaurant_name;
  const total = order?.total ?? placed.total;
  return (
    <section className={`card order ${cancelled ? "order-cancelled" : ""}`} aria-label="Order tracking">
      <header className="card-head order-head">
        <div>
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
            {[
              restaurant,
              total ? rupees(total) : null,
              order?.estimated_delivery_at && !finished ? `arriving by ${time(order.estimated_delivery_at)}` : null,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
        {left && (
          <div className="countdown" aria-label={`About ${left} minutes left`}>
            <strong>{left}</strong>
            <small>min left</small>
          </div>
        )}
        {status === "DELIVERED" && <CircleCheck className="done-icon" size={36} aria-hidden="true" />}
      </header>
      <div
        className="progress"
        role="progressbar"
        aria-label="Delivery progress"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(progress)}
      >
        <span style={{ width: `${progress}%` }} />
        {status === "OUT_FOR_DELIVERY" && (
          <Bike className="rider" size={20} aria-hidden="true" style={{ left: `${progress}%` }} />
        )}
      </div>
      <ol className="stepper">
        {steps.map((step) => {
          const at = timeline.find((s) => s.status === step);
          const reached = at?.reached ?? step === "PLACED";
          const Icon = STEP_ICONS[step];
          return (
            <li key={step} className={`${reached ? "reached" : ""} ${step === status ? "current" : ""}`}>
              <span className="step-icon">
                <Icon size={16} aria-hidden="true" />
              </span>
              <span className="step-label">{STEP_SHORT[step]}</span>
              {at && <span className="step-time">{reached ? time(at.at) : `~${time(at.at)}`}</span>}
            </li>
          );
        })}
      </ol>
      {problem && <p className="note note-error">{problem}</p>}
      {showLink && (
        <Link className="text-link small" to={`/orders/${placed.order_id}`}>
          Open tracking page
        </Link>
      )}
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
  const busy = error.code === "GENIE_BUSY" || error.code === "GENIE_QUOTA_EXHAUSTED";
  return (
    <div className={`note ${busy ? "note-busy" : "note-error"}`} role="alert">
      <TriangleAlert size={16} aria-hidden="true" />
      <p>{error.message}</p>
      {error.retryable && onRetry && (
        <button type="button" className="button small" disabled={wait > 0} onClick={onRetry}>
          <RotateCw size={14} aria-hidden="true" /> {wait > 0 ? `Try again in ${wait}s` : "Try again"}
        </button>
      )}
    </div>
  );
}
