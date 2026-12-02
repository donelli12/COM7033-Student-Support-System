import { Link } from 'react-router-dom';
import { formatDate } from '../api.js';

export function StatusBadge({ status }) {
  const cls = status.toLowerCase().replace(/\s+/g, '-');
  return <span className={`badge status-${cls}`}>{status}</span>;
}

export function PriorityBadge({ priority }) {
  if (!priority) return null;
  return <span className={`badge prio-${priority.toLowerCase()}`}>{priority}</span>;
}

export function Alert({ kind = 'error', children }) {
  if (!children) return null;
  return <div className={`alert ${kind}`} role={kind === 'error' ? 'alert' : 'status'}>{children}</div>;
}

export function Field({ label, error, hint, children, id }) {
  return (
    <div className={`field ${error ? 'has-error' : ''}`}>
      <label htmlFor={id}>{label}</label>
      {children}
      {hint && !error && <small className="hint">{hint}</small>}
      {error && <small className="field-error">{error}</small>}
    </div>
  );
}

export function CaseTable({ cases, staffView, empty }) {
  if (!cases.length) return <p className="empty">{empty}</p>;
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th>Reference</th>
            <th>Request</th>
            <th>Category</th>
            {staffView && <th>Student</th>}
            {staffView && <th>Priority</th>}
            <th>Status</th>
            <th>{staffView ? 'Assigned to' : 'Support adviser'}</th>
            <th>Last updated</th>
          </tr>
        </thead>
        <tbody>
          {cases.map((c) => (
            <tr key={c.id}>
              <td><Link to={`/cases/${c.id}`} className="ref">{c.reference}</Link></td>
              <td className="title-cell"><Link to={`/cases/${c.id}`}>{c.title}</Link></td>
              <td>{c.category}</td>
              {staffView && <td>{c.student?.name}</td>}
              {staffView && <td><PriorityBadge priority={c.priority} /></td>}
              <td><StatusBadge status={c.status} /></td>
              <td>{c.assigned_staff?.name || <span className="muted">Unassigned</span>}</td>
              <td className="nowrap">{formatDate(c.updated_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
