import { Navigate, Route, Routes } from 'react-router'
import { ProtectedRoute } from './auth/ProtectedRoute'
import { AppLayout } from './components/AppLayout'
import { PublicLayout } from './components/PublicLayout'
import { ClosePage } from './pages/ClosePage'
import { DashboardPage } from './pages/DashboardPage'
import { DppPage } from './pages/DppPage'
import { HistoryPage } from './pages/HistoryPage'
import { IdentifyPage } from './pages/IdentifyPage'
import { LoginPage } from './pages/LoginPage'
import { ScanPage } from './pages/ScanPage'
import { RegisterPage } from './pages/RegisterPage'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route element={<ProtectedRoute><AppLayout /></ProtectedRoute>}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/scan" element={<ScanPage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/identify" element={<IdentifyPage />} />
        <Route path="/dpp/:dppId/close" element={<ClosePage />} />
      </Route>
      <Route element={<PublicLayout />}>
        <Route path="/dpp/:dppId" element={<DppPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
