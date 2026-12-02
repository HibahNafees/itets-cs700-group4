import { useEffect, useId, useRef } from 'react';
import { statusSlug } from '../format.js';

/** Page <h1>: sets the document title and moves keyboard focus here when the page opens. */
export function PageHeading({ children, title, actions }) {
  const ref = useRef(null);
  // Keyed on the title string only, so re-renders don't steal focus.
  const name = title || (typeof children === 'string' ? children : '');
  useEffect(() => {
    document.title = name ? `${name} – ITETS` : 'ITETS';
    ref.current?.focus();
  }, [name]);
  return (
    <div className="page-head">
      <h1 tabIndex={-1} ref={ref}>{children}</h1>
      {actions && <div className="page-actions">{actions}</div>}
    </div>
  );
}

/** Status shown as text in a coloured badge (colour is never the only cue). */
export function StatusBadge({ status }) {
  return <span className={`badge badge-${statusSlug(status)}`}>{status}</span>;
}

/** Error box announced to screen readers. */
export function ErrorBox({ children, id }) {
  if (!children) return null;
  return <div className="msg msg-error" role="alert" id={id}>{children}</div>;
}

/** Success / info message announced politely. Always rendered so the live region exists. */
export function StatusMessage({ children }) {
  return <div role="status" aria-live="polite" className={children ? 'msg msg-ok' : 'sr-only'}>{children}</div>;
}

/** Labelled form control with an error linked through aria-describedby. */
export function Field({ label, error, hint, children, id: givenId }) {
  const autoId = useId();
  const id = givenId || autoId;
  const hintId = hint ? `${id}-hint` : undefined;
  const errId = error ? `${id}-error` : undefined;
  const describedBy = [hintId, errId].filter(Boolean).join(' ') || undefined;
  return (
    <div className={`field${error ? ' field-invalid' : ''}`}>
      <label htmlFor={id}>{label}</label>
      {hint && <p className="hint" id={hintId}>{hint}</p>}
      {children({ id, 'aria-describedby': describedBy, 'aria-invalid': error ? true : undefined })}
      {error && <p className="field-error" id={errId}>{error}</p>}
    </div>
  );
}

/** Horizontally scrollable table region that keyboard users can scroll too. */
export function TableWrap({ label, children }) {
  return (
    <div className="table-wrap" role="region" aria-label={label} tabIndex={0}>
      {children}
    </div>
  );
}

export function Loading({ what = 'Loading' }) {
  return <p className="loading" role="status">{what}…</p>;
}
