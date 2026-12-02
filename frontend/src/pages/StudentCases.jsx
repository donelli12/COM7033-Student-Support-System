import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api.js';
import { useAuth } from '../auth.jsx';
import { Alert, CaseTable } from '../components/ui.jsx';

export default function StudentCases() {
  const { user } = useAuth();
  const [cases, setCases] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api('/cases').then((d) => setCases(d.cases)).catch((e) => setError(e.message));
  }, []);

  const open = cases?.filter((c) => c.status !== 'Closed').length ?? 0;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Hello, {user.full_name.split(' ')[0]}</h1>
          <p className="lede">
            {cases ? `You have ${open} open request${open === 1 ? '' : 's'}.` : 'Loading your requests…'}
          </p>
        </div>
        <Link to="/my-cases/new" className="btn primary">New support request</Link>
      </div>
      <Alert>{error}</Alert>

      {cases && (
        <section className="card">
          <h2>Your requests</h2>
          <CaseTable cases={cases} empty="You haven't made any support requests yet." />
        </section>
      )}

      <section className="card soft">
        <h2>Need help right now?</h2>
        <p>
          This service is not for emergencies. If you or someone else is at immediate risk, call <strong>999</strong>.
          For urgent emotional support at any time you can call Samaritans on <strong>116 123</strong>.
        </p>
      </section>
    </>
  );
}
