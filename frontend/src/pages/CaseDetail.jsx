import { useCallback, useEffect, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { api, formatDate } from '../api.js';
import { homeFor, useAuth } from '../auth.jsx';
import { Alert, PriorityBadge, StatusBadge } from '../components/ui.jsx';

export default function CaseDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const location = useLocation();
  const [data, setData] = useState(null);
  const [meta, setMeta] = useState(null);
  const [staff, setStaff] = useState([]);
  const [error, setError] = useState('');
  const [flash, setFlash] = useState(location.state?.created
    ? `Request ${location.state.created} submitted. We aim to respond within 2 working days.` : '');
  const isStaff = user.role !== 'student';

  const load = useCallback(() => {
    api(`/cases/${id}`).then((d) => setData(d.case)).catch((e) => setError(e.message));
  }, [id]);

  useEffect(() => {
    load();
    api('/cases/meta').then(setMeta).catch(() => {});
    if (user.role === 'admin') {
      api('/admin/users?role=staff').then((d) => setStaff(d.users.filter((u) => u.is_active))).catch(() => {});
    }
  }, [load, user.role]);

  const act = async (path, method, body, message) => {
    setError('');
    try {
      const d = await api(path, { method, body });
      setFlash(message || d.message);
      load();
      return true;
    } catch (e) {
      setError(e.message);
      return false;
    }
  };

  if (!data) {
    return (
      <>
        <Alert>{error}</Alert>
        {error && <Link to={homeFor(user)}>← Back</Link>}
      </>
    );
  }

  const p = data.permissions || {};

  return (
    <>
      <Link to={homeFor(user)} className="back">← Back</Link>
      <div className="page-head">
        <div>
          <p className="eyebrow">{data.reference} · {data.category}</p>
          <h1>{data.title}</h1>
          <div className="badges">
            <StatusBadge status={data.status} />
            {isStaff && <PriorityBadge priority={data.priority} />}
            {data.is_archived && <span className="badge archived">Archived</span>}
          </div>
        </div>
      </div>
      <Alert kind="success">{flash}</Alert>
      <Alert>{error}</Alert>

      <div className="detail-grid">
        <div className="stack">
          <section className="card">
            <h2>Request</h2>
            <p className="prewrap">{data.description}</p>
            <dl className="meta-list">
              <div><dt>Submitted</dt><dd>{formatDate(data.submitted_at)}</dd></div>
              <div><dt>Preferred contact</dt><dd>{data.preferred_contact}</dd></div>
              <div><dt>Consent to share</dt><dd>{data.consent_to_share ? 'Yes' : 'No'}</dd></div>
              <div><dt>{isStaff ? 'Assigned to' : 'Your adviser'}</dt>
                <dd>{data.assigned_staff?.name || 'Not yet assigned'}</dd></div>
            </dl>
          </section>

          <Conversation data={data} user={user} canReply={isStaff ? p.can_work : p.can_message}
            onSend={(body) => act(`/cases/${id}/messages`, 'POST', { body }, 'Message sent.')} />

          {isStaff && (
            <InternalNotes notes={data.internal_notes} canAdd={p.can_work}
              onAdd={(note) => act(`/cases/${id}/notes`, 'POST', { note }, 'Internal note added.')} />
          )}
        </div>

        <aside className="stack">
          {isStaff && (
            <section className="card">
              <h2>Student</h2>
              <dl className="meta-list single">
                <div><dt>Name</dt><dd>{data.student.name}</dd></div>
                <div><dt>Student ID</dt><dd>{data.student.student_number}</dd></div>
                <div><dt>Course</dt><dd>{data.student.course}</dd></div>
                <div><dt>Email</dt><dd className="break">{data.student.email}</dd></div>
              </dl>
            </section>
          )}

          {isStaff && meta && (
            <CaseActions data={data} meta={meta} staff={staff} p={p} act={act} id={id} />
          )}

          {!isStaff && p.can_withdraw && (
            <section className="card">
              <h2>No longer need help?</h2>
              <p className="muted">You can withdraw this request. You can always submit a new one.</p>
              <button type="button" className="btn ghost danger"
                onClick={() => window.confirm('Withdraw and close this request?') &&
                  act(`/cases/${id}/withdraw`, 'POST')}>
                Withdraw request
              </button>
            </section>
          )}

          <section className="card">
            <h2>Timeline</h2>
            <ol className="timeline">
              {data.history.map((h, i) => (
                <li key={i}>
                  <StatusBadge status={h.to} />
                  <span className="muted small">{formatDate(h.at)} · {h.by.name}</span>
                </li>
              ))}
            </ol>
          </section>
        </aside>
      </div>
    </>
  );
}

