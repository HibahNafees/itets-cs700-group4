import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { api } from '../api.js';
import { useAuth } from '../auth.jsx';
import { ErrorBox, Field, Loading, PageHeading, StatusBadge } from '../components/ui.jsx';
import { CONDITIONS, fieldLabel, formatDateTime, holderText } from '../format.js';

const EVENT_LABEL = {
  created: 'Created', imported: 'Imported', updated: 'Edited', assigned: 'Assigned',
  returned: 'Returned', status_changed: 'Status changed',
};
const STATUS_ACTION = {
  Available: 'Mark as Available', 'Under maintenance': 'Send to maintenance', Retired: 'Retire', Lost: 'Report as Lost',
};

export default function RecordDetail() {
  const { tag } = useParams();
  const location = useLocation();
  const { canEdit } = useAuth();
  const [rec, setRec] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [message, setMessage] = useState(location.state?.message || '');
  const [conflict, setConflict] = useState('');
  const [actionError, setActionError] = useState('');
  const [panel, setPanel] = useState(null); // 'assign' | 'return' | null
  const messageRef = useRef(null);

  const load = useCallback(() => api(`/api/equipment/${encodeURIComponent(tag)}`)
    .then((r) => { setRec(r); setLoadError(null); })
    .catch((e) => setLoadError(e)), [tag]);

  useEffect(() => { load(); }, [load]);

  async function done(msg) {
    await load(); // show the updated record before announcing the change
    setPanel(null);
    setConflict('');
    setActionError('');
    setMessage(msg);
    setTimeout(() => messageRef.current?.focus(), 0);
  }

  if (loadError) {
    return (
      <>
        <PageHeading title="Record not found">{loadError.status === 404 ? 'Record not found' : 'Could not load record'}</PageHeading>
        <ErrorBox>{loadError.message}</ErrorBox>
        <p><Link to="/equipment">Back to equipment list</Link></p>
      </>
    );
  }
  if (!rec) return <Loading what="Loading record" />;

  const status = rec.lifecycle_status;
  const showAssign = canEdit && (status === 'Available' || conflict);
  const showReturn = canEdit && status === 'Assigned';
  const allowed = rec.allowed_status_changes || [];

  return (
    <>
      <p className="breadcrumb"><Link to="/equipment">← Equipment</Link></p>
      <PageHeading
        title={rec.asset_tag}
        actions={canEdit && <Link className="btn btn-secondary" to={`/equipment/${encodeURIComponent(rec.asset_tag)}/edit`}>Edit record</Link>}
      >
        {rec.asset_tag}
      </PageHeading>
      <p className="subtitle"><StatusBadge status={status} /> <span>{rec.device_type || 'Device type missing'}</span></p>

      <div role="status" aria-live="polite" tabIndex={-1} ref={messageRef}
           className={message ? 'msg msg-ok' : 'sr-only'}>{message}</div>

      {rec.missing_fields.length > 0 && (
        <div className="msg msg-warn">
          <strong>Incomplete record.</strong> Missing: {rec.missing_fields.map(fieldLabel).join(', ')}.
        </div>
      )}

      <div className="detail-grid">
      <section className="card" aria-labelledby="fields-h">
        <h2 id="fields-h">Record</h2>
        <dl className="fields">
          <Item label="Asset tag" value={rec.asset_tag} />
          <Item label="Device type" value={rec.device_type} />
          <Item label="Serial number" value={rec.serial_number} mono />
          <Item label="Assigned employee or department"
                value={status === 'Assigned' ? (rec.holder ? holderText(rec.holder) : null) : 'Not assigned'} />
          <Item label="Location" value={rec.location} />
          <Item label="Condition" value={rec.condition} />
          <Item label="Purchase date" value={rec.purchase_date} />
          <Item label="Warranty end date" value={rec.warranty_end_date} />
          <div className="field-item"><dt>Lifecycle status</dt><dd><StatusBadge status={status} /></dd></div>
        </dl>
        {rec.holder && (
          <p className="muted small">Assigned {formatDateTime(rec.holder.assigned_at)} by {rec.holder.assigned_by}</p>
        )}
      </section>

      {canEdit && (showAssign || showReturn || allowed.length > 0) && (
        <section className="card" aria-labelledby="actions-h">
          <h2 id="actions-h">Actions</h2>
          <div className="action-row">
            {showAssign && (
              <button type="button" className="btn btn-primary" disabled={!!conflict || panel === 'assign'}
                      aria-describedby={conflict ? 'conflict-msg' : undefined}
                      onClick={() => { setPanel('assign'); setActionError(''); }}>
                Assign
              </button>
            )}
            {showReturn && (
              <button type="button" className="btn btn-primary" disabled={panel === 'return'}
                      onClick={() => { setPanel('return'); setActionError(''); }}>
                Record return
              </button>
            )}
          </div>

          <ErrorBox id="conflict-msg">{conflict}</ErrorBox>
          <ErrorBox>{actionError}</ErrorBox>

          {panel === 'assign' && (
            <AssignForm tag={rec.asset_tag} onCancel={() => setPanel(null)} onDone={done}
                        onConflict={(m) => { setPanel(null); setConflict(m); load(); }} />
          )}
          {panel === 'return' && (
            <ReturnForm rec={rec} onCancel={() => setPanel(null)} onDone={done} onError={setActionError} />
          )}
          {allowed.length > 0 && (
            <StatusChange rec={rec} allowed={allowed} onDone={done} onError={setActionError} />
          )}
        </section>
      )}
      </div>

      <section className="card" aria-labelledby="history-h">
        <h2 id="history-h">Change history</h2>
        <p className="muted">Newest first. The history is read-only for every role.</p>
        <ol className="history">
          {rec.history.map((h) => <HistoryItem key={h.id} h={h} />)}
        </ol>
      </section>
    </>
  );
}

