import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { ArrowRight, Bike, ShieldCheck, Sparkles, UserRound, Zap } from "lucide-react";

import { FoodMark } from "../components/Food";
import { Logo } from "../components/Logo";
import { AllergenPicker, allergenList, CitySelect, DietPicker } from "../components/ProfileFields";
import { api, ApiError, type Diet } from "../lib/api";
import { useAuth } from "../lib/auth";

/** The README's "Test logins". Demo-only passwords; anyone may use these accounts. */
export const DEMO_ACCOUNTS = [
  { email: "demo.veg@example.com", name: "Ananya", diet: "veg", label: "Vegetarian · peanut allergy · Bengaluru" },
  { email: "demo.jain@example.com", name: "Rohan", diet: "veg", label: "Jain · Mumbai" },
  { email: "demo.nonveg@example.com", name: "Farah", diet: "nonveg", label: "Non-veg · egg allergy · Pune" },
];
export const DEMO_PASSWORD = "genie-demo-2026";

const HERO_PROMPTS = ["Paneer biryani under ₹350, no nuts", "A Jain thali that arrives in 30 min", "Spicy Chettinad for two"];

const message = (error: unknown) => (error instanceof ApiError ? error.message : "Something went wrong. Try again.");

export function Login() {
  const { signIn } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [diet, setDiet] = useState<Diet>("veg");
  const [known, setKnown] = useState<string[]>([]);
  const [other, setOther] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [budget, setBudget] = useState("500");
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
    <div className="landing">
      <section className="hero" aria-labelledby="hero-title">
        <Logo />
        <h1 id="hero-title">
          Tell Genie what you're craving.
          <span> It finds it, checks it, and orders only when you say yes.</span>
        </h1>
        <ul className="hero-points">
          <li>
            <ShieldCheck size={18} aria-hidden="true" /> Your diet and allergies are checked by code on every dish
          </li>
          <li>
            <Sparkles size={18} aria-hidden="true" /> Just chat: "something spicy under ₹300"
          </li>
          <li>
            <Bike size={18} aria-hidden="true" /> Live tracking from kitchen to door
          </li>
        </ul>
        <div className="hero-prompts" aria-label="Things you can ask">
          {HERO_PROMPTS.map((prompt) => (
            <span key={prompt} className="hero-bubble">
              {prompt}
            </span>
          ))}
        </div>
      </section>

      <section className="auth-side">
        <form className="panel try-panel" onSubmit={tryInstantly} aria-labelledby="try-title">
          <div className="panel-title">
            <span className="panel-icon" aria-hidden="true">
              <Zap size={18} />
            </span>
            <div>
              <h2 id="try-title">Try instantly</h2>
              <p className="muted small">No sign-up. You get a fresh account of your own with this profile.</p>
            </div>
          </div>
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
          <button type="submit" className="button primary wide big" disabled={busy !== null}>
            {busy === "guest" ? "Setting up…" : "Start chatting"} <ArrowRight size={18} aria-hidden="true" />
          </button>
        </form>

        <div className="panel">
          <h2 className="small-title">Demo accounts</h2>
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
          {error?.where.startsWith("demo:") && <p className="note note-error">{error.text}</p>}

          <details className="login-details">
            <summary>
              <UserRound size={16} aria-hidden="true" /> Log in with email
            </summary>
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
          </details>
          <p className="muted small">
            New here? <Link to="/signup">Create an account</Link>
          </p>
        </div>
      </section>
    </div>
  );
}
