import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { Logo } from "../components/Logo";
import { AllergenPicker, allergenList, CitySelect, DietPicker } from "../components/ProfileFields";
import { api, ApiError, type Diet } from "../lib/api";
import { useAuth } from "../lib/auth";

/** The README's "Test logins". Demo-only passwords; anyone may use these accounts. */
export const DEMO_ACCOUNTS = [
  { email: "demo.veg@example.com", label: "Vegetarian · peanut allergy · Bengaluru" },
  { email: "demo.jain@example.com", label: "Jain · Mumbai" },
  { email: "demo.nonveg@example.com", label: "Non-veg · egg allergy · Pune" },
];
export const DEMO_PASSWORD = "genie-demo-2026";

const message = (error: unknown) => (error instanceof ApiError ? error.message : "Something went wrong. Try again.");

export function Login() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [diet, setDiet] = useState<Diet>("veg");
  const [known, setKnown] = useState<string[]>([]);
  const [other, setOther] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [budget, setBudget] = useState("500");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<{ where: string; text: string } | null>(null);

  const run = async (where: string, action: () => Promise<{ access_token: string }>) => {
    setBusy(where);
    setError(null);
    try {
      await signIn((await action()).access_token);
      navigate("/");
    } catch (failure) {
      setError({ where, text: message(failure) });
    } finally {
      setBusy(null);
    }
  };

  const tryInstantly = (event: FormEvent) => {
    event.preventDefault();
    const amount = Number(budget);
    void run("guest", () =>
      api.guest({ diet, allergens: allergenList(known, other), city, budget: amount > 0 ? Math.round(amount) : 500 }),
    );
  };

  const logIn = (event: FormEvent) => {
    event.preventDefault();
    void run("login", () => api.login(email, password));
  };

  return (
    <div className="auth-page">
      <header className="auth-brand">
        <Logo />
        <p>Order food by chatting. Genie keeps to your diet and allergies, and never orders without your yes.</p>
      </header>
      <div className="auth-grid">
        <form className="panel" onSubmit={tryInstantly} aria-labelledby="try-title">
          <h1 id="try-title">Try instantly</h1>
          <p className="muted">No sign-up. You get a fresh account of your own with this profile.</p>
          <DietPicker value={diet} onChange={setDiet} />
          <AllergenPicker known={known} other={other} onChange={(k, o) => (setKnown(k), setOther(o))} />
          <div className="row">
            <CitySelect value={city} onChange={setCity} />
            <label className="field">
              <span className="label">Budget (₹)</span>
              <input
                className="input"
                type="number"
                inputMode="numeric"
                min={50}
                step={50}
                value={budget}
                onChange={(event) => setBudget(event.target.value)}
              />
            </label>
          </div>
          {error?.where === "guest" && <p className="note note-error">{error.text}</p>}
          <button type="submit" className="button primary wide" disabled={busy !== null}>
            {busy === "guest" ? "Setting up…" : "Start chatting"}
          </button>
        </form>

        <div className="panel">
          <h2>Log in</h2>
          <form onSubmit={logIn} className="stack">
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
            {error?.where === "login" && <p className="note note-error">{error.text}</p>}
            <button type="submit" className="button primary wide" disabled={busy !== null}>
              {busy === "login" ? "Logging in…" : "Log in"}
            </button>
          </form>
          <p className="muted small">
            New here? <Link to="/signup">Create an account</Link>
          </p>

          <h3 className="demo-title">Demo accounts</h3>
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
                <strong>{demo.label}</strong>
                <small>{demo.email}</small>
              </button>
            ))}
          </div>
          {error?.where.startsWith("demo:") && <p className="note note-error">{error.text}</p>}
        </div>
      </div>
    </div>
  );
}
