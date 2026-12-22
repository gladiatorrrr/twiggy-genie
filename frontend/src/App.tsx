import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";

import { AuthProvider, useAuth } from "./lib/auth";
import { Chat } from "./pages/Chat";
import { Login } from "./pages/Login";
import { Profile } from "./pages/Profile";
import { Signup } from "./pages/Signup";

function Loading() {
  return (
    <div className="center-screen" aria-busy="true">
      <div className="typing">
        <i />
        <i />
        <i />
      </div>
    </div>
  );
}

function SignedIn({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <Loading />;
  return user ? children : <Navigate to="/login" replace />;
}

function SignedOut({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <Loading />;
  return user ? <Navigate to="/" replace /> : children;
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<SignedOut><Login /></SignedOut>} />
          <Route path="/signup" element={<SignedOut><Signup /></SignedOut>} />
          <Route path="/profile" element={<SignedIn><Profile /></SignedIn>} />
          <Route path="/" element={<SignedIn><Chat /></SignedIn>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
