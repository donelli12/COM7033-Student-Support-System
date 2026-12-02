import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { homeFor, useAuth } from './auth.jsx';
import Layout from './components/Layout.jsx';
import Login from './pages/Login.jsx';
import Register from './pages/Register.jsx';
import StudentCases from './pages/StudentCases.jsx';
import NewRequest from './pages/NewRequest.jsx';
import CaseDetail from './pages/CaseDetail.jsx';
import StaffQueue from './pages/StaffQueue.jsx';
import AdminDashboard from './pages/AdminDashboard.jsx';
import AdminUsers from './pages/AdminUsers.jsx';
import AuditLog from './pages/AuditLog.jsx';
import Account from './pages/Account.jsx';

function RequireRole({ roles, children }) {
  const { user } = useAuth();
  const location = useLocation();
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (roles && !roles.includes(user.role)) return <Navigate to={homeFor(user)} replace />;
  return <Layout>{children}</Layout>;
}

export default function App() {
  const { user, loading } = useAuth();
  if (loading) return <div className="center-screen">Loading…</div>;

  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to={homeFor(user)} replace /> : <Login />} />
      <Route path="/register" element={user ? <Navigate to={homeFor(user)} replace /> : <Register />} />

      <Route path="/my-cases" element={<RequireRole roles={['student']}><StudentCases /></RequireRole>} />
      <Route path="/my-cases/new" element={<RequireRole roles={['student']}><NewRequest /></RequireRole>} />
      <Route path="/cases/:id" element={<RequireRole><CaseDetail /></RequireRole>} />
      <Route path="/queue" element={<RequireRole roles={['staff']}><StaffQueue /></RequireRole>} />
      <Route path="/admin" element={<RequireRole roles={['admin']}><AdminDashboard /></RequireRole>} />
      <Route path="/admin/users" element={<RequireRole roles={['admin']}><AdminUsers /></RequireRole>} />
      <Route path="/admin/audit" element={<RequireRole roles={['admin']}><AuditLog /></RequireRole>} />
      <Route path="/account" element={<RequireRole><Account /></RequireRole>} />

      <Route path="*" element={<Navigate to={homeFor(user)} replace />} />
    </Routes>
  );
}