function Item({ label, value, mono }) {
  return (
    <div className="field-item">
      <dt>{label}</dt>
      <dd className={mono ? 'mono' : undefined}>{value || <span className="missing">Missing</span>}</dd>
    </div>
  );
}

function AssignForm({ tag, onDone, onConflict, onCancel }) {
  const [kind, setKind] = useState('employee');
  const [employees, setEmployees] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [filter, setFilter] = useState('');
  const [target, setTarget] = useState('');
  const [error, setError] = useState('');
  const [fieldError, setFieldError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api('/api/employees').then((r) => setEmployees(r.employees)).catch((e) => setError(e.message));
    api('/api/departments').then((r) => setDepartments(r.departments)).catch((e) => setError(e.message));
  }, []);

  const f = filter.trim().toLowerCase();
  const shown = kind === 'employee'
    ? employees.filter((e) => !f || e.full_name.toLowerCase().includes(f) || e.department.toLowerCase().includes(f))
    : departments;

  async function submit(e) {
    e.preventDefault();
    setError('');
    setFieldError('');
    if (!target) {
      setFieldError(kind === 'employee' ? 'Choose an employee.' : 'Choose a department.');
      return;
    }
    setBusy(true);
    const body = kind === 'employee' ? { employee_id: Number(target) } : { department_id: Number(target) };
    try {
      const r = await api(`/api/equipment/${encodeURIComponent(tag)}/assign`, { method: 'POST', body });
      onDone(`${tag} assigned to ${r.holder?.name}.`);
    } catch (err) {
      if (err.status === 409) onConflict(err.message);
      else setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="panel" onSubmit={submit} noValidate aria-labelledby="assign-h">
      <h3 id="assign-h">Assign {tag}</h3>
      <ErrorBox>{error}</ErrorBox>
      <fieldset className="radio-row">
        <legend>Assign to</legend>
        <label><input type="radio" name="kind" value="employee" checked={kind === 'employee'}
                      onChange={() => { setKind('employee'); setTarget(''); }} /> An employee</label>
        <label><input type="radio" name="kind" value="department" checked={kind === 'department'}
                      onChange={() => { setKind('department'); setTarget(''); }} /> A department</label>
      </fieldset>
      {kind === 'employee' && (
        <Field label="Filter employees" hint="Type part of a name or department to shorten the list">
          {(p) => <input {...p} type="search" value={filter} onChange={(e) => setFilter(e.target.value)} />}
        </Field>
      )}
      <Field label={kind === 'employee' ? `Employee (${shown.length})` : 'Department'} error={fieldError}>
        {(p) => (
          <select {...p} value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="">— Choose —</option>
            {shown.map((o) => (
              <option key={o.id} value={o.id}>{kind === 'employee' ? `${o.full_name} — ${o.department}` : o.name}</option>
            ))}
          </select>
        )}
      </Field>
      <div className="action-row">
        <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? 'Assigning…' : 'Assign'}</button>
        <button type="button" className="btn btn-secondary" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

function ReturnForm({ rec, onDone, onError, onCancel }) {
  const [condition, setCondition] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    onError('');
    setBusy(true);
    try {
      await api(`/api/equipment/${encodeURIComponent(rec.asset_tag)}/return`, {
        method: 'POST', body: condition ? { condition } : {},
      });
      onDone(`${rec.asset_tag} returned. It is now Available.`);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="panel" onSubmit={submit} aria-labelledby="return-h">
      <h3 id="return-h">Record return of {rec.asset_tag}</h3>
      <p>Currently with: <strong>{holderText(rec.holder)}</strong></p>
      <Field label="Condition on return" hint={`Leave as is to keep “${rec.condition || 'not recorded'}”`}>
        {(p) => (
          <select {...p} value={condition} onChange={(e) => setCondition(e.target.value)}>
            <option value="">Keep current condition</option>
            {CONDITIONS.map((c) => <option key={c}>{c}</option>)}
          </select>
        )}
      </Field>
      <div className="action-row">
        <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? 'Saving…' : 'Confirm return'}</button>
        <button type="button" className="btn btn-secondary" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

function StatusChange({ rec, allowed, onDone, onError }) {
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  async function change(status) {
    onError('');
    if (status === 'Retired' && !window.confirm(`Retire ${rec.asset_tag}? Retired is final and cannot be undone.`)) return;
    setBusy(true);
    try {
      await api(`/api/equipment/${encodeURIComponent(rec.asset_tag)}/status`, {
        method: 'POST', body: { status, note: note.trim() || null },
      });
      setNote('');
      onDone(`${rec.asset_tag} is now ${status}.`);
    } catch (err) {
      onError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="panel panel-plain">
      <h3>Change status</h3>
      {rec.lifecycle_status === 'Assigned' && (
        <p className="muted small">To make it Available again, use Record return.</p>
      )}
      <Field label="Note (optional)" hint="Saved in the change history, e.g. why the device is Lost">
        {(p) => <input {...p} type="text" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />}
      </Field>
      <div className="action-row">
        {allowed.map((s) => (
          <button key={s} type="button" className={`btn ${s === 'Retired' || s === 'Lost' ? 'btn-danger' : 'btn-secondary'}`}
                  disabled={busy} onClick={() => change(s)}>
            {STATUS_ACTION[s] || s}
          </button>
        ))}
      </div>
    </div>
  );
}

function show(v) {
  if (v === null || v === undefined || v === '') return '—';
  if (typeof v === 'object') return holderText(v);
  return String(v);
}

function HistoryItem({ h }) {
  const d = h.details || {};
  const changes = Object.entries(d.changes || {});
  return (
    <li className="history-item">
      <div className="history-head">
        <span className="event-type">{EVENT_LABEL[h.event_type] || h.event_type}</span>
        <span className="muted">{formatDateTime(h.created_at)} · {h.actor}</span>
      </div>
      {d.summary && <p className="history-summary">{d.summary}</p>}
      {changes.length > 0 && (
        <table className="changes">
          <caption className="sr-only">Changes</caption>
          <thead><tr><th scope="col">Field</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
          <tbody>
            {changes.map(([field, c]) => (
              <tr key={field}>
                <th scope="row">{fieldLabel(field === 'holder' ? 'holder' : field)}</th>
                <td>{show(c.before)}</td>
                <td>{show(c.after)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {d.missing_fields?.length > 0 && (
        <p className="small">Imported with missing: {d.missing_fields.map(fieldLabel).join(', ')}</p>
      )}
      {d.note && <p className="small">Note: {d.note}</p>}
    </li>
  );
}
