import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import PrivateRoute from './components/PrivateRoute'
import { AuthProvider } from './contexts/AuthContext'
import CashSecuredPutsPage from './pages/CashSecuredPutsPage'
import CoveredCallsPage from './pages/CoveredCallsPage'
import DashboardPage from './pages/DashboardPage'
import LedgerPage from './pages/LedgerPage'
import LoginPage from './pages/LoginPage'
import NotificationsPage from './pages/NotificationsPage'
import PositionsPage from './pages/PositionsPage'
import SettingsPage from './pages/SettingsPage'
import StockDetailPage from './pages/StockDetailPage'
import StocksPage from './pages/StocksPage'

function Guarded({ children }: { children: React.ReactNode }) {
  return <PrivateRoute>{children}</PrivateRoute>
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/" element={<Guarded><DashboardPage /></Guarded>} />
          <Route path="/positions" element={<Guarded><PositionsPage /></Guarded>} />
          <Route path="/covered-calls" element={<Guarded><CoveredCallsPage /></Guarded>} />
          <Route path="/cash-secured-puts" element={<Guarded><CashSecuredPutsPage /></Guarded>} />
          <Route path="/stocks" element={<Guarded><StocksPage /></Guarded>} />
          <Route path="/stocks/:symbol" element={<Guarded><StockDetailPage /></Guarded>} />
          <Route path="/ledger" element={<Guarded><LedgerPage /></Guarded>} />
          <Route path="/notifications" element={<Guarded><NotificationsPage /></Guarded>} />
          <Route path="/settings" element={<Guarded><SettingsPage /></Guarded>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}
