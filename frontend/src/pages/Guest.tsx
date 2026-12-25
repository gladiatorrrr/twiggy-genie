import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { ArrowRight } from "lucide-react";

import { BackButton } from "../components/BackButton";
import { Logo } from "../components/Logo";
import { AllergenPicker, allergenList, CitySelect, DietPicker } from "../components/ProfileFields";
import { api, ApiError, type Diet } from "../lib/api";
import { useAuth } from "../lib/auth";

/** A full page like Sign up, at /login?guest: the choices for a new private guest account. */
export function Guest() {
  const { signIn } = useAuth();
  const [diet, setDiet] = useState<Diet>("veg");
  const [known, setKnown] = useState<string[]>([]);
  const [other, setOther] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [budget, setBudget] = useState("500");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const amount = Number(budget);
    try {
      const guest = { diet, allergens: allergenList(known, other), city, budget: amount > 0 ? Math.round(amount) : 500 };
      // Signed in, the login page moves on by itself (see SignedOut).
      await signIn((await api.guest(guest)).access_token);
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "Something went wrong. Try again.");
      setBusy(false);
    }
  };

  return (
    <main className="auth-page">
      <header className="auth-brand">
        <Link to="/login" aria-label="Back to the start">
          <Logo />
        </Link>
        <BackButton to="/login" />
      </header>
      <form className="panel guest-panel" onSubmit={submit} aria-labelledby="guest-title">
        <div>
          <h1 id="guest-title">Continue as guest</h1>
          <p className="muted">Creates a private guest account with this profile. You can change it later.</p>
        </div>
        <div className="guest-columns">
          <div className="guest-column">
            <DietPicker value={diet} onChange={setDiet} />
            <AllergenPicker known={known} other={other} onChange={(k, o) => (setKnown(k), setOther(o))} />
          </div>
          <div className="guest-column">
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
        </div>
        {error && (
          <p className="note note-error" role="alert">
            {error}
          </p>
        )}
        <button type="submit" className="button primary wide big" disabled={busy}>
          {busy ? "Setting up…" : "Start as guest"} <ArrowRight size={18} aria-hidden="true" />
        </button>
      </form>
    </main>
  );
}
