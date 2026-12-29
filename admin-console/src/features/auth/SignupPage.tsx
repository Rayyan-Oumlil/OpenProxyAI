import { useState } from "react";
import type { FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { apiClient } from "../../api/client";
import { LoadingState } from "../../components/LoadingState";
import { DEMO_PATH } from "../../demo/mode";
import { useAuth } from "../../state/AuthContext";

const SELF_HOST_URL = "https://docs.openproxyai.com";

/** What a visitor reads when this gateway only accepts addresses its owner listed. */
function SignupClosed({ onListed }: { onListed: () => void }) {
  return (
    <main className="auth-shell">
      <section className="auth-card">
        <p className="eyebrow">OpenProxy</p>
        <h1>Sign-up is closed</h1>
        <p className="muted">This gateway is private for now. You can still look around the whole console in the demo, or run your own gateway.</p>
        <div className="auth-form">
          <a className="button-link" href={DEMO_PATH}>Try the demo</a>
        </div>
        <p className="auth-footer">
          <a href={SELF_HOST_URL}>Run your own gateway</a>
        </p>
        <p className="auth-footer">
          <button type="button" className="link-button" onClick={onListed}>My address was approved</button>
        </p>
        <p className="auth-footer">
          Already have an account? <Link to="/login">Sign in</Link>
        </p>
      </section>
    </main>
  );
}

export function SignupPage() {
  const [listed, setListed] = useState(false);
  // An older gateway has no such address: the form then stays, and the gateway answers for itself.
  const registration = useQuery({
    queryKey: ["registration"],
    queryFn: () => apiClient.get<{ open: boolean }>("/api/v1/auth/registration"),
    retry: false,
  });

  if (registration.isLoading) return <LoadingState label="Loading…" />;
  if (registration.data?.open === false && !listed) return <SignupClosed onListed={() => setListed(true)} />;
  return <SignupForm />;
}

export function SignupForm() {
  const { signup, isAuthenticating, error } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [orgName, setOrgName] = useState("");

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    // The reason is shown from the auth state.
    await signup({ email, password, name, org_name: orgName }).catch(() => undefined);
  };

  return (
    <main className="auth-shell">
      <section className="auth-card">
        <p className="eyebrow">OpenProxy</p>
        <h1>Create your account</h1>
        <p className="muted">Set up your AI gateway in minutes.</p>

        <form onSubmit={onSubmit} className="auth-form">
          <label htmlFor="name">Your name</label>
          <input
            id="name"
            name="name"
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Jane Smith"
            required
          />

          <label htmlFor="org-name">Organization name</label>
          <input
            id="org-name"
            name="org_name"
            type="text"
            value={orgName}
            onChange={(e) => setOrgName(e.target.value)}
            placeholder="Acme Corp"
            required
          />

          <label htmlFor="email">Work email</label>
          <input
            id="email"
            name="email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@company.com"
            required
          />

          <label htmlFor="password">Password</label>
          <input
            id="password"
            name="password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="At least 8 characters"
            minLength={8}
            required
          />

          {error ? <p className="form-error" role="alert">{error}</p> : null}

          <button type="submit" disabled={isAuthenticating}>
            {isAuthenticating ? "Creating account..." : "Create account"}
          </button>
        </form>

        <p className="auth-footer">
          Already have an account?{" "}
          <Link to="/login">Sign in</Link>
        </p>
      </section>
    </main>
  );
}
