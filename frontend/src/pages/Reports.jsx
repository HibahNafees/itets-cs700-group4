import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api.js';
import { ErrorBox, Field, Loading, PageHeading, StatusBadge, TableWrap } from '../components/ui.jsx';
import { downloadCsv, today } from '../csv.js';
import { fieldLabel, holderText, num } from '../format.js';

const TABS = [
  { id: 'inventory', label: 'Inventory counts' },
  { id: 'warranty', label: 'Warranty ending' },
  { id: 'missing', label: 'Missing fields' },
];

export default function Reports() {
  const [params, setParams] = useSearchParams();
  const active = TABS.some((t) => t.id === params.get('tab')) ? params.get('tab') : 'inventory';
  const tabRefs = useRef({});

  function select(id, focus) {
    setParams({ tab: id }, { replace: true });
    if (focus) setTimeout(() => tabRefs.current[id]?.focus(), 0);
  }

  function onKeyDown(e) {
    const i = TABS.findIndex((t) => t.id === active);
    const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: TABS.length - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    select(TABS[(next + TABS.length) % TABS.length].id, true);
  }

  return (
    <>
      <PageHeading title="Reports">Reports</PageHeading>
      <div className="tabs" role="tablist" aria-label="Reports" onKeyDown={onKeyDown}>
        {TABS.map((t) => (
          <button key={t.id} type="button" role="tab" id={`tab-${t.id}`} aria-controls={`panel-${t.id}`}
                  aria-selected={active === t.id} tabIndex={active === t.id ? 0 : -1}
                  ref={(el) => { tabRefs.current[t.id] = el; }}
                  className={`tab${active === t.id ? ' tab-active' : ''}`} onClick={() => select(t.id)}>
            {t.label}
          </button>
        ))}
      </div>
      <div className="tab-panel" role="tabpanel" id={`panel-${active}`} aria-labelledby={`tab-${active}`}>
        {active === 'inventory' && <Inventory />}
        {active === 'warranty' && <Warranty />}
        {active === 'missing' && <Missing />}
      </div>
    </>
  );
}

function ExportButton({ name, columns, rows }) {
  return (
    <button type="button" className="btn btn-secondary btn-small" disabled={!rows.length}
            onClick={() => downloadCsv(`itets-${name}-${today()}.csv`, columns, rows)}>
      Export CSV
    </button>
  );
}

function useReport(path, query) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const key = JSON.stringify(query || {});
  useEffect(() => {
    setError('');
    api(path, { query }).then(setData).catch((e) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, key]);
  return { data, error };
}

function CountTable({ title, name, firstHeader, rows, renderFirst, total }) {
  const columns = [{ header: firstHeader, value: (r) => r.label }, { header: 'Count', value: (r) => r.count }];
  return (
    <section className="card report-block" aria-labelledby={`h-${name}`}>
      <div className="block-head">
        <h2 id={`h-${name}`}>{title}</h2>
        <ExportButton name={`inventory-${name}`} columns={columns} rows={rows} />
      </div>
      <table className="data-table compact">
        <thead><tr><th scope="col">{firstHeader}</th><th scope="col" className="num">Count</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label}><th scope="row">{renderFirst ? renderFirst(r) : r.label}</th><td className="num">{num(r.count)}</td></tr>
          ))}
        </tbody>
        <tfoot><tr><th scope="row">Total</th><td className="num"><strong>{num(total)}</strong></td></tr></tfoot>
      </table>
    </section>
  );
}

function Inventory() {
  const { data, error } = useReport('/api/reports/inventory');
  if (error) return <ErrorBox>{error}</ErrorBox>;
  if (!data) return <Loading what="Loading inventory" />;
  return (
    <>
      <p className="lead"><strong>{num(data.total)}</strong> devices in total.</p>
      <div className="report-grid">
        <CountTable title="By status" name="status" firstHeader="Status" total={data.total}
                    rows={data.by_status.map((r) => ({ label: r.status, count: r.count }))}
                    renderFirst={(r) => <StatusBadge status={r.label} />} />
        <CountTable title="By device type" name="type" firstHeader="Device type" total={data.total}
                    rows={data.by_device_type.map((r) => ({ label: r.device_type, count: r.count }))} />
        <CountTable title="By department" name="department" firstHeader="Department" total={data.total}
                    rows={data.by_department.map((r) => ({ label: r.department, count: r.count }))} />
      </div>
    </>
  );
}

