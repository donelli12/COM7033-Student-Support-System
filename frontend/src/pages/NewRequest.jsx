import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api.js';
import { Alert, Field } from '../components/ui.jsx';

const HELP = {
  Academic: 'Extensions, mitigating circumstances, study skills, course concerns.',
  Financial: 'Hardship funds, budgeting, fee or funding problems.',
  Wellbeing: 'Stress, mental health, personal difficulties, feeling unsafe.',
  Disability: 'Reasonable adjustments, exam arrangements, support plans.',
  Accommodation: 'Repairs, housemates, moving, contract problems.',
  Other: "Anything else - we'll make sure it reaches the right team.",
};

export default function NewRequest() {
  const navigate = useNavigate();
  const [meta, setMeta] = useState(null);
  const [form, setForm] = useState({
    category: '', title: '', description: '', preferred_contact: 'Email',
    consent_to_share: false, privacy_acknowledged: false,
  });
  const [error, setError] = useState('');
  const [fields, setFields] = useState({});
  const [busy, setBusy] = useState(false);

  useEffect(() => { api('/cases/meta').then(setMeta).catch((e) => setError(e.message)); }, []);

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setFields({});
    try {
      const d = await api('/cases', { method: 'POST', body: form });
      navigate(`/cases/${d.id}`, { state: { created: d.reference } });
    } catch (err) {
      setError(err.message);
      setFields(err.fields);
    } finally {
      setBusy(false);
    }
  };

  if (!meta) return <Alert>{error}</Alert>;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>New support request</h1>
          <p className="lede">Tell us what's happening. Only the Student Support team can read this.</p>
        </div>
      </div>
      <Alert>{error}</Alert>
      <form className="card form" onSubmit={submit} noValidate>
        <fieldset className={`field ${fields.category ? 'has-error' : ''}`}>
          <legend>What do you need help with?</legend>
          <div className="category-grid">
            {meta.categories.map((c) => (
              <label key={c} className={`category-option ${form.category === c ? 'selected' : ''}`}>
                <input type="radio" name="category" value={c} checked={form.category === c} onChange={set('category')} />
                <strong>{c}</strong>
                <small>{HELP[c]}</small>
              </label>
            ))}
          </div>
          {fields.category && <small className="field-error">{fields.category}</small>}
        </fieldset>

        <Field label="Short summary" id="title" error={fields.title} hint="5–120 characters">
          <input id="title" value={form.title} onChange={set('title')} maxLength={120} />
        </Field>

        <Field label="Describe your situation" id="description" error={fields.description}
          hint={`Share only what you're comfortable with. ${form.description.length}/5000`}>
          <textarea id="description" rows={8} value={form.description} onChange={set('description')} maxLength={5000} />
        </Field>

        <Field label="How would you prefer we contact you?" id="preferred_contact">
          <select id="preferred_contact" value={form.preferred_contact} onChange={set('preferred_contact')}>
            {meta.contact_methods.map((m) => <option key={m}>{m}</option>)}
          </select>
        </Field>

        <label className="check">
          <input type="checkbox" checked={form.consent_to_share} onChange={set('consent_to_share')} />
          <span>
            <strong>Optional:</strong> I consent to the Student Support team sharing relevant details with other
            university services (e.g. my department or accommodation office) where this helps resolve my request.
          </span>
        </label>

        <label className={`check ${fields.privacy_acknowledged ? 'has-error' : ''}`}>
          <input type="checkbox" checked={form.privacy_acknowledged} onChange={set('privacy_acknowledged')} />
          <span>
            I understand my information is stored securely and encrypted, used only to provide support, and seen
            only by authorised Student Support staff. It may be shared without consent only where there is a
            serious risk to my safety or someone else's.
          </span>
        </label>
        {fields.privacy_acknowledged && <small className="field-error">{fields.privacy_acknowledged}</small>}

        <div className="actions">
          <button type="button" className="btn ghost" onClick={() => navigate('/my-cases')}>Cancel</button>
          <button className="btn primary" disabled={busy}>{busy ? 'Submitting…' : 'Submit request'}</button>
        </div>
      </form>
    </>
  );
}
