import React from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './auth.jsx';
import Layout from './components/Layout.jsx';
import { Loading, PageHeading } from './components/ui.jsx';
import Login from './pages/Login.jsx';
import EquipmentList from './pages/EquipmentList.jsx';
import RecordDetail from './pages/RecordDetail.jsx';
import RecordForm from './pages/RecordForm.jsx';
import Reports from './pages/Reports.jsx';
import Users from './pages/Users.jsx';
import './styles.css';

function RequireAuth({ children }) {
  const { user, loading, signedOut } = useAuth();
  const location = useLocation();
  if (loading) return <div className="container"><Loading /></div>;
  if (!user) return <Navigate to="/login" replace state={signedOut ? null : { from: location }} />;
  return children;
}

function NotFound() {
  return (
    <>
      <PageHeading>Page not found</PageHeading>
      <p>There is no page at this address. Use the menu above to continue.</p>
    </>
  );
}

function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route path="/" element={<Navigate to="/equipment" replace />} />
        <Route path="/equipment" element={<EquipmentList />} />
        <Route path="/equipment/new" element={<RecordForm mode="new" />} />
        <Route path="/equipment/:tag" element={<RecordDetail />} />
        <Route path="/equipment/:tag/edit" element={<RecordForm mode="edit" />} />
        <Route path="/reports" element={<Reports />} />
        <Route path="/users" element={<Users />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </BrowserRouter>
  </React.StrictMode>,
);
