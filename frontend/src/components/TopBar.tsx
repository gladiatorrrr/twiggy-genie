import { useEffect, useRef, useState, type MouseEvent as ReactMouseEvent } from "react";
import { Link, useNavigate } from "react-router";
import { ChevronDown, LogOut, MapPin, MessageSquarePlus, ReceiptText, ShieldCheck, ShoppingBag, User as UserIcon } from "lucide-react";

import { ALLERGEN_LABELS, DIET_LABELS, type User } from "../lib/api";
import { useAuth } from "../lib/auth";
import { describeRules, type ChatRules } from "../lib/chat";
import { rupees } from "../lib/format";
import { leaveSavedChat } from "../lib/history";
import { Logo } from "./Logo";
import { RulesPanel } from "./RulesPanel";
import { Tabs } from "./Tabs";

/** Closes on Escape and on a click outside the element. */
function useDismiss(open: boolean, close: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  const closeRef = useRef(close);
  closeRef.current = close;
  useEffect(() => {
    if (!open) return;
    const onEvent = (event: MouseEvent | KeyboardEvent) => {
      if (event instanceof KeyboardEvent ? event.key === "Escape" : !ref.current?.contains(event.target as Node))
        closeRef.current();
    };
    document.addEventListener("mousedown", onEvent);
    document.addEventListener("keydown", onEvent);
    return () => {
      document.removeEventListener("mousedown", onEvent);
      document.removeEventListener("keydown", onEvent);
    };
  }, [open]);
  return ref;
}

interface BadgesProps {
  user: User;
  chatRules?: ChatRules | null;
  busy?: boolean;
  onSend?: (text: string) => void;
}

/** What every order is checked against. Each badge opens the panel that explains them. */
export function DietBadges({ user, chatRules, busy, onSend }: BadgesProps) {
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLElement | null>(null);
  const close = () => {
    setOpen(false);
    opener.current?.focus();
  };
  const ref = useDismiss(open, close);
  const allergies = [...user.allergens.map((a) => ALLERGEN_LABELS[a] ?? a), ...user.other_allergens];
  const inChat = describeRules(chatRules ?? null);
  const badge = {
    type: "button" as const,
    "aria-haspopup": "dialog" as const,
    "aria-expanded": open,
    onClick: (event: ReactMouseEvent<HTMLButtonElement>) => {
      opener.current = event.currentTarget;
      setOpen(!open);
    },
  };
  return (
    <div className="badges-wrap" ref={ref}>
      <div className="badges" role="group" aria-label="Your diet and allergies">
        <button {...badge} className={`badge-diet diet-${user.diet}`}>
          {DIET_LABELS[user.diet]}
        </button>
        {allergies.length > 0 && (
          <button {...badge} className="badge-allergy" title="Allergies in your profile">
            <ShieldCheck size={13} aria-hidden="true" /> No {allergies.join(", ")}
          </button>
        )}
        {inChat && (
          <button {...badge} className="badge-allergy badge-chat" title="Said in this chat">
            <ShieldCheck size={13} aria-hidden="true" /> This chat: {inChat}
          </button>
        )}
      </div>
      {open && <RulesPanel user={user} chatRules={chatRules} busy={busy} onSend={onSend} onClose={close} />}
    </div>
  );
}

/** Signs out, then replaces the page so Back cannot show a signed-in screen. */
export function useSignOut() {
  const { signOut } = useAuth();
  const navigate = useNavigate();
  return () => {
    signOut();
    navigate("/login", { replace: true });
  };
}

export function TopBar({
  cartCount,
  onCart,
  onNewChat,
  onHome,
  chatRules,
  busy,
  onSend,
}: {
  cartCount?: number;
  onCart?: () => void;
  onNewChat?: () => void;
  /** The chat page puts its chat away itself; other pages put the saved one away. */
  onHome?: () => void;
  chatRules?: ChatRules | null;
  busy?: boolean;
  onSend?: (text: string) => void;
}) {
  const { user } = useAuth();
  const signOut = useSignOut();
  const [open, setOpen] = useState(false);
  const menuRef = useDismiss(open, () => setOpen(false));

  if (!user) return null;
  const name = user.is_guest ? "Guest" : user.name;
  return (
    <header className="topbar">
      <Link
        to="/home"
        className="topbar-logo"
        aria-label="Twiggy Genie, home"
        onClick={onHome ?? (() => leaveSavedChat(user.id))}
      >
        <Logo />
      </Link>
      <Link to="/profile#address" className="location" title="Change your delivery address in your profile">
        <MapPin size={16} aria-hidden="true" />
        <span>
          <strong>{user.city}</strong>
          <small>{user.address_line}</small>
        </span>
      </Link>
      <DietBadges user={user} chatRules={chatRules} busy={busy} onSend={onSend} />
      <Tabs />
      <nav className="topbar-actions" aria-label="Account">
        {onNewChat && (
          <button type="button" className="icon-button labelled" onClick={onNewChat} aria-label="New chat">
            <MessageSquarePlus size={18} aria-hidden="true" />
            <span>New chat</span>
          </button>
        )}
        {onCart && (
          <button type="button" className="icon-button labelled cart-toggle" aria-label={`Cart, ${cartCount ?? 0} items`} onClick={onCart}>
            <ShoppingBag size={18} aria-hidden="true" />
            <span>Cart</span>
            {(cartCount ?? 0) > 0 && <span className="count">{cartCount}</span>}
          </button>
        )}
        <div className="menu" ref={menuRef}>
          <button
            type="button"
            className="avatar-button"
            aria-haspopup="menu"
            aria-expanded={open}
            aria-label={`Account menu for ${name}`}
            onClick={() => setOpen(!open)}
          >
            <span className="avatar" aria-hidden="true">
              {name.slice(0, 1).toUpperCase()}
            </span>
            <ChevronDown size={14} aria-hidden="true" />
          </button>
          {open && (
            <div className="menu-list" role="menu">
              <div className="menu-who">
                <strong>{name}</strong>
                <small>
                  {DIET_LABELS[user.diet]} · {user.city}
                  {user.default_budget ? ` · ${rupees(user.default_budget)}` : ""}
                </small>
              </div>
              <Link role="menuitem" to="/profile" className="menu-item" onClick={() => setOpen(false)}>
                <UserIcon size={16} aria-hidden="true" /> Profile
              </Link>
              <Link role="menuitem" to="/orders" className="menu-item" onClick={() => setOpen(false)}>
                <ReceiptText size={16} aria-hidden="true" /> Orders
              </Link>
              <button role="menuitem" type="button" className="menu-item" onClick={signOut}>
                <LogOut size={16} aria-hidden="true" /> Sign out
              </button>
            </div>
          )}
        </div>
      </nav>
    </header>
  );
}
