import { useNavigate } from "react-router";
import { ArrowLeft } from "lucide-react";

/**
 * Back to the page the user came from, exactly like the browser's button, so the two never make a
 * loop. A page opened directly (a link, a reload in a new tab) has nothing behind it: go to `to`.
 */
export function BackButton({ to }: { to: string }) {
  const navigate = useNavigate();
  const back = () => {
    const index = (window.history.state as { idx?: number } | null)?.idx ?? 0; // kept by the router
    if (index > 0) navigate(-1);
    else navigate(to, { replace: true });
  };
  return (
    <button type="button" className="button small back" onClick={back}>
      <ArrowLeft size={16} aria-hidden="true" /> Back
    </button>
  );
}
