import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuth } from './contexts/AuthContext'
import Layout from './components/Layout'
import LoginPage from './pages/LoginPage'
import DashboardPage from './pages/DashboardPage'
import PredictPage from './pages/PredictPage'
import PredictionResultsPage from './pages/PredictionResultsPage'
import MenuPage from './pages/MenuPage'
import ServiceRecordsPage from './pages/ServiceRecordsPage'
import ReportsPage from './pages/ReportsPage'
import SettingsPage from './pages/SettingsPage'
import ModelPage from './pages/ModelPage'

function RequireAuth({ children }) {
  const { user } = useAuth()
  return user ? children : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/" element={<RequireAuth><Layout /></RequireAuth>}>
        <Route index element={<DashboardPage />} />
        <Route path="predict" element={<PredictPage />} />
        <Route path="predict/results/:id" element={<PredictionResultsPage />} />
        <Route path="menu" element={<MenuPage />} />
        <Route path="service-records" element={<ServiceRecordsPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="model" element={<ModelPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
