import { Navigate, Route, Routes } from 'react-router'
import { ProtectedRoute } from './auth/ProtectedRoute'
import { AppLayout } from './components/AppLayout'
import { PublicLayout } from './components/PublicLayout'
import { DashboardPage } from './pages/DashboardPage'
import { DppPage } from './pages/DppPage'
import { HistoryPage } from './pages/HistoryPage'
import { IdentifyPage } from './pages/IdentifyPage'
import { LoginPage } from './pages/LoginPage'
import { ScanPage } from './pages/ScanPage'
import { RecyclePage } from './pages/RecyclePage'
import { RegisterPage } from './pages/RegisterPage'
import { RegisterDppPage } from './pages/RegisterDppPage'
import { UpdateStatusPage } from './pages/UpdateStatusPage'
import { RoleRoute } from './auth/RoleRoute'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route element={<ProtectedRoute><AppLayout /></ProtectedRoute>}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/scan" element={<RoleRoute role="CITIZEN"><ScanPage /></RoleRoute>} />
        <Route path="/history" element={<RoleRoute role="CITIZEN"><HistoryPage /></RoleRoute>} />
        <Route path="/identify" element={<RoleRoute role={['CITIZEN', 'RECYCLING_POINT']}><IdentifyPage /></RoleRoute>} />
        <Route path="/recycle" element={<RecyclePage />} />
        <Route path="/register-dpp" element={<RoleRoute role="MANUFACTURER"><RegisterDppPage /></RoleRoute>} />
        <Route path="/update-status" element={<RoleRoute role={['MANUFACTURER', 'LOGISTICS', 'RETAILER']}><UpdateStatusPage /></RoleRoute>} />
      </Route>
      <Route element={<PublicLayout />}>
        <Route path="/dpp/:dppId" element={<DppPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
