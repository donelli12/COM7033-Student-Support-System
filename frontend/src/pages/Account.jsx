import { useState } from 'react';
import { api } from '../api.js';
import { useAuth } from '../auth.jsx';
import { Alert, Field } from '../components/ui.jsx';

export default function Account() {
  const { user } = useAuth();
  const [form, setForm] = useState({ current_password: '', new_password: '', confirm: '' });
  const [error, setError] = useState('');
  const [flash, setFlash] = useState('');

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const change = async (e) => {
    e.preventDefault();
    setError('');
    setFlash('');
    if (form.new_password !== form.confirm) {
      setError('New passwords do not match.');
      return;
    }
    try {
      const d = await api('/auth/change-password', {
        method: 'POST', body: { current_password: form.current_password, new_password: form.new_password },
      });
      setFlash(d.message);
      setForm({ current_password: '', new_password: '', confirm: '' });
    } catch (err) {
      setError(err.message);
    }
  };

  const download = async () => {
    setError('');
    try {
      const data = await api('/account/my-data');
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'my-student-support-data.json';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <>
      <div className="page-head"><div><h1>My account</h1></div></div>
      <Alert kind="success">{flash}</Alert>
      <Alert>{error}</Alert>
      <div className="two-col">
        <section className="card">
          <h2>Profile</h2>
          <dl className="meta-list single">
            <div><dt>Name</dt><dd>{user.full_name}</dd></div>
            <div><dt>Email</dt><dd className="break">{user.email}</dd></div>
            {user.student_number && <div><dt>Student ID</dt><dd>{user.student_number}</dd></div>}
            {user.course && <div><dt>Course</dt><dd>{user.course}</dd></div>}
          </dl>
          <h2 className="mt">Your data</h2>
          <p className="muted">
            Download a copy of the personal data this service holds about you (your right of access under
            data protection law). This download is recorded in the audit log.
          </p>
          <button type="button" className="btn" onClick={download}>Download my data</button>
        </section>

        <form className="card form" onSubmit={change} noValidate>
          <h2>Change password</h2>
          <Field label="Current password" id="cur">
            <input id="cur" type="password" autoComplete="current-password" value={form.current_password}
              onChange={set('current_password')} maxLength={128} />
          </Field>
          <Field label="New password" id="new" hint="At least 12 characters with upper-case, lower-case, a number and a symbol.">
            <input id="new" type="password" autoComplete="new-password" value={form.new_password}
              onChange={set('new_password')} maxLength={128} />
          </Field>
          <Field label="Confirm new password" id="conf">
            <input id="conf" type="password" autoComplete="new-password" value={form.confirm}
              onChange={set('confirm')} maxLength={128} />
          </Field>
          <p className="muted small">Changing your password signs you out on all other devices.</p>
          <div className="actions"><button className="btn primary">Update password</button></div>
        </form>
      </div>
    </>
  );
}
