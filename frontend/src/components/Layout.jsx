import { NavLink, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth.jsx';

const NAV = {
  student: [['/my-cases', 'My requests'], ['/my-cases/new', 'New request']],
  staff: [['/queue', 'Case queue']],
  admin: [['/admin', 'Overview'], ['/admin/users', 'Users'], ['/admin/audit', 'Audit log']],
};

const ROLE_LABEL = { student: 'Student', staff: 'Support staff', admin: 'Service administrator' };

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const signOut = async () => {
    await logout();
    navigate('/login');
  };

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">S</span>
          <span>Student Support Service</span>
        </div>
        <nav className="mainnav" aria-label="Main">
          {NAV[user.role].map(([to, label]) => (
            <NavLink key={to} to={to} end>{label}</NavLink>
          ))}
        </nav>
        <div className="userbox">
          <NavLink to="/account" className="userlink">
            <strong>{user.full_name}</strong>
            <small>{ROLE_LABEL[user.role]}</small>
          </NavLink>
          <button type="button" className="btn ghost" onClick={signOut}>Sign out</button>
        </div>
      </header>
      <main className="content">{children}</main>
      <footer className="footer">
        Information you share is confidential and handled under the University's data protection policy.
        Access to case records is logged. If you are in immediate danger, call 999.
      </footer>
    </div>
  );
}
