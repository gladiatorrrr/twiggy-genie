import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import { api, getToken, setToken, type TokenChange, type User } from "./api";
import { useToast } from "./toast";

interface Auth {
  user: User | null;
  /** True while a saved token is being checked with GET /api/me: show a splash, not a page. */
  loading: boolean;
  signIn: (token: string) => Promise<User>;
  signOut: () => void;
  setUser: (user: User) => void;
}

const AuthContext = createContext<Auth | null>(null);

/** Everything this browser keeps for an account besides the token: the saved chat. */
function clearSession() {
  try {
    sessionStorage.clear();
  } catch {
    // storage blocked: nothing saved
  }
}

/** Where to go after signing in: the profile first if Genie lacks the basics, else the page asked for, or home. */
export function nextPath(user: User, from?: string | null): string {
  if (profileIncomplete(user)) return "/profile?welcome";
  return safeFrom(from) ?? "/home";
}

export function profileIncomplete(user: User): boolean {
  return !user.city || !user.diet;
}

/** Only this app's own signed-in pages; never back to /login or to another site. */
export function safeFrom(from?: string | null): string | null {
  if (!from || !from.startsWith("/") || from.startsWith("//")) return null;
  if (from === "/" || from.startsWith("/login") || from.startsWith("/signup")) return null;
  return from;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const toast = useToast();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(Boolean(getToken()));

  useEffect(() => {
    let current = true;
    if (getToken()) {
      api.me().then(
        (me) => current && setUser(me),
        () => current && setUser(null), // a 401 already cleared the token and said why
      ).finally(() => current && setLoading(false));
    }
    // A 401 anywhere signs out; another tab signing in or out is seen here too.
    const onChange = (event: Event) => {
      const reason = (event as CustomEvent<TokenChange>).detail;
      if (getToken()) return;
      if (reason === "expired") {
        clearSession();
        toast("Please sign in again", "error");
      }
      setUser(null);
    };
    const onStorage = (event: StorageEvent) => {
      if (event.key === null || !getToken()) setUser(null);
    };
    window.addEventListener("twiggy-auth", onChange);
    window.addEventListener("storage", onStorage);
    return () => {
      current = false;
      window.removeEventListener("twiggy-auth", onChange);
      window.removeEventListener("storage", onStorage);
    };
  }, [toast]);

  const signIn = useCallback(async (token: string) => {
    clearSession(); // nothing from a previous account carries over
    setToken(token);
    const me = await api.me();
    setUser(me);
    return me;
  }, []);

  const signOut = useCallback(() => {
    setToken(null);
    clearSession(); // the saved chat, cart view and profile belong to this account
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, signIn, signOut, setUser }}>{children}</AuthContext.Provider>
  );
}

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth outside AuthProvider");
  return auth;
}
