import { House, ReceiptText, Sparkles, UserRound } from "lucide-react";
import { NavLink } from "react-router";

const TABS = [
  { to: "/home", label: "Home", Icon: House },
  { to: "/chat", label: "Genie", Icon: Sparkles },
  { to: "/orders", label: "Orders", Icon: ReceiptText },
  { to: "/profile", label: "Profile", Icon: UserRound },
];

/** One list of links: the bar at the bottom of a phone, and part of the header on a wide screen. */
export function Tabs() {
  return (
    <nav className="tabs" aria-label="Main">
      {TABS.map(({ to, label, Icon }) => (
        <NavLink key={to} to={to} className="tab tap">
          <Icon size={21} aria-hidden="true" />
          <span>{label}</span>
        </NavLink>
      ))}
    </nav>
  );
}
