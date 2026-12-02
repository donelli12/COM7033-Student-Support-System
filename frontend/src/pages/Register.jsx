import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api.js';
import { useAuth } from '../auth.jsx';
import { Alert, Field } from '../components/ui.jsx';

const EMPTY = { full_name: '', email: '', student_number: '', course: '', password: '', confirm: '' };

export default function Register() {
  const navigate = useNavigate();
  const { setNotice } = useAuth();
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState('');
  const [fields, setFields] = useState({});
  const [busy, setBusy] = useState(false);

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    setFields({});
    if (form.password !== form.confirm) {
      setFields({ confirm: 'Passwords do not match.' });
      return;
    }
    setBusy(true);
    try {
      const { confirm, ...body } = form;
      const d = await api('/auth/register', { method: 'POST', body });
      setNotice(d.message);
      navigate('/login');
    } catch (err) {
      setError(err.message);
      setFields(err.fields);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-card wide">
        <div className="auth-head">
          <h1>Create a student account</h1>
          <p>Use your university details. Only students can register here.</p>
        </div>
        <Alert>{error}</Alert>
        <form onSubmit={submit} noValidate className="grid-2">
          <Field label="Full name" id="full_name" error={fields.full_name}>
            <input id="full_name" value={form.full_name} onChange={set('full_name')} maxLength={100} autoComplete="name" />
          </Field>
          <Field label="University email" id="email" error={fields.email}>
            <input id="email" type="email" value={form.email} onChange={set('email')} maxLength={254} autoComplete="email" />
          </Field>
          <Field label="Student ID" id="student_number" error={fields.student_number}>
            <input id="student_number" value={form.student_number} onChange={set('student_number')} maxLength={20} />
          </Field>
          <Field label="Course / programme of study" id="course" error={fields.course}>
            <input id="course" value={form.course} onChange={set('course')} maxLength={120} />
          </Field>
          <Field label="Password" id="password" error={fields.password}
            hint="At least 12 characters with upper-case, lower-case, a number and a symbol.">
            <input id="password" type="password" value={form.password} onChange={set('password')} maxLength={128}
              autoComplete="new-password" />
          </Field>
          <Field label="Confirm password" id="confirm" error={fields.confirm}>
            <input id="confirm" type="password" value={form.confirm} onChange={set('confirm')} maxLength={128}
              autoComplete="new-password" />
          </Field>
          <div className="span-2">
            <button className="btn primary block" disabled={busy}>{busy ? 'Creating account…' : 'Create account'}</button>
          </div>
        </form>
        <p className="auth-foot">Already registered? <Link to="/login">Sign in</Link></p>
      </div>
    </div>
  );
}
