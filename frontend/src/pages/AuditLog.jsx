import { useEffect, useState } from 'react';
import { api, formatDate } from '../api.js';
import { Alert } from '../components/ui.jsx';

const PAGE = 50;

export default function AuditLog() {
  const [entries, setEntries] = useState([]);
  const [total, setTotal] = useState(0);
  const [actions, setActions] = useState([]);
  const [action, setAction] = useState('');
  const [outcome, setOutcome] = useState('');
  const [offset, setOffset] = useState(0);
  const [verify, setVerify] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const q = new URLSearchParams({ limit: PAGE, offset });
    if (action) q.set('action', action);
    if (outcome) q.set('outcome', outcome);
    api(`/admin/audit?${q}`)
      .then((d) => { setEntries(d.entries); setTotal(d.total); setActions(d.actions); })
      .catch((e) => setError(e.message));
  }, [action, outcome, offset]);

  const runVerify = () => {
    setVerify(null);
    api('/admin/audit/verify').then(setVerify).catch((e) => setError(e.message));
  };

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Audit log</h1>
          <p className="lede">
            Append-only, hash-chained record of sign-ins, case access and changes. It never contains case content.
          </p>
        </div>
        <button type="button" className="btn primary" onClick={runVerify}>Verify integrity</button>
      </div>
      <Alert>{error}</Alert>
      {verify && (
        <Alert kind={verify.valid ? 'success' : 'error'}>
          {verify.valid
            ? `Integrity verified: all ${verify.entries_checked} entries are unaltered.`
            : `TAMPERING DETECTED at entry #${verify.first_invalid_entry}. Escalate to Information Security immediately.`}
        </Alert>
      )}

      <section className="card">
        <div className="toolbar">
          <h2>{total} entries</h2>
          <div className="filters">
            <select aria-label="Filter by action" value={action} onChange={(e) => { setOffset(0); setAction(e.target.value); }}>
              <option value="">All actions</option>
              {actions.map((a) => <option key={a}>{a}</option>)}
            </select>
            <select aria-label="Filter by outcome" value={outcome} onChange={(e) => { setOffset(0); setOutcome(e.target.value); }}>
              <option value="">All outcomes</option>
              <option value="success">Success</option>
              <option value="failure">Failure</option>
              <option value="denied">Denied</option>
            </select>
          </div>
        </div>
        <div className="table-wrap">
          <table className="table compact">
            <thead>
              <tr><th>#</th><th>Time</th><th>User</th><th>Action</th><th>Record</th><th>Outcome</th><th>IP</th><th>Details</th><th>Hash</th></tr>
            </thead>
            <tbody>
              {entries.map((e) => (
                <tr key={e.id}>
                  <td>{e.id}</td>
                  <td className="nowrap">{formatDate(e.timestamp)}</td>
                  <td>{e.user}{e.role && <small className="muted"> · {e.role}</small>}</td>
                  <td><code>{e.action}</code></td>
                  <td>{e.entity_type ? `${e.entity_type}${e.entity_id ? ` #${e.entity_id}` : ''}` : '—'}</td>
                  <td><span className={`badge outcome-${e.outcome}`}>{e.outcome}</span></td>
                  <td className="nowrap">{e.ip_address}</td>
                  <td className="details">{e.details ? JSON.stringify(e.details) : ''}</td>
                  <td><code className="muted">{e.hash}</code></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="pager">
          <button type="button" className="btn small" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
            ← Newer
          </button>
          <span className="muted small">{total ? `${offset + 1}–${Math.min(offset + PAGE, total)} of ${total}` : ''}</span>
          <button type="button" className="btn small" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>
            Older →
          </button>
        </div>
      </section>
    </>
  );
}
