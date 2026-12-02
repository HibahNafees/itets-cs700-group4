import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api } from '../api.js';
import { useAuth } from '../auth.jsx';
import { ErrorBox, Field, Loading, PageHeading, StatusBadge } from '../components/ui.jsx';
import { CONDITIONS, DEVICE_TYPES, fieldLabel } from '../format.js';

const EMPTY = { asset_tag: '', device_type: '', serial_number: '', location_id: '', condition: '',
                purchase_date: '', warranty_end_date: '' };
const ORDER = ['asset_tag', 'device_type', 'serial_number', 'location_id', 'condition', 'purchase_date',
               'warranty_end_date', 'lifecycle_status'];

export default function RecordForm({ mode }) {
  const isNew = mode === 'new';
  const { tag } = useParams();
  const navigate = useNavigate();
  const { canEdit } = useAuth();
  const [values, setValues] = useState(EMPTY);
  const [current, setCurrent] = useState(null);
  const [locations, setLocations] = useState([]);
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState('');
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(isNew);
  const summaryRef = useRef(null);

  useEffect(() => {
    api('/api/locations').then((r) => setLocations(r.locations)).catch(() => {});
    if (!isNew) {
      api(`/api/equipment/${encodeURIComponent(tag)}`)
        .then((r) => {
          setCurrent(r);
          setValues({
            asset_tag: r.asset_tag, device_type: r.device_type || '', serial_number: r.serial_number || '',
            location_id: r.location_id ? String(r.location_id) : '', condition: r.condition || '',
            purchase_date: r.purchase_date || '', warranty_end_date: r.warranty_end_date || '',
          });
          setLoaded(true);
        })
        .catch((e) => { setFormError(e.message); setLoaded(true); });
    }
  }, [isNew, tag]);

  if (!canEdit) {
    return (
      <>
        <PageHeading>Not allowed</PageHeading>
        <p>Your role can view records but not create or edit them.</p>
      </>
    );
  }
  if (!loaded) return <Loading what="Loading record" />;

  const set = (k) => (e) => setValues((v) => ({ ...v, [k]: e.target.value }));
  const prop = (k) => ({ value: values[k], onChange: set(k), name: k });

  async function submit(e) {
    e.preventDefault();
    setErrors({});
    setFormError('');
    setBusy(true);
    const body = {
      device_type: values.device_type, serial_number: values.serial_number,
      location_id: values.location_id ? Number(values.location_id) : null, condition: values.condition || null,
      purchase_date: values.purchase_date, warranty_end_date: values.warranty_end_date,
    };
    try {
      if (isNew) {
        const r = await api('/api/equipment', { method: 'POST', body: { asset_tag: values.asset_tag, ...body } });
        navigate(`/equipment/${encodeURIComponent(r.asset_tag)}`, { state: { message: `${r.asset_tag} created.` } });
      } else {
        const r = await api(`/api/equipment/${encodeURIComponent(tag)}`, { method: 'PUT', body });
        navigate(`/equipment/${encodeURIComponent(r.asset_tag)}`, { state: { message: 'Changes saved.' } });
      }
    } catch (err) {
      if (err.status === 400 && Object.keys(err.fields).length) {
        setErrors(err.fields);
      } else if (err.status === 409) {
        const field = err.code === 'duplicate_serial_number' ? 'serial_number' : 'asset_tag';
        setErrors({ [field]: err.message });
      } else {
        setFormError(err.message);
      }
      setTimeout(() => summaryRef.current?.focus(), 0);
    } finally {
      setBusy(false);
    }
  }

  const errorKeys = ORDER.filter((k) => errors[k]).concat(Object.keys(errors).filter((k) => !ORDER.includes(k)));
  const title = isNew ? 'New equipment record' : `Edit ${tag}`;

  return (
    <>
      <p className="breadcrumb">
        <Link to={isNew ? '/equipment' : `/equipment/${encodeURIComponent(tag)}`}>← {isNew ? 'Equipment' : tag}</Link>
      </p>
      <PageHeading title={title}>{title}</PageHeading>
      {isNew && <p className="muted">All fields are required. New records always start as Available.</p>}

      {errorKeys.length > 0 && (
        <div className="msg msg-error" role="alert" tabIndex={-1} ref={summaryRef}>
          <p><strong>Please fix {errorKeys.length === 1 ? 'this field' : `these ${errorKeys.length} fields`}:</strong></p>
          <ul>
            {errorKeys.map((k) => (
              <li key={k}><a href={`#f-${k}`}>{fieldLabel(k)}</a>: {errors[k]}</li>
            ))}
          </ul>
        </div>
      )}
      <ErrorBox>{formError}</ErrorBox>

      <form className="card record-form" onSubmit={submit} noValidate>
        <div className="form-grid">
          {isNew ? (
            <Field label="Asset tag" id="f-asset_tag" error={errors.asset_tag} hint="e.g. LAP-1201 (stored in upper case)">
              {(p) => <input {...p} {...prop('asset_tag')} maxLength={20} autoComplete="off" />}
            </Field>
          ) : (
            <div className="field">
              <span className="label-like">Asset tag</span>
              <p className="static-value">{tag} <span className="muted small">(can't be changed)</span></p>
            </div>
          )}
          <Field label="Device type" id="f-device_type" error={errors.device_type}>
            {(p) => (
              <>
                <input {...p} {...prop('device_type')} list="device-types" maxLength={40} autoComplete="off" />
                <datalist id="device-types">{DEVICE_TYPES.map((t) => <option key={t} value={t} />)}</datalist>
              </>
            )}
          </Field>
          <Field label="Serial number" id="f-serial_number" error={errors.serial_number}>
            {(p) => <input {...p} {...prop('serial_number')} maxLength={50} autoComplete="off" />}
          </Field>
          <Field label="Location" id="f-location_id" error={errors.location_id}>
            {(p) => (
              <select {...p} {...prop('location_id')}>
                <option value="">— Choose a location —</option>
                {locations.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
              </select>
            )}
          </Field>
          <Field label="Condition" id="f-condition" error={errors.condition}>
            {(p) => (
              <select {...p} {...prop('condition')}>
                <option value="">— Choose a condition —</option>
                {CONDITIONS.map((c) => <option key={c}>{c}</option>)}
              </select>
            )}
          </Field>
          <Field label="Purchase date" id="f-purchase_date" error={errors.purchase_date}>
            {(p) => <input {...p} {...prop('purchase_date')} type="date" />}
          </Field>
          <Field label="Warranty end date" id="f-warranty_end_date" error={errors.warranty_end_date}
                 hint="Not before the purchase date">
            {(p) => <input {...p} {...prop('warranty_end_date')} type="date" />}
          </Field>
          <div className="field">
            <span className="label-like">Lifecycle status</span>
            <p className="static-value">
              <StatusBadge status={isNew ? 'Available' : current?.lifecycle_status} />{' '}
              <span className="muted small">{isNew ? 'New records start as Available' : 'Change it from the record page'}</span>
            </p>
            {errors.lifecycle_status && <p className="field-error" id="f-lifecycle_status">{errors.lifecycle_status}</p>}
          </div>
        </div>
        <div className="action-row">
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? 'Saving…' : isNew ? 'Create record' : 'Save changes'}
          </button>
          <Link className="btn btn-secondary" to={isNew ? '/equipment' : `/equipment/${encodeURIComponent(tag)}`}>Cancel</Link>
        </div>
      </form>
    </>
  );
}
