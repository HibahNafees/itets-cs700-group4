import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api.js';
import { useAuth } from '../auth.jsx';
import { ErrorBox, Field, Loading, PageHeading, StatusBadge, TableWrap } from '../components/ui.jsx';
import { STATUSES, holderText, num } from '../format.js';

const FILTERS = ['q', 'status', 'department_id', 'location_id'];

export default function EquipmentList() {
  const { canEdit } = useAuth();
  const [params, setParams] = useSearchParams();
  const [qText, setQText] = useState(params.get('q') || '');
  const [lookups, setLookups] = useState({ departments: [], locations: [] });
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const current = Object.fromEntries(FILTERS.map((k) => [k, params.get(k) || '']));
  const page = Number(params.get('page') || 1);
  const key = params.toString();

  useEffect(() => {
    Promise.all([api('/api/departments'), api('/api/locations')])
      .then(([d, l]) => setLookups({ departments: d.departments, locations: l.locations }))
      .catch(() => {});
  }, []);

  useEffect(() => {
    setLoading(true);
    setError('');
    api('/api/equipment', { query: { ...current, page } })
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  function update(changes) {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) {
      if (v === '' || v === null || v === undefined) next.delete(k);
      else next.set(k, v);
    }
    if (!('page' in changes)) next.delete('page');
    setParams(next);
  }

  const filtered = FILTERS.some((k) => current[k]);

  return (
    <>
      <PageHeading
        title="Equipment"
        actions={canEdit && <Link className="btn btn-primary" to="/equipment/new">New record</Link>}
      >
        Equipment
      </PageHeading>

      <form className="search-bar" role="search" onSubmit={(e) => { e.preventDefault(); update({ q: qText.trim() }); }}>
        <Field label="Search" hint={canEdit
          ? 'Asset tag, serial, type, location, department, status or employee name'
          : 'Asset tag, serial, type, location, department or status'}>
          {(p) => <input {...p} type="search" value={qText} onChange={(e) => setQText(e.target.value)} />}
        </Field>
        <Field label="Status">
          {(p) => (
            <select {...p} value={current.status} onChange={(e) => update({ status: e.target.value })}>
              <option value="">All statuses</option>
              {STATUSES.map((s) => <option key={s}>{s}</option>)}
            </select>
          )}
        </Field>
        <Field label="Department">
          {(p) => (
            <select {...p} value={current.department_id} onChange={(e) => update({ department_id: e.target.value })}>
              <option value="">All departments</option>
              {lookups.departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          )}
        </Field>
        <Field label="Location">
          {(p) => (
            <select {...p} value={current.location_id} onChange={(e) => update({ location_id: e.target.value })}>
              <option value="">All locations</option>
              {lookups.locations.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
            </select>
          )}
        </Field>
        <div className="search-buttons">
          <button type="submit" className="btn btn-primary">Search</button>
          {filtered && (
            <button type="button" className="btn btn-secondary"
                    onClick={() => { setQText(''); setParams(new URLSearchParams()); }}>
              Clear
            </button>
          )}
        </div>
      </form>

      <ErrorBox>{error}</ErrorBox>

      <p className="result-count" role="status" aria-live="polite">
        {data && !loading && <><strong>{num(data.total)}</strong> of {num(data.total_all)} records</>}
        {loading && 'Loading records…'}
      </p>

      {data && (
        <>
          <TableWrap label="Equipment records">
            <table className="data-table">
              <caption className="sr-only">Equipment records, page {data.page} of {data.pages}</caption>
              <thead>
                <tr>
                  <th scope="col">Asset tag</th>
                  <th scope="col">Type</th>
                  <th scope="col">Status</th>
                  <th scope="col">Assigned to</th>
                  <th scope="col">Location</th>
                  <th scope="col">Serial number</th>
                  <th scope="col">Warranty end</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((r) => (
                  <tr key={r.asset_tag}>
                    <th scope="row"><Link to={`/equipment/${encodeURIComponent(r.asset_tag)}`}>{r.asset_tag}</Link></th>
                    <td>{r.device_type || <span className="missing">Missing</span>}</td>
                    <td><StatusBadge status={r.lifecycle_status} /></td>
                    <td>{holderText(r.holder)}</td>
                    <td>{r.location || <span className="missing">Missing</span>}</td>
                    <td className="mono">{r.serial_number || <span className="missing">Missing</span>}</td>
                    <td>{r.warranty_end_date || <span className="missing">Missing</span>}</td>
                  </tr>
                ))}
                {data.items.length === 0 && (
                  <tr><td colSpan={7} className="empty">No records match. Try a different search or clear the filters.</td></tr>
                )}
              </tbody>
            </table>
          </TableWrap>

          {data.pages > 1 && (
            <nav className="pager" aria-label="Pagination">
              <button type="button" className="btn btn-secondary" disabled={page <= 1}
                      onClick={() => update({ page: page - 1 })}>
                ← Previous
              </button>
              <span>Page {data.page} of {data.pages}</span>
              <button type="button" className="btn btn-secondary" disabled={page >= data.pages}
                      onClick={() => update({ page: page + 1 })}>
                Next →
              </button>
            </nav>
          )}
        </>
      )}
      {!data && loading && <Loading what="Loading records" />}
    </>
  );
}
