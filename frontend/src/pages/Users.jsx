import { useCallback, useEffect, useState } from 'react';
import { api } from '../api.js';
import { useAuth } from '../auth.jsx';
import { ErrorBox, Field, Loading, PageHeading, StatusMessage, TableWrap } from '../components/ui.jsx';
import { formatDateTime } from '../format.js';

const ROLES = [['admin', 'Admin'], ['staff', 'IT Staff'], ['viewer', 'Viewer']];
const ROLE_LABEL = Object.fromEntries(ROLES);

export default function Users() {
  const { isAdmin, user: me } = useAuth();
  const [users, setUsers] = useState(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  const load = useCallback(() => api('/api/users').then((r) => setUsers(r.users)).catch((e) => setError(e.message)), []);
  useEffect(() => { if (isAdmin) load(); }, [isAdmin, load]);

  if (!isAdmin) {
    return (
      <>
        <PageHeading>Users</PageHeading>
        <p>Only administrators can manage user accounts.</p>
      </>
    );
  }

  async function patch(u, body, msg) {
    setError('');
    setMessage('');
    try {
      await api(`/api/users/${u.id}`, { method: 'PATCH', body });
      setMessage(msg);
      load();
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <>
      <PageHeading title="Users">Users</PageHeading>
      <StatusMessage>{message}</StatusMessage>
      <ErrorBox>{error}</ErrorBox>

      <section className="card" aria-labelledby="users-h">
        <h2 id="users-h">Accounts</h2>
        {!users ? <Loading what="Loading users" /> : (
          <TableWrap label="User accounts">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Username</th><th scope="col">Role</th><th scope="col">Status</th>
                  <th scope="col">Created</th><th scope="col">Account</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <UserRow key={u.id} u={u} self={u.id === me.id} onPatch={patch} />
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </section>

      <CreateUser onCreated={(u) => { setMessage(`User ${u.username} created as ${ROLE_LABEL[u.role]}.`); load(); }} />
    </>
  );
}

function UserRow({ u, self, onPatch }) {
  const [role, setRole] = useState(u.role);
  useEffect(() => setRole(u.role), [u.role]);
  const selectId = `role-${u.id}`;
  return (
    <tr>
      <th scope="row">{u.username}{self && <span className="muted small"> (you)</span>}</th>
      <td>
        <div className="inline-controls">
          <label htmlFor={selectId} className="sr-only">Role for {u.username}</label>
          <select id={selectId} value={role} disabled={self} onChange={(e) => setRole(e.target.value)}>
            {ROLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          {role !== u.role && (
            <button type="button" className="btn btn-primary btn-small"
                    onClick={() => onPatch(u, { role }, `${u.username} is now ${ROLE_LABEL[role]}.`)}>
              Save role
            </button>
          )}
        </div>
      </td>
      <td><span className={`badge ${u.active ? 'badge-available' : 'badge-retired'}`}>{u.active ? 'Active' : 'Disabled'}</span></td>
      <td>{formatDateTime(u.created_at)}</td>
      <td>
        {self ? <span className="muted small">You can't disable yourself</span> : (
          <button type="button" className={`btn btn-small ${u.active ? 'btn-danger' : 'btn-secondary'}`}
                  aria-label={`${u.active ? 'Disable' : 'Enable'} ${u.username}`}
                  onClick={() => onPatch(u, { active: !u.active }, `${u.username} ${u.active ? 'disabled' : 'enabled'}.`)}>
            {u.active ? 'Disable' : 'Enable'}
          </button>
        )}
      </td>
    </tr>
  );
}

function CreateUser({ onCreated }) {
  const [values, setValues] = useState({ username: '', password: '', role: 'viewer' });
  const [errors, setErrors] = useState({});
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setValues((v) => ({ ...v, [k]: e.target.value }));

  async function submit(e) {
    e.preventDefault();
    setErrors({});
    setError('');
    setBusy(true);
    try {
      const u = await api('/api/users', { method: 'POST', body: values });
      setValues({ username: '', password: '', role: 'viewer' });
      onCreated(u);
    } catch (err) {
      if (err.status === 400 && Object.keys(err.fields).length) setErrors(err.fields);
      else if (err.status === 409) setErrors({ username: err.message });
      else setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card" aria-labelledby="create-h">
      <h2 id="create-h">Create a user</h2>
      <ErrorBox>{error}</ErrorBox>
      {Object.keys(errors).length > 0 && (
        <div className="msg msg-error" role="alert">
          Please fix: {['username', 'password', 'role'].filter((k) => errors[k]).map((k) => k[0].toUpperCase() + k.slice(1)).join(', ')}.
        </div>
      )}
      <form className="form-grid" onSubmit={submit} noValidate>
        <Field label="Username" error={errors.username} hint="3–60 letters, digits, dots, dashes or underscores">
          {(p) => <input {...p} value={values.username} onChange={set('username')} autoComplete="off" />}
        </Field>
        <Field label="Password" error={errors.password} hint="At least 10 characters">
          {(p) => <input {...p} type="password" value={values.password} onChange={set('password')} autoComplete="new-password" />}
        </Field>
        <Field label="Role" error={errors.role}>
          {(p) => (
            <select {...p} value={values.role} onChange={set('role')}>
              {ROLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          )}
        </Field>
        <div className="form-submit">
          <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? 'Creating…' : 'Create user'}</button>
        </div>
      </form>
    </section>
  );
}
