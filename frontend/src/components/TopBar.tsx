import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { ChevronDown, LogOut, MapPin, MessageSquarePlus, ShieldCheck, ShoppingBag, User as UserIcon } from "lucide-react";

import { ALLERGEN_LABELS, DIET_LABELS, type User } from "../lib/api";
import { useAuth } from "../lib/auth";
import { rupees } from "../lib/format";
import { Logo } from "./Logo";

export function DietBadges({ user, chatRules }: { user: User; chatRules?: string }) {
  const allergies = [...user.allergens.map((a) => ALLERGEN_LABELS[a] ?? a), ...user.other_allergens];
  return (
    <div className="badges" aria-label="Your diet and allergies">
      <span className={`badge-diet diet-${user.diet}`}>{DIET_LABELS[user.diet]}</span>
      {allergies.length > 0 && (
        <span className="badge-allergy" title="Allergies in your profile">
          <ShieldCheck size={13} aria-hidden="true" /> No {allergies.join(", ")}
        </span>
      )}
      {chatRules && (
        <span className="badge-allergy badge-chat" title="Said in this chat. Twiggy's code checks it on every search, cart and order.">
          <ShieldCheck size={13} aria-hidden="true" /> This chat: {chatRules}
        </span>
      )}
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
  chatRules,
}: {
  cartCount?: number;
  onCart?: () => void;
  onNewChat?: () => void;
  chatRules?: string;
}) {
  const { user } = useAuth();
  const signOut = useSignOut();
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (event: MouseEvent | KeyboardEvent) => {
      if (event instanceof KeyboardEvent ? event.key === "Escape" : !menuRef.current?.contains(event.target as Node))
        setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  if (!user) return null;
  const name = user.is_guest ? "Guest" : user.name;
  return (
    <header className="topbar">
      <Link to="/chat" className="topbar-logo" aria-label="Twiggy Genie, back to chat">
        <Logo />
      </Link>
      <Link to="/profile" className="location" title="Change your delivery address in your profile">
        <MapPin size={16} aria-hidden="true" />
        <span>
          <strong>{user.city}</strong>
          <small>{user.address_line}</small>
        </span>
      </Link>
      <DietBadges user={user} chatRules={chatRules} />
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