function Warranty() {
  const [days, setDays] = useState('90');
  const [applied, setApplied] = useState('90');
  const { data, error } = useReport('/api/reports/warranty', { days: applied });
  const rows = data?.items || [];
  const columns = [
    { header: 'Asset tag', value: (r) => r.asset_tag },
    { header: 'Device type', value: (r) => r.device_type },
    { header: 'Status', value: (r) => r.lifecycle_status },
    { header: 'Assigned to', value: (r) => (r.holder ? holderText(r.holder) : '') },
    { header: 'Location', value: (r) => r.location },
    { header: 'Warranty end date', value: (r) => r.warranty_end_date },
    { header: 'Days left', value: (r) => r.days_left },
  ];
  return (
    <section aria-labelledby="h-warranty">
      <h2 id="h-warranty">Warranty ending in the next {data?.days ?? applied} days</h2>
      <p className="muted">Devices that are not Retired or Lost, soonest first.</p>
      <form className="inline-form" onSubmit={(e) => { e.preventDefault(); setApplied(days.trim()); }} noValidate>
        <Field label="Days ahead (1–365)">
          {(p) => <input {...p} type="number" min={1} max={365} inputMode="numeric" value={days}
                         onChange={(e) => setDays(e.target.value)} className="input-short" />}
        </Field>
        <button type="submit" className="btn btn-primary">Update</button>
        <ExportButton name={`warranty-${data?.days ?? applied}d`} columns={columns} rows={rows} />
      </form>
      <ErrorBox>{error}</ErrorBox>
      {data && !error && (
        <>
          <p className="result-count"><strong>{num(data.count)}</strong> devices</p>
          <TableWrap label="Warranty ending">
            <table className="data-table">
              <thead><tr>{columns.map((c) => <th key={c.header} scope="col">{c.header}</th>)}</tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.asset_tag}>
                    <th scope="row"><Link to={`/equipment/${encodeURIComponent(r.asset_tag)}`}>{r.asset_tag}</Link></th>
                    <td>{r.device_type}</td>
                    <td><StatusBadge status={r.lifecycle_status} /></td>
                    <td>{holderText(r.holder)}</td>
                    <td>{r.location || <span className="missing">Missing</span>}</td>
                    <td>{r.warranty_end_date}</td>
                    <td className="num">{r.days_left}</td>
                  </tr>
                ))}
                {!rows.length && <tr><td colSpan={7} className="empty">No warranties end in this period.</td></tr>}
              </tbody>
            </table>
          </TableWrap>
        </>
      )}
    </section>
  );
}

function Missing() {
  const { data, error } = useReport('/api/reports/missing-fields');
  if (error) return <ErrorBox>{error}</ErrorBox>;
  if (!data) return <Loading what="Loading missing-fields report" />;
  const rows = data.items;
  const columns = [
    { header: 'Asset tag', value: (r) => r.asset_tag },
    { header: 'Device type', value: (r) => r.device_type },
    { header: 'Status', value: (r) => r.lifecycle_status },
    { header: 'Location', value: (r) => r.location },
    { header: 'Missing fields', value: (r) => r.missing_fields.map(fieldLabel).join('; ') },
  ];
  return (
    <section aria-labelledby="h-missing">
      <h2 id="h-missing">Record completeness</h2>
      <div className="stat-row">
        <div className="stat">
          <span className="stat-value">{data.completeness_pct.toFixed(1)}%</span>
          <span className="stat-label">complete</span>
        </div>
        <p>
          <strong>{num(data.complete_count)}</strong> of <strong>{num(data.active_count)}</strong> active
          (not Retired) records have all nine required fields. <strong>{num(data.incomplete_count)}</strong> are incomplete.
        </p>
        <ExportButton name="missing-fields" columns={columns} rows={rows} />
      </div>
      <TableWrap label="Incomplete records">
        <table className="data-table">
          <thead><tr>{columns.map((c) => <th key={c.header} scope="col">{c.header}</th>)}</tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.asset_tag}>
                <th scope="row"><Link to={`/equipment/${encodeURIComponent(r.asset_tag)}`}>{r.asset_tag}</Link></th>
                <td>{r.device_type || <span className="missing">Missing</span>}</td>
                <td><StatusBadge status={r.lifecycle_status} /></td>
                <td>{r.location || <span className="missing">Missing</span>}</td>
                <td>{r.missing_fields.map(fieldLabel).join(', ')}</td>
              </tr>
            ))}
            {!rows.length && <tr><td colSpan={5} className="empty">Every active record is complete.</td></tr>}
          </tbody>
        </table>
      </TableWrap>
    </section>
  );
}
