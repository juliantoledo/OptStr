import { useQuery } from '@tanstack/react-query'
import { useAuth } from '../contexts/AuthContext'
import { api } from '../lib/api'
import NavLink from './NavLink'

interface Props {
  children: React.ReactNode
}

export default function AppShell({ children }: Props) {
  const { user, logout } = useAuth()

  const notificationsQ = useQuery({
    queryKey: ['notifications', 'unread'],
    queryFn: () => api.notifications(true),
    refetchInterval: 30_000,
    staleTime: 15_000,
  })
  const unreadCount = (notificationsQ.data ?? []).length

  return (
    <div className="min-h-screen bg-gray-950 text-gray-100 flex">
      {/* Sidebar */}
      <aside className="w-56 shrink-0 border-r border-gray-800 flex flex-col">
        <div className="px-4 py-5 border-b border-gray-800">
          <span className="text-lg font-bold tracking-tight">OptStr</span>
          <p className="text-xs text-gray-500 mt-0.5">Options tracker</p>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          <NavLink to="/">Dashboard</NavLink>
          <NavLink to="/positions">All Positions</NavLink>
          <NavLink to="/covered-calls">Covered Calls</NavLink>
          <NavLink to="/cash-secured-puts">Cash-Secured Puts</NavLink>
          <NavLink to="/stocks">Stocks</NavLink>
          <NavLink to="/ledger">Ledger</NavLink>
          <NavLink to="/notifications">
            <span className="flex items-center justify-between w-full">
              <span>Notifications</span>
              {unreadCount > 0 && (
                <span className="ml-2 min-w-[1.25rem] h-5 rounded-full bg-blue-600 text-white text-xs font-medium flex items-center justify-center px-1">
                  {unreadCount > 99 ? '99+' : unreadCount}
                </span>
              )}
            </span>
          </NavLink>
        </nav>

        <div className="px-4 py-4 border-t border-gray-800 space-y-1">
          <NavLink to="/settings">Settings</NavLink>
          <p className="text-xs text-gray-400 truncate mt-2">{user?.name}</p>
          <button
            onClick={logout}
            className="text-xs text-gray-500 hover:text-gray-300 transition-colors"
          >
            Sign out
          </button>
        </div>
      </aside>

      {/* Main content */}
      <main className="flex-1 overflow-auto p-6">{children}</main>
    </div>
  )
}
