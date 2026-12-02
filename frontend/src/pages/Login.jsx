import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { homeFor, useAuth } from '../auth.jsx';
import { Alert, Field } from '../components/ui.jsx';

export default function Login() {
  const { login, notice } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const user = await login(email, password);
      setPassword('');
      navigate(location.state?.from || homeFor(user), { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="auth-head">
          <span className="brand-mark lg" aria-hidden="true">S</span>
          <h1>Student Support Service</h1>
          <p>Sign in to request support or manage cases.</p>
        </div>
        <Alert kind="info">{notice}</Alert>
        <Alert>{error}</Alert>
        <form onSubmit={submit} noValidate>
          <Field label="University email" id="email">
            <input id="email" type="email" autoComplete="username" value={email}
              onChange={(e) => setEmail(e.target.value)} required maxLength={254} />
          </Field>
          <Field label="Password" id="password">
            <input id="password" type="password" autoComplete="current-password" value={password}
              onChange={(e) => setPassword(e.target.value)} required maxLength={128} />
          </Field>
          <button className="btn primary block" disabled={busy || !email || !password}>
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
        <p className="auth-foot">
          New student? <Link to="/register">Create an account</Link>
        </p>
        <p className="auth-small">
          After 5 failed attempts your account is locked for 15 minutes. Staff accounts are issued by the
          service administrator.
        </p>
      </div>
    </div>
  );
}
