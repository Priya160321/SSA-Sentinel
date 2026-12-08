import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { AuthProvider } from './hooks/useAuth';
import { ProtectedRoute } from './components/ProtectedRoute';
import { AppLayout } from './layouts/AppLayout';
import { LoginPage } from './pages/LoginPage';
import { DashboardPage } from './pages/DashboardPage';
import { SatelliteExplorerPage } from './pages/SatelliteExplorerPage';
import { SatelliteDetailPage } from './pages/SatelliteDetailPage';
import { AlertsPage } from './pages/AlertsPage';
import { ProvidersHealthPage } from './pages/ProvidersHealthPage';
import { AdminPage } from './pages/AdminPage';
import { OrbitalRecordsPage } from './pages/OrbitalRecordsPage';
import { PassPlannerPage } from './pages/PassPlannerPage';

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            element={
              <ProtectedRoute>
                <AppLayout />
              </ProtectedRoute>
            }
          >
            <Route path="/" element={<DashboardPage />} />
            <Route path="/satellites" element={<SatelliteExplorerPage />} />
            <Route path="/satellites/:noradId" element={<SatelliteDetailPage />} />
            <Route path="/records" element={<OrbitalRecordsPage />} />
            <Route path="/passes" element={<PassPlannerPage />} />
            <Route path="/alerts" element={<AlertsPage />} />
            <Route path="/providers" element={<ProvidersHealthPage />} />
            <Route path="/admin" element={<AdminPage />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
