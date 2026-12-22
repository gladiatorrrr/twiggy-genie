import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import { api, getToken, setToken, type User } from "./api";

interface Auth {
  user: User | null;
  loading: boolean;
  signIn: (token: string) => Promise<User>;
  signOut: () => void;
  setUser: (user: User) => void;
}

const AuthContext = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(Boolean(getToken()));

  const load = useCallback(async () => {
    if (!getToken()) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      setUser(await api.me());
    } catch {
      setUser(null); // a 401 already cleared the token
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    // A 401 anywhere signs out; another tab signing in or out is seen here too.
    const onChange = () => {
      if (!getToken()) setUser(null);
    };
    window.addEventListener("twiggy-auth", onChange);
    window.addEventListener("storage", onChange);
    return () => {
      window.removeEventListener("twiggy-auth", onChange);
      window.removeEventListener("storage", onChange);
    };
  }, [load]);

  const signIn = useCallback(async (token: string) => {
    setToken(token);
    const me = await api.me();
    setUser(me);
    return me;
  }, []);

  const signOut = useCallback(() => {
    setToken(null);
    sessionStorage.clear(); // the saved chat belongs to this account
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
