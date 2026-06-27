import { useQueryClient, useMutation, useQuery } from '@tanstack/react-query'
import AppShell from '../components/AppShell'
import { api } from '../lib/api'

function timeAgo(isoString: string): string {
  const diff = Date.now() - new Date(isoString).getTime()
  const mins = Math.floor(diff / 60_000)
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins}m ago`
  const hrs = Math.floor(mins / 60)
  if (hrs < 24) return `${hrs}h ago`
  return `${Math.floor(hrs / 24)}d ago`
}

export default function NotificationsPage() {
  const qc = useQueryClient()

  const notificationsQ = useQuery({
    queryKey: ['notifications'],
    queryFn: () => api.notifications(),
    refetchInterval: 30_000,
  })

  const markRead = useMutation({
    mutationFn: (id: number) => api.markRead(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['notifications'] }),
  })

  const markAllRead = useMutation({
    mutationFn: () => api.markAllRead(),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['notifications'] }),
  })

  const items = notificationsQ.data ?? []
  const unreadCount = items.filter((n) => !n.read_at).length

  return (
    <AppShell>
      <div className="space-y-5 max-w-2xl">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-semibold">Notifications</h1>
            {unreadCount > 0 && (
              <p className="text-sm text-gray-500 mt-0.5">{unreadCount} unread</p>
            )}
          </div>
          {unreadCount > 0 && (
            <button
              onClick={() => markAllRead.mutate()}
              className="text-xs text-blue-400 hover:text-blue-300 transition-colors"
            >
              Mark all read
            </button>
          )}
        </div>

        {notificationsQ.isLoading ? (
          <div className="space-y-2">
            {[1, 2, 3].map((i) => (
              <div key={i} className="h-16 rounded-lg bg-gray-900 border border-gray-800 animate-pulse" />
            ))}
          </div>
        ) : items.length === 0 ? (
          <div className="rounded-lg bg-gray-900 border border-gray-800 py-12 text-center">
            <p className="text-sm text-gray-600">No notifications.</p>
          </div>
        ) : (
          <div className="rounded-lg bg-gray-900 border border-gray-800 divide-y divide-gray-800 overflow-hidden">
            {items.map((n) => (
              <div
                key={n.id}
                className={`flex items-start gap-3 px-4 py-3 transition-colors ${
                  !n.read_at ? 'bg-blue-950/20' : ''
                }`}
              >
                {/* Unread dot */}
                <div className="mt-1.5 shrink-0">
                  {!n.read_at ? (
                    <div className="w-2 h-2 rounded-full bg-blue-500" />
                  ) : (
                    <div className="w-2 h-2 rounded-full bg-gray-700" />
                  )}
                </div>

                <div className="flex-1 min-w-0">
                  <p className="text-sm text-gray-200">{n.message}</p>
                  <p className="text-xs text-gray-600 mt-0.5">{timeAgo(n.created_at)}</p>
                </div>

                {!n.read_at && (
                  <button
                    onClick={() => markRead.mutate(n.id)}
                    className="shrink-0 text-xs text-gray-500 hover:text-gray-300 transition-colors"
                  >
                    Dismiss
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  )
}
