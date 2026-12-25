import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { ShieldCheck, X } from "lucide-react";

import { ALLERGEN_LABELS, DIET_LABELS, type Diet, type User } from "../lib/api";
import type { ChatRules } from "../lib/chat";
import { rupees } from "../lib/format";

const allergenName = (allergen: string) => ALLERGEN_LABELS[allergen] ?? allergen;

interface Rule {
  key: string;
  label: string;
  question: string;
  yes: string;
  /** The chat message that takes the rule back. Genie's code answers it, without the model. */
  message: string;
}

export function chatRuleList(rules: ChatRules | null | undefined): Rule[] {
  if (!rules) return [];
  const list: Rule[] = [...rules.allergens, ...rules.other_allergens].map((allergen) => {
    const name = allergenName(allergen).toLowerCase();
    return {
      key: allergen,
      label: `No ${name}`,
      question: `Stop avoiding ${name} in this chat? Genie may then offer dishes with it.`,
      yes: `Yes, I'm not allergic to ${name}`,
      message: `I'm not allergic to ${name}`,
    };
  });
  if (rules.diet) {
    const diet = DIET_LABELS[rules.diet as Diet] ?? rules.diet;
    list.push({
      key: "diet",
      label: `${diet} only`,
      question: `Stop keeping to ${diet.toLowerCase()} dishes in this chat? Your profile's diet still applies.`,
      yes: "Yes, remove it",
      message: `Remove the ${rules.diet} diet from this chat`,
    });
  }
  if (rules.max_total) {
    list.push({
      key: "limit",
      label: `Total up to ${rupees(rules.max_total)}`,
      question: `Remove the ${rupees(rules.max_total)} limit from this chat?`,
      yes: "Yes, remove it",
      message: "Remove the total limit from this chat",
    });
  }
  return list;
}

/** Explains the header's badges. Chat rules can be taken back here, after a second question. */
export function RulesPanel({
  user,
  chatRules,
  busy = false,
  onSend,
  onClose,
}: {
  user: User;
  chatRules?: ChatRules | null;
  busy?: boolean;
  onSend?: (text: string) => void;
  onClose: () => void;
}) {
  const [asking, setAsking] = useState<string | null>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => closeRef.current?.focus(), []);
  const allergies = [...user.allergens.map(allergenName), ...user.other_allergens];
  const rules = chatRuleList(chatRules);
  const inProfile = (key: string) => user.allergens.includes(key) || user.other_allergens.includes(key);
  return (
    <div className="rules-panel" role="dialog" aria-label="What Genie checks">
      <div className="rules-head">
        <h2>
          <ShieldCheck size={17} aria-hidden="true" /> What Genie checks
        </h2>
        <button ref={closeRef} type="button" className="icon-button" aria-label="Close" onClick={onClose}>
          <X size={18} aria-hidden="true" />
        </button>
      </div>
      <section>
        <h3>From your profile</h3>
        <p>
          <strong>{DIET_LABELS[user.diet]}</strong>
          {allergies.length > 0 ? ` · no ${allergies.join(", ").toLowerCase()}` : " · no allergies"}
        </p>
        <p className="muted small">Twiggy's code checks these on every search, cart and order, in every chat.</p>
        <Link to="/profile" className="text-link small" onClick={onClose}>
          Change my profile
        </Link>
      </section>
      {rules.length > 0 && (
        <section>
          <h3>Only in this chat</h3>
          <p className="muted small">You said these here. They are checked like your profile until this chat ends.</p>
          <ul className="rules-list">
            {rules.map((rule) => (
              <li key={rule.key}>
                <div className="rule-row">
                  <span>{rule.label}</span>
                  {onSend && asking !== rule.key && (
                    <button
                      type="button"
                      className="button small"
                      aria-label={`Remove: ${rule.label}`}
                      disabled={busy}
                      onClick={() => setAsking(rule.key)}
                    >
                      Remove
                    </button>
                  )}
                </div>
                {asking === rule.key && (
                  <div className="rule-ask" role="group" aria-label={rule.question}>
                    <p>{rule.question}</p>
                    {inProfile(rule.key) && <p className="muted small">It is also in your profile, so it stays blocked.</p>}
                    <div className="rule-actions">
                      <button
                        type="button"
                        className="button warn small"
                        autoFocus
                        disabled={busy}
                        onClick={() => {
                          onClose();
                          onSend?.(rule.message);
                        }}
                      >
                        {rule.yes}
                      </button>
                      <button type="button" className="button small" onClick={() => setAsking(null)}>
                        Keep it
                      </button>
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
