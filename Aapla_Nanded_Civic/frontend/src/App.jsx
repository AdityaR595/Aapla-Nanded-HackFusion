import {CivicThemeProvider} from './Civic'
import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { ToastProvider } from './context/ToastContext';
import { AuthProvider } from './context/AuthContext';
import { GrievanceProvider } from './context/GrievanceContext';
import ProtectedRoute from './components/common/ProtectedRoute';

import AccountPage from './pages/auth/AccountPage';
import CitizenDashboard from './pages/citizen/CitizenDashboard';
import OfficerDashboard from './pages/officer/OfficerDashboard';
import WorkerDashboard from './pages/worker/WorkerDashboard';
import AdminDashboard from './pages/admin/AdminDashboard';

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <GrievanceProvider>
          <BrowserRouter>
            <CivicThemeProvider><Routes>
              <Route path="/" element={<AccountPage />} />
              <Route path="/auth" element={<Navigate to="/" replace />} />
              <Route
                path="/citizen"
                element={
                  <ProtectedRoute allowedRoles={['citizen']}>
                    <CitizenDashboard />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/officer"
                element={
                  <ProtectedRoute allowedRoles={['officer']}>
                    <OfficerDashboard />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/worker"
                element={
                  <ProtectedRoute allowedRoles={['worker']}>
                    <WorkerDashboard />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/admin"
                element={
                  <ProtectedRoute allowedRoles={['admin']}>
                    <AdminDashboard />
                  </ProtectedRoute>
                }
              />

              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes></CivicThemeProvider>
          </BrowserRouter>
        </GrievanceProvider>
      </AuthProvider>
    </ToastProvider>
  );
}
