import { useEffect, useState } from 'react';
import { api } from '../api.js';
import { Alert, CaseTable } from '../components/ui.jsx';

const SCOPES = [['mine', 'My cases'], ['unassigned', 'Triage queue'], ['all', 'All visible']];

export function CaseFilters({ meta, status, category, setStatus, setCategory }) {
  if (!meta) return null;
  return (
    <div className="filters">
      <select aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)}>
        <option value="">All statuses</option>
        {meta.statuses.map((s) => <option key={s}>{s}</option>)}
      </select>
      <select aria-label="Filter by category" value={category} onChange={(e) => setCategory(e.target.value)}>
        <option value="">All categories</option>
        {meta.categories.map((c) => <option key={c}>{c}</option>)}
      </select>
    </div>
  );
}

export default function StaffQueue() {
  const [scope, setScope] = useState('mine');
  const [status, setStatus] = useState('');
  const [category, setCategory] = useState('');
  const [meta, setMeta] = useState(null);
  const [cases, setCases] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => { api('/cases/meta').then(setMeta).catch(() => {}); }, []);

  useEffect(() => {
    const q = new URLSearchParams({ scope });
    if (status) q.set('status', status);
    if (category) q.set('category', category);
    api(`/cases?${q}`).then((d) => setCases(d.cases)).catch((e) => setError(e.message));
  }, [scope, status, category]);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Case queue</h1>
          <p className="lede">Cases assigned to you and new requests waiting to be picked up.</p>
        </div>
      </div>
      <Alert>{error}</Alert>
      <section className="card">
        <div className="toolbar">
          <div className="tabs" role="tablist">
            {SCOPES.map(([k, label]) => (
              <button key={k} type="button" role="tab" aria-selected={scope === k}
                className={scope === k ? 'active' : ''} onClick={() => setScope(k)}>{label}</button>
            ))}
          </div>
          <CaseFilters meta={meta} status={status} category={category} setStatus={setStatus} setCategory={setCategory} />
        </div>
        {cases && <CaseTable cases={cases} staffView empty="No cases match these filters." />}
      </section>
    </>
  );
}
