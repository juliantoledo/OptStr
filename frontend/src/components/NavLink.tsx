import { NavLink as RouterNavLink } from 'react-router-dom'

interface Props {
  to: string
  children: React.ReactNode
}

export default function NavLink({ to, children }: Props) {
  return (
    <RouterNavLink
      to={to}
      end={to === '/'}
      className={({ isActive }) =>
        `block px-3 py-2 rounded-md text-sm font-medium transition-colors ${
          isActive
            ? 'bg-gray-800 text-white'
            : 'text-gray-400 hover:text-white hover:bg-gray-800/50'
        }`
      }
    >
      {children}
    </RouterNavLink>
  )
}
