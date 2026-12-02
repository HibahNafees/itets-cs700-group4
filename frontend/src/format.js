export const STATUSES = ['Available', 'Assigned', 'Under maintenance', 'Retired', 'Lost'];
export const CONDITIONS = ['New', 'Good', 'Fair', 'Poor'];
export const DEVICE_TYPES = ['Laptop', 'Desktop', 'Monitor', 'Phone', 'Docking station', 'Printer'];

export const FIELD_LABELS = {
  asset_tag: 'Asset tag',
  device_type: 'Device type',
  serial_number: 'Serial number',
  holder: 'Assigned employee or department',
  location: 'Location',
  location_id: 'Location',
  condition: 'Condition',
  purchase_date: 'Purchase date',
  warranty_end_date: 'Warranty end date',
  lifecycle_status: 'Lifecycle status',
};

export const fieldLabel = (f) => FIELD_LABELS[f] || f.replace(/_/g, ' ');

const nf = new Intl.NumberFormat('en-US');
export const num = (n) => nf.format(n ?? 0);

/** "Maya Ortiz (Finance)", "Assigned (name hidden) · Finance", "Finance (department)" or "—". */
export function holderText(h) {
  if (!h) return '—';
  if (h.type === 'department') return `${h.name} (department)`;
  if (h.name === 'Assigned (name hidden)') return `${h.name} · ${h.department}`;
  return h.department ? `${h.name} (${h.department})` : h.name;
}

/** Server datetimes are UTC without an offset, sometimes with microseconds. */
export function formatDateTime(iso) {
  if (!iso) return '';
  const trimmed = iso.replace(/(\.\d{3})\d+/, '$1');
  const d = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(trimmed) ? trimmed : `${trimmed}Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
}

export const statusSlug = (s) => (s || '').toLowerCase().replace(/\s+/g, '-');
