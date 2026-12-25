import { useEffect, useRef, useState, type FormEvent } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router";

import { BackButton } from "../components/BackButton";
import { TopBar } from "../components/TopBar";
import { AllergenPicker, allergenList, CitySelect, DietPicker } from "../components/ProfileFields";
import { api, ApiError, type Diet } from "../lib/api";
import { useAuth } from "../lib/auth";

export function Profile() {
  const { user, setUser } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const welcome = params.has("welcome");
  // The header's location chip opens #address: start there.
  const location = useLocation();
  const addressRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (location.hash !== "#address") return;
    addressRef.current?.focus();
    addressRef.current?.scrollIntoView({ block: "center" });
  }, [location]);
  const [name, setName] = useState(user!.name);
  const [diet, setDiet] = useState<Diet>(user!.diet);
  const [known, setKnown] = useState<string[]>(user!.allergens);
  const [other, setOther] = useState(user!.other_allergens.join(", "));
  const [city, setCity] = useState(user!.city);
  const [address, setAddress] = useState(user!.address_line);
  const [budget, setBudget] = useState(user!.default_budget ? String(user!.default_budget) : "");
  const [state, setState] = useState<{ busy: boolean; error: string | null; saved: boolean }>({
    busy: false,
    error: null,
    saved: false,
  });

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setState({ busy: true, error: null, saved: false });
    const amount = Number(budget);
    try {
      const body: Parameters<typeof api.updateMe>[0] = {
        name: name.trim() || user!.name,
        diet,
        allergens: allergenList(known, other),
        city,
        default_budget: budget.trim() && amount > 0 ? Math.round(amount) : null,
      };
      // Left as it was, the address follows a new city (the backend uses that city's centre).
      if (address.trim() && address !== user!.address_line) body.address_line = address.trim();
      const updated = await api.updateMe(body);
      setUser(updated);
      setAddress(updated.address_line);
      setState({ busy: false, error: null, saved: true });
      if (welcome) navigate("/home", { replace: true });
    } catch (failure) {
      setState({ busy: false, error: failure instanceof ApiError ? failure.message : "Could not save.", saved: false });
    }
  };

  return (
    <div className="app">
      <TopBar />
      <main className="page narrow-page" aria-label="Your profile">
        <BackButton to="/chat" />
      <form className="panel" onSubmit={submit}>
        <h1>{welcome ? "Tell Genie about you" : "Your profile"}</h1>
        <p className="muted">Genie uses this on every order: it never shows dishes that break your diet or allergies.</p>
        {user!.is_guest && <p className="note">This is a guest account: it is yours alone, and stays signed in on this browser for a day.</p>}
        <label className="field">
          <span className="label">Name</span>
          <input className="input" maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <DietPicker value={diet} onChange={setDiet} />
        <AllergenPicker known={known} other={other} onChange={(k, o) => (setKnown(k), setOther(o))} />
        <div className="row">
          <CitySelect value={city} onChange={setCity} />
          <label className="field">
            <span className="label">Default budget (₹)</span>
            <input
              className="input"
              type="number"
              inputMode="numeric"
              min={1}
              placeholder="No limit"
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
            />
          </label>
        </div>
        <label className="field">
          <span className="label">Delivery address</span>
          <input ref={addressRef} className="input" maxLength={300} value={address} onChange={(e) => setAddress(e.target.value)} />
          {city !== user!.city && <span className="hint">A new city starts from its city-centre address unless you type one.</span>}
        </label>
        {state.error && <p className="note note-error">{state.error}</p>}
        {state.saved && <p className="note note-ok">Saved. Genie will use this from your next message.</p>}
        <button type="submit" className="button primary wide" disabled={state.busy}>
          {state.busy ? "Saving…" : welcome ? "Save and start chatting" : "Save"}
        </button>
      </form>
      </main>
    </div>
  );
}
