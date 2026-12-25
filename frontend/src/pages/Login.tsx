import { useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router";
import { ArrowRight, Bike, MessageCircle, ShieldCheck, UserRound } from "lucide-react";

import { FoodMark } from "../components/Food";
import { Logo } from "../components/Logo";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Guest } from "./Guest";

/** The README's "Test logins". Demo-only passwords; anyone may use these accounts. */
export const DEMO_ACCOUNTS = [
  { email: "demo.veg@example.com", name: "Ananya", diet: "veg", label: "Vegetarian · peanut allergy · Bengaluru" },
  { email: "demo.jain@example.com", name: "Rohan", diet: "veg", label: "Jain · Mumbai" },
  { email: "demo.nonveg@example.com", name: "Farah", diet: "nonveg", label: "Non-veg · egg allergy · Pune" },
];
export const DEMO_PASSWORD = "genie-demo-2026";

const message = (error: unknown) => (error instanceof ApiError ? error.message : "Something went wrong. Try again.");

/** Only ways to sign in: no chat and no food suggestions before the user has an account. */
export function Login() {
  const { search } = useLocation();
  return new URLSearchParams(search).has("guest") ? <Guest /> : <Start />;
}

function Start() {
  const { signIn } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<{ where: string; text: string } | null>(null);

  // Signed in, this page moves on by itself (see SignedOut): back to the page asked for, or the chat.
  const run = async (where: string, action: () => Promise<{ access_token: string }>) => {
    setBusy(where);
    setError(null);
    try {
      await signIn((await action()).access_token);
    } catch (failure) {
      setError({ where, text: message(failure) });
      setBusy(null);
    }
  };

  const logIn = (event: FormEvent) => {
    event.preventDefault();
    void run("login", () => api.login(email, password));
  };

  return (
    <div className="landing">
      <section className="hero" aria-labelledby="hero-title">
        <Logo />
        <h1 id="hero-title">Order food by chatting</h1>
        <p className="hero-text">
          Genie finds dishes that fit your diet, allergies and budget, and orders only when you say yes.
        </p>
        <ul className="hero-points">
          <li>
            <ShieldCheck size={18} aria-hidden="true" /> Diet and allergies checked on every dish
          </li>
          <li>
            <MessageCircle size={18} aria-hidden="true" /> Type or talk, in English or Hinglish
          </li>
          <li>
            <Bike size={18} aria-hidden="true" /> Live tracking from kitchen to door
          </li>
        </ul>
      </section>

      <section className="auth-side" aria-label="Sign in">
        <form className="panel login-panel" onSubmit={logIn} aria-labelledby="login-title">
          <h2 id="login-title">Log in</h2>
          <label className="field">
            <span className="label">Email</span>
            <input className="input" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className="field">
            <span className="label">Password</span>
            <input
              className="input"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          {error?.where === "login" && (
            <p className="note note-error" role="alert">
              {error.text}
            </p>
          )}
          <button type="submit" className="button primary wide big" disabled={busy !== null}>
            {busy === "login" ? "Logging in…" : "Log in"}
          </button>
          <p className="or muted small">New to Twiggy?</p>
          <Link to="/signup" className="button wide big">
            Sign up
          </Link>
        </form>

        {/* The state keeps the page the user first asked for. */}
        <Link to="/login?guest" state={location.state} className="panel guest-link">
          <UserRound size={18} aria-hidden="true" />
          <span>
            <strong>Continue as guest</strong>
            <small>Creates a private guest account with this profile</small>
          </span>
          <ArrowRight size={18} aria-hidden="true" />
        </Link>

        <div className="panel">
          <h2 className="small-title">Demo accounts (for reviewers)</h2>
          <p className="muted small">Shared by everyone trying the app, so the cart may not be empty.</p>
          <div className="demo-list">
            {DEMO_ACCOUNTS.map((demo) => (
              <button
                key={demo.email}
                type="button"
                className="demo"
                disabled={busy !== null}
                onClick={() => void run(`demo:${demo.email}`, () => api.login(demo.email, DEMO_PASSWORD))}
              >
                <span className="avatar small-avatar" aria-hidden="true">
                  {demo.name.slice(0, 1)}
                </span>
                <span className="demo-text">
                  <strong>
                    {demo.name} <FoodMark type={demo.diet} size={11} />
                  </strong>
                  <small>{demo.label}</small>
                </span>
                <ArrowRight size={16} aria-hidden="true" />
              </button>
            ))}
          </div>
          {error?.where.startsWith("demo:") && (
            <p className="note note-error" role="alert">
              {error.text}
            </p>
          )}
        </div>
      </section>
    </div>
  );
}
