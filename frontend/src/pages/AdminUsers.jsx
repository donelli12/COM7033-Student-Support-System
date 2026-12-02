import { useCallback, useEffect, useState } from 'react';
import { api, formatDate } from '../api.js';
import { useAuth } from '../auth.jsx';
import { Alert, Field } from '../components/ui.jsx';

const EMPTY = { full_name: '', email: '', role: 'staff', student_number: '', course: '', password: '' };

export default function AdminUsers() {
  const { user: me } = useAuth();
  const [users, setUsers] = useState([]);
  const [filter, setFilter] = useState('');
  const [form, setForm] = useState(EMPTY);
  const [fields, setFields] = useState({});
  const [error, setError] = useState('');
  const [flash, setFlash] = useState('');
  const [showForm, setShowForm] = useState(false);

  const load = useCallback(() => {
    api(`/admin/users${filter ? `?role=${filter}` : ''}`).then((d) => setUsers(d.users)).catch((e) => setError(e.message));
  }, [filter]);
  useEffect(load, [load]);

  const act = async (path, method, body) => {
    setError('');
    try {
      const d = await api(path, { method, body });
      setFlash(d.message);
      load();
    } catch (e) {
      setError(e.message);
    }
  };

  const create = async (e) => {
    e.preventDefault();
    setFields({});
    setError('');
    try {
      const d = await api('/admin/users', { method: 'POST', body: form });
      setFlash(d.message);
      setForm(EMPTY);
      setShowForm(false);
      load();
    } catch (err) {
      setError(err.message);
      setFields(err.fields);
    }
  };

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Users</h1>
          <p className="lede">Create staff accounts, change roles and deactivate leavers. Every change is audited.</p>
        </div>
        <button type="button" className="btn primary" onClick={() => setShowForm(!showForm)}>
          {showForm ? 'Close' : 'Add user'}
        </button>
      </div>
      <Alert kind="success">{flash}</Alert>
      <Alert>{error}</Alert>

      {showForm && (
        <form className="card form grid-2" onSubmit={create} noValidate>
          <Field label="Full name" id="u_name" error={fields.full_name}>
            <input id="u_name" value={form.full_name} onChange={set('full_name')} maxLength={100} />
          </Field>
          <Field label="Email" id="u_email" error={fields.email}>
            <input id="u_email" type="email" value={form.email} onChange={set('email')} maxLength={254} />
          </Field>
          <Field label="Role" id="u_role" error={fields.role}>
            <select id="u_role" value={form.role} onChange={set('role')}>
              <option value="staff">Support staff</option>
              <option value="admin">Administrator</option>
              <option value="student">Student</option>
            </select>
          </Field>
          <Field label="Temporary password" id="u_pw" error={fields.password}
            hint="12+ chars, mixed case, number, symbol. Share it securely, not by email.">
            <input id="u_pw" type="password" value={form.password} onChange={set('password')} maxLength={128}
              autoComplete="new-password" />
          </Field>
          {form.role === 'student' && (
            <>
              <Field label="Student ID" id="u_sn" error={fields.student_number}>
                <input id="u_sn" value={form.student_number} onChange={set('student_number')} maxLength={20} />
              </Field>
              <Field label="Course" id="u_course" error={fields.course}>
                <input id="u_course" value={form.course} onChange={set('course')} maxLength={120} />
              </Field>
            </>
          )}
          <div className="span-2 actions"><button className="btn primary">Create user</button></div>
        </form>
      )}

      <section className="card">
        <div className="toolbar">
          <h2>All accounts</h2>
          <select aria-label="Filter by role" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">All roles</option>
            <option value="student">Students</option>
            <option value="staff">Staff</option>
            <option value="admin">Administrators</option>
          </select>
        </div>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Last sign-in</th><th /></tr>
            </thead>
            <tbody>
              {users.map((u) => {
                const self = u.id === me.id;
                return (
                  <tr key={u.id} className={u.is_active ? '' : 'inactive'}>
                    <td>{u.full_name}{u.student_number && <small className="muted"> · {u.student_number}</small>}</td>
                    <td className="break">{u.email}</td>
                    <td>
                      <select aria-label={`Role for ${u.full_name}`} value={u.role} disabled={self}
                        onChange={(e) => window.confirm(`Change ${u.full_name}'s role to ${e.target.value}?`) &&
                          act(`/admin/users/${u.id}`, 'PATCH', { role: e.target.value })}>
                        {u.student_number && <option value="student">Student</option>}
                        <option value="staff">Staff</option>
                        <option value="admin">Admin</option>
                      </select>
                    </td>
                    <td>
                      {u.is_active ? <span className="badge status-in-progress">Active</span>
                        : <span className="badge archived">Deactivated</span>}
                      {u.locked && <span className="badge prio-urgent">Locked</span>}
                    </td>
                    <td className="nowrap">{formatDate(u.last_login_at)}</td>
                    <td className="nowrap right">
                      {u.locked && (
                        <button type="button" className="btn small" onClick={() => act(`/admin/users/${u.id}/unlock`, 'POST')}>
                          Unlock
                        </button>
                      )}
                      {!self && (
                        <button type="button" className={`btn small ${u.is_active ? 'ghost danger' : ''}`}
                          onClick={() => window.confirm(`${u.is_active ? 'Deactivate' : 'Reactivate'} ${u.full_name}?`) &&
                            act(`/admin/users/${u.id}`, 'PATCH', { is_active: !u.is_active })}>
                          {u.is_active ? 'Deactivate' : 'Reactivate'}
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
