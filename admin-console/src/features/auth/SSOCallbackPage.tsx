import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../../state/AuthContext";

/**
 * Handles redirect from SSO callback (C03: one-time code flow).
 * Reads `code` from URL, exchanges for tokens, then redirects to dashboard.
 */
export function SSOCallbackPage() {
  const [searchParams] = useSearchParams();
  const { applySsoCode, error, isAuthenticating } = useAuth();
  const navigate = useNavigate();
  const [done, setDone] = useState(false);
  const handled = useRef(false);

  useEffect(() => {
    if (handled.current) return;
    handled.current = true;
    const code = searchParams.get("code");
    if (!code) {
      navigate("/", { replace: true });
      return;
    }
    void applySsoCode(code)
      .then(() => {
        setDone(true);
        navigate("/", { replace: true });
      })
      .catch(() => {
        setDone(true);
      });
  }, [searchParams, applySsoCode, navigate]);

  if (isAuthenticating && !done) {
    return (
      <main className="auth-shell">
        <section className="auth-card">
          <p className="eyebrow">OpenProxy Admin</p>
          <h1>Completing sign-in…</h1>
          <div className="loader loader-center" />
        </section>
      </main>
    );
  }

  if (error) {
    return (
      <main className="auth-shell">
        <section className="auth-card">
          <p className="eyebrow">OpenProxy Admin</p>
          <h1>Sign-in failed</h1>
          <p className="form-error" role="alert">{error}</p>
          <button type="button" onClick={() => navigate("/", { replace: true })}>
            Back to sign in
          </button>
        </section>
      </main>
    );
  }

  return (
    <main className="auth-shell">
      <section className="auth-card">
        <p className="eyebrow">OpenProxy Admin</p>
        <h1>Redirecting…</h1>
        <div className="loader loader-center" />
      </section>
    </main>
  );
}
