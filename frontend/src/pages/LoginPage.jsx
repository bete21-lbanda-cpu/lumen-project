import { useState } from "react";
import { forecastApi } from "../api/api";
import "./LoginPage.css";

export default function LoginPage({ onLogin, checking }) {
  const [visible, setVisible] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    if (loading || checking) return;
    const fields = new FormData(event.currentTarget);
    const username = String(fields.get("username")).trim();
    if (!username) { setError("Enter your username."); return; }
    setLoading(true);
    setError("");
    try {
      const { data } = await forecastApi.post("/auth/login", { username, password: fields.get("password") });
      if (!data.access_token || !["operator", "admin"].includes(data.role)) {
        setError("An operator account is required.");
        return;
      }
      localStorage.setItem("access_token", data.access_token);
      localStorage.setItem("token_type", data.token_type);
      localStorage.setItem("username", data.username);
      localStorage.setItem("role", data.role);
      onLogin();
    } catch (failure) {
      setError([401, 403].includes(failure.response?.status)
        ? "Invalid username or password, or the account is inactive."
        : "Authentication is unavailable. Check that LUMEN is running and try again.");
    } finally { setLoading(false); }
  }

  return <main className="od-shell lumen-login-page">
    <section className="od-card lumen-login-card" aria-labelledby="operator-sign-in">
      <div className="lumen-login-brand"><span className="od-brand-logo" aria-hidden="true">L</span>
        <div><strong>LUMEN</strong><p>Demand Intelligence &amp; Control Room</p></div>
      </div>
      <h1 id="operator-sign-in">Operator Sign In</h1>
      <form className="lumen-login-form" onSubmit={submit} aria-busy={loading || checking}>
        <label htmlFor="operator-username">Username</label>
        <input id="operator-username" name="username" autoComplete="username" required disabled={loading || checking} />
        <label htmlFor="operator-password">Password</label>
        <div className="lumen-login-password">
          <input id="operator-password" name="password" type={visible ? "text" : "password"} autoComplete="current-password" required disabled={loading || checking} />
          <button className="od2-secondary" type="button" onClick={() => setVisible(!visible)}>
            <i className={visible ? "bi bi-eye-slash" : "bi bi-eye"} aria-hidden="true" /> {visible ? "Hide" : "Show"}
          </button>
        </div>
        {error && <p className="od-error" role="alert">{error}</p>}
        <button className="od2-primary lumen-login-submit" type="submit" disabled={loading || checking}>
          {checking ? "Checking session…" : loading ? "Signing in…" : "Sign in"}
        </button>
      </form>
      <p className="lumen-login-security"><i className="bi bi-shield-lock" aria-hidden="true" /> Authorized Personnel Only</p>
    </section>
    <footer>MUBAS | ESCOM Research Prototype</footer>
  </main>;
}
