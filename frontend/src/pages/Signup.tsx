import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { Logo } from "../components/Logo";
import { CitySelect, DietPicker } from "../components/ProfileFields";
import { api, ApiError, type Diet } from "../lib/api";
import { useAuth } from "../lib/auth";

export function Signup() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", password: "", city: "Bengaluru" });
  const [diet, setDiet] = useState<Diet>("veg");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (field: keyof typeof form) => (value: string) => setForm({ ...form, [field]: value });

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signIn((await api.signup({ ...form, diet })).access_token);
      navigate("/profile?welcome=1"); // next: allergies, address and budget
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-page narrow">
      <header className="auth-brand">
        <Logo />
      </header>
      <form className="panel" onSubmit={submit}>
        <h1>Create an account</h1>
        <label className="field">
          <span className="label">Name</span>
          <input className="input" required maxLength={100} autoComplete="name" value={form.name} onChange={(e) => set("name")(e.target.value)} />
        </label>
        <label className="field">
          <span className="label">Email</span>
          <input className="input" type="email" required autoComplete="email" value={form.email} onChange={(e) => set("email")(e.target.value)} />
        </label>
        <label className="field">
          <span className="label">Password</span>
          <input
            className="input"
            type="password"
            required
            minLength={8}
            autoComplete="new-password"
            value={form.password}
            onChange={(e) => set("password")(e.target.value)}
          />
          <span className="hint">At least 8 characters.</span>
        </label>
        <DietPicker value={diet} onChange={setDiet} />
        <CitySelect value={form.city} onChange={set("city")} />
        {error && <p className="note note-error">{error}</p>}
        <button type="submit" className="button primary wide" disabled={busy}>
          {busy ? "Creating…" : "Create account"}
        </button>
        <p className="muted small">
          Have an account? <Link to="/login">Log in</Link>
        </p>
      </form>
    </div>
  );
}
