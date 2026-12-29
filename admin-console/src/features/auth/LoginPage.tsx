import { useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";

import { DEMO_PATH } from "../../demo/mode";
import { useAuth } from "../../state/AuthContext";

export function LoginPage() {
  const { login, isAuthenticating, error } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    // The reason is shown from the auth state.
    await login({ email, password }).catch(() => undefined);
  };

  return (
    <main className="auth-shell">
      <section className="auth-card">
        <p className="eyebrow">OpenProxy Admin</p>
        <h1>Operate Your AI Gateway</h1>
        <p className="muted">Track spend, inspect requests, and control API keys in one place.</p>

        <form onSubmit={onSubmit} className="auth-form">
          <label htmlFor="email">Email</label>
          <input
            id="email"
            name="email"
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
          />

          <label htmlFor="password">Password</label>
          <input
            id="password"
            name="password"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />

          {error ? <p className="form-error" role="alert">{error}</p> : null}

          <button type="submit" disabled={isAuthenticating}>
            {isAuthenticating ? "Signing in..." : "Sign in"}
          </button>
        </form>

        <p className="auth-footer">
          <a href={DEMO_PATH}>Try the demo</a>, no account needed
        </p>
        <p className="auth-footer">
          Don't have an account? <Link to="/signup">Create one</Link>
        </p>
      </section>
    </main>
  );
}
