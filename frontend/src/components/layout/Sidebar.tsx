import { NavLink } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'
import { NAV_ITEMS } from './navigation'

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const { hasAnyPermission } = useAuth()
  const visibleItems = NAV_ITEMS.filter((item) => !item.permission || hasAnyPermission(item.permission))

  return (
    <nav className="flex flex-1 flex-col gap-1 px-3 py-4">
      {visibleItems.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.to === '/'}
          onClick={onNavigate}
          className={({ isActive }) =>
            `flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
              isActive ? 'bg-brand-50 text-brand-700' : 'text-gray-700 hover:bg-gray-100'
            }`
          }
        >
          <item.icon className="h-4 w-4" aria-hidden="true" />
          {item.label}
        </NavLink>
      ))}
    </nav>
  )
}

export function SidebarBrand() {
  return (
    <div className="flex h-14 items-center gap-2 border-b border-gray-200 px-4">
      <div className="flex h-7 w-7 items-center justify-center rounded-md bg-brand-600 text-sm font-bold text-white">
        G
      </div>
      <span className="text-sm font-semibold text-gray-900">GastroERP</span>
    </div>
  )
}

/** Sidebar fija para desktop (md+). En mobile se usa <MobileSidebar> dentro de un Drawer. */
export function Sidebar() {
  return (
    <aside className="hidden w-60 shrink-0 flex-col border-r border-gray-200 bg-white md:flex">
      <SidebarBrand />
      <NavLinks />
    </aside>
  )
}

export function MobileSidebarContent({ onNavigate }: { onNavigate: () => void }) {
  return (
    <>
      <SidebarBrand />
      <NavLinks onNavigate={onNavigate} />
    </>
  )
}
