import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router";

import { Logo } from "./components/Logo";
import { AuthProvider, nextPath, useAuth } from "./lib/auth";
import { ToastProvider } from "./lib/toast";
import { Chat } from "./pages/Chat";
import { Home } from "./pages/Home";
import { Login } from "./pages/Login";
import { OrderPage } from "./pages/OrderPage";
import { Orders } from "./pages/Orders";
import { Profile } from "./pages/Profile";
import { Signup } from "./pages/Signup";

/** Shown while a saved token is checked, so a protected page never flashes. */
export function Splash() {
  return (
    <div className="splash" aria-busy="true" aria-label="Checking your sign-in">
      <Logo />
      <div className="typing" aria-hidden="true">
        <i />
        <i />
        <i />
      </div>
    </div>
  );
}

/** Signed-in pages. Without a valid token: to /login, remembering where the user was going. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Splash />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  return children;
}

/** Login and signup: a signed-in user goes home (or the profile, if it lacks the basics). */
export function SignedOut({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Splash />;
  const from = (location.state as { from?: string } | null)?.from;
  return user ? <Navigate to={nextPath(user, from)} replace /> : children;
}

function Start() {
  const { user, loading } = useAuth();
  if (loading) return <Splash />;
  return <Navigate to={user ? nextPath(user) : "/login"} replace />;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Start />} />
      <Route path="/login" element={<SignedOut><Login /></SignedOut>} />
      <Route path="/signup" element={<SignedOut><Signup /></SignedOut>} />
      <Route path="/home" element={<RequireAuth><Home /></RequireAuth>} />
      <Route path="/chat" element={<RequireAuth><Chat /></RequireAuth>} />
      <Route path="/profile" element={<RequireAuth><Profile /></RequireAuth>} />
      <Route path="/orders" element={<RequireAuth><Orders /></RequireAuth>} />
      <Route path="/orders/:orderId" element={<RequireAuth><OrderPage /></RequireAuth>} />
      <Route path="*" element={<Start />} />
    </Routes>
  );
}

export function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  );
}
