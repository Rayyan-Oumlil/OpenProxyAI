import { useAuth } from "../state/AuthContext";
import { isDemo } from "./mode";

/** Always on screen in the demo, so nobody takes the numbers for real ones. */
export function DemoBanner() {
  const { logout } = useAuth();
  if (!isDemo()) return null;
  return (
    <div className="demo-banner" role="note">
      <span>
        <strong>Demo.</strong> A made-up company. Change anything you like: it stays in this tab and is gone when you reload.
      </span>
      <button type="button" className="btn-small" onClick={() => void logout()}>
        Leave the demo
      </button>
    </div>
  );
}
