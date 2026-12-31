import { useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";

import { Chip } from "../../components/screen/Chip";
import { DEMO_PATH } from "../../demo/mode";
import { LOGIN_EXAMPLES } from "../../sample-data/login";
import { showSamples } from "../../samples";
import { useAuth } from "../../state/AuthContext";

const SSO_HINT = "Use the sign-in link your company gave you.";

export function LoginPage() {
  const { login, isAuthenticating, error } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showSsoHint, setShowSsoHint] = useState(false);

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    // The reason is shown from the auth state.
    await login({ email, password }).catch(() => undefined);
  };

  return (
    <main className="auth-shell auth-shell--split">
      <section className="auth-card">
        <p className="eyebrow">OpenProxy AI</p>
        <h1>Sign in</h1>

        <form onSubmit={onSubmit} className="auth-form">
          <label htmlFor="email">Work email</label>
          <input id="email" name="email" type="email" placeholder="you@company.com" value={email} onChange={(event) => setEmail(event.target.value)} required />

          <label htmlFor="password">Password</label>
          <input id="password" name="password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} required />

          {error ? <p className="form-error" role="alert">{error}</p> : null}

          <button type="submit" disabled={isAuthenticating}>
            {isAuthenticating ? "Signing in..." : "Sign in"}
          </button>
          <button type="button" className="btn-outline" onClick={() => setShowSsoHint(true)}>
            Sign in with your company account
          </button>
          {showSsoHint ? (
            <p className="trace-note" role="status">
              {SSO_HINT}
            </p>
          ) : null}
        </form>

        <p className="auth-footer">
          <a href={DEMO_PATH}>Try the demo</a>, no account needed
        </p>
        <p className="auth-footer">
          Don't have an account? <Link to="/signup">Create one</Link>
        </p>
      </section>

      {showSamples() ? (
        <section className="auth-aside" aria-labelledby="examples-title">
          <p className="auth-aside__claim">Every request is checked before it leaves.</p>
          <h2 id="examples-title">How requests are decided</h2>
          <ul className="plain-list">
            {LOGIN_EXAMPLES.map((sample) => (
              <li key={sample.prompt}>
                <span className="plain-list__main">
                  {sample.prompt}
                  <br />
                  <span className="text-muted">{sample.found}</span>
                </span>
                <Chip tone={sample.tone}>{sample.state}</Chip>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </main>
  );
}