function Conversation({ data, user, canReply, onSend }) {
  const [body, setBody] = useState('');
  const [busy, setBusy] = useState(false);
  const send = async (e) => {
    e.preventDefault();
    setBusy(true);
    if (await onSend(body)) setBody('');
    setBusy(false);
  };
  return (
    <section className="card">
      <h2>Messages {user.role !== 'student' && <small className="muted">(visible to the student)</small>}</h2>
      {data.messages.length === 0 && <p className="empty">No messages yet.</p>}
      <ul className="thread">
        {data.messages.map((m) => (
          <li key={m.id} className={m.author.role === 'student' ? 'from-student' : 'from-staff'}>
            <div className="msg-head"><strong>{m.author.name}</strong><span>{formatDate(m.created_at)}</span></div>
            <p className="prewrap">{m.body}</p>
          </li>
        ))}
      </ul>
      {canReply ? (
        <form onSubmit={send} className="reply">
          <label htmlFor="reply" className="sr-only">Reply</label>
          <textarea id="reply" rows={3} value={body} onChange={(e) => setBody(e.target.value)} maxLength={3000}
            placeholder={user.role === 'student' ? 'Reply to your adviser…' : 'Message the student…'} />
          <button className="btn primary" disabled={busy || !body.trim()}>Send</button>
        </form>
      ) : (
        <p className="muted small">
          {data.status === 'Closed' ? 'This case is closed.' : 'Claim or be assigned this case to reply.'}
        </p>
      )}
    </section>
  );
}

function InternalNotes({ notes, canAdd, onAdd }) {
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const add = async (e) => {
    e.preventDefault();
    setBusy(true);
    if (await onAdd(note)) setNote('');
    setBusy(false);
  };
  return (
    <section className="card staff-only">
      <h2>Internal notes <span className="badge lock">Staff only</span></h2>
      <p className="muted small">Never shown to the student. Notes are permanent and cannot be edited or deleted.</p>
      {notes.length === 0 && <p className="empty">No internal notes.</p>}
      <ul className="notes">
        {notes.map((n) => (
          <li key={n.id}>
            <div className="msg-head"><strong>{n.author.name}</strong><span>{formatDate(n.created_at)}</span></div>
            <p className="prewrap">{n.note}</p>
          </li>
        ))}
      </ul>
      {canAdd && (
        <form onSubmit={add} className="reply">
          <label htmlFor="note" className="sr-only">Internal note</label>
          <textarea id="note" rows={3} value={note} onChange={(e) => setNote(e.target.value)} maxLength={5000}
            placeholder="Add a factual, professional note…" />
          <button className="btn" disabled={busy || !note.trim()}>Add note</button>
        </form>
      )}
    </section>
  );
}

function CaseActions({ data, meta, staff, p, act, id }) {
  const next = meta.transitions[data.status] || [];
  const [assignee, setAssignee] = useState(data.assigned_staff?.id ?? '');
  useEffect(() => setAssignee(data.assigned_staff?.id ?? ''), [data.assigned_staff]);

  return (
    <section className="card">
      <h2>Manage case</h2>
      {p.can_claim && (
        <button type="button" className="btn primary block" onClick={() => act(`/cases/${id}/claim`, 'POST')}>
          Claim this case
        </button>
      )}

      {p.can_work && (
        <>
          <div className="field">
            <span className="label">Move status to</span>
            <div className="btn-row">
              {next.map((s) => (
                <button key={s} type="button" className="btn small"
                  onClick={() => act(`/cases/${id}/status`, 'PATCH', { status: s })}>{s}</button>
              ))}
            </div>
          </div>
          <div className="field">
            <label htmlFor="prio">Priority</label>
            <select id="prio" value={data.priority}
              onChange={(e) => act(`/cases/${id}/priority`, 'PATCH', { priority: e.target.value })}>
              {meta.priorities.map((x) => <option key={x}>{x}</option>)}
            </select>
          </div>
        </>
      )}

      {p.can_assign && (
        <div className="field">
          <label htmlFor="assign">Assigned staff member</label>
          <div className="inline">
            <select id="assign" value={assignee} onChange={(e) => setAssignee(e.target.value)}>
              <option value="">— Unassigned (triage queue) —</option>
              {staff.map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}
            </select>
            <button type="button" className="btn small"
              onClick={() => act(`/cases/${id}/assign`, 'PATCH', { staff_id: assignee === '' ? null : Number(assignee) })}>
              Save
            </button>
          </div>
        </div>
      )}

      {p.can_archive && (
        <button type="button" className="btn ghost block"
          onClick={() => window.confirm('Archive this closed case? It will be hidden from staff queues.') &&
            act(`/cases/${id}/archive`, 'POST')}>
          Archive case
        </button>
      )}

      {!p.can_work && !p.can_claim && !p.can_assign && !p.can_archive && (
        <p className="muted small">No actions available - this case is read-only for you.</p>
      )}
    </section>
  );
}
