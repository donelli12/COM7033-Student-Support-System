import { useEffect, useState } from 'react';
import { api } from '../api.js';
import { Alert, CaseTable } from '../components/ui.jsx';
import { CaseFilters } from './StaffQueue.jsx';

export default function AdminDashboard() {
  const [stats, setStats] = useState(null);
  const [meta, setMeta] = useState(null);
  const [cases, setCases] = useState(null);
  const [status, setStatus] = useState('');
  const [category, setCategory] = useState('');
  const [archived, setArchived] = useState('0');
  const [error, setError] = useState('');

  useEffect(() => {
    api('/admin/stats').then(setStats).catch((e) => setError(e.message));
    api('/cases/meta').then(setMeta).catch(() => {});
  }, []);

  useEffect(() => {
    const q = new URLSearchParams({ archived });
    if (status) q.set('status', status);
    if (category) q.set('category', category);
    api(`/cases?${q}`).then((d) => setCases(d.cases)).catch((e) => setError(e.message));
  }, [status, category, archived]);

  const total = stats ? Object.values(stats.by_status).reduce((a, b) => a + b, 0) : 0;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Service overview</h1>
          <p className="lede">Caseload, staff workload and security signals.</p>
        </div>
      </div>
      <Alert>{error}</Alert>

      {stats && (
        <div className="stat-grid">
          <Stat label="Active cases" value={total} />
          <Stat label="New" value={stats.by_status.New || 0} />
          <Stat label="In progress" value={stats.by_status['In Progress'] || 0} />
          <Stat label="Awaiting student" value={stats.by_status['Awaiting Student'] || 0} />
          <Stat label="Unassigned & open" value={stats.unassigned_open} warn={stats.unassigned_open > 0} />
          <Stat label="Failed sign-ins (24h)" value={stats.failed_logins_24h} warn={stats.failed_logins_24h >= 10} />
        </div>
      )}

      {stats && (
        <div className="two-col">
          <section className="card">
            <h2>Cases by category</h2>
            <Bars data={stats.by_category} />
          </section>
          <section className="card">
            <h2>Staff workload (open cases)</h2>
            <Bars data={Object.fromEntries(stats.staff_workload.map((s) => [s.full_name, s.open_cases]))} />
          </section>
        </div>
      )}

      <section className="card">
        <div className="toolbar">
          <h2>All cases</h2>
          <div className="filters">
            <CaseFilters meta={meta} status={status} category={category} setStatus={setStatus} setCategory={setCategory} />
            <select aria-label="Archive filter" value={archived} onChange={(e) => setArchived(e.target.value)}>
              <option value="0">Active</option>
              <option value="1">Archived</option>
              <option value="all">Active + archived</option>
            </select>
          </div>
        </div>
        {cases && <CaseTable cases={cases} staffView empty="No cases match these filters." />}
      </section>
    </>
  );
}

function Stat({ label, value, warn }) {
  return (
    <div className={`stat ${warn ? 'warn' : ''}`}>
      <span className="stat-value">{value}</span>
      <span className="stat-label">{label}</span>
    </div>
  );
}

function Bars({ data }) {
  const entries = Object.entries(data);
  if (!entries.length) return <p className="empty">No data yet.</p>;
  const max = Math.max(...entries.map(([, v]) => v), 1);
  return (
    <ul className="bars">
      {entries.map(([k, v]) => (
        <li key={k}>
          <span className="bar-label">{k}</span>
          <span className="bar-track"><span className="bar-fill" style={{ width: `${(v / max) * 100}%` }} /></span>
          <span className="bar-value">{v}</span>
        </li>
      ))}
    </ul>
  );
}
