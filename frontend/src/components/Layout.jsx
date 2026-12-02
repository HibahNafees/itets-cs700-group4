import { NavLink, Outlet } from 'react-router-dom';
import { useAuth } from '../auth.jsx';

export function Banner() {
  return (
    <div className="banner" role="note">
      Prototype – synthetic data only
    </div>
  );
}

const ROLE_LABEL = { admin: 'Admin', staff: 'IT Staff', viewer: 'Viewer' };

export default function Layout() {
  const { user, isAdmin, logout } = useAuth();

  async function signOut() {
    // logout() marks the sign-out as explicit, so the guard's redirect carries no "from" page (T-172)
    await logout();
  }

  return (
    <>
      <a className="skip-link" href="#main">Skip to main content</a>
      <Banner />
      <header className="site-header">
        <div className="container header-inner">
          <span className="brand">ITETS <span className="brand-sub">IT Equipment Tracking</span></span>
          <nav aria-label="Main">
            <ul className="nav">
              <li><NavLink to="/equipment">Equipment</NavLink></li>
              <li><NavLink to="/reports">Reports</NavLink></li>
              {isAdmin && <li><NavLink to="/users">Users</NavLink></li>}
            </ul>
          </nav>
          <div className="user-box">
            <span>
              Signed in as <strong>{user.username}</strong>
              <span className="role-pill">{ROLE_LABEL[user.role] || user.role}</span>
            </span>
            <button type="button" className="btn btn-ghost" onClick={signOut}>Sign out</button>
          </div>
        </div>
      </header>
      <main id="main" className="container" tabIndex={-1}>
        <Outlet />
      </main>
    </>
  );
}
