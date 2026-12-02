import { useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth.jsx';
import { Banner } from '../components/Layout.jsx';
import { ErrorBox, Field, PageHeading } from '../components/ui.jsx';

export default function Login() {
  const { user, login, expired } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const dest = location.state?.from?.pathname || '/equipment';
  if (user) return <Navigate to={dest} replace />;

  async function submit(e) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      await login(username, password);
      navigate(dest, { replace: true });
    } catch (err) {
      setError(err.message);
      setPassword('');
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Banner />
      <main id="main" className="login-page" tabIndex={-1}>
        <div className="login-card">
          <p className="brand brand-login">ITETS</p>
          <PageHeading title="Sign in">Sign in</PageHeading>
          <p className="muted">IT Equipment Tracking System</p>
          {expired && <div className="msg msg-warn" role="status">Session expired, please sign in again.</div>}
          <ErrorBox>{error}</ErrorBox>
          <form onSubmit={submit} noValidate>
            <Field label="Username">
              {(p) => <input {...p} name="username" autoComplete="username" value={username}
                             onChange={(e) => setUsername(e.target.value)} />}
            </Field>
            <Field label="Password">
              {(p) => <input {...p} name="password" type="password" autoComplete="current-password" value={password}
                             onChange={(e) => setPassword(e.target.value)} />}
            </Field>
            <button type="submit" className="btn btn-primary btn-block" disabled={busy}>
              {busy ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
        </div>
      </main>
    </>
  );
}
