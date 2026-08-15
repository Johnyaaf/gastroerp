import { useState } from 'react'
import { Outlet } from 'react-router-dom'
import { Sidebar, MobileSidebarContent } from './Sidebar'
import { Topbar } from './Topbar'
import { Drawer } from '@/components/ui/Drawer'

export function AppShell() {
  const [mobileNavOpen, setMobileNavOpen] = useState(false)

  return (
    <div className="flex h-screen w-full overflow-hidden bg-gray-50">
      <Sidebar />

      <Drawer open={mobileNavOpen} onClose={() => setMobileNavOpen(false)}>
        <MobileSidebarContent onNavigate={() => setMobileNavOpen(false)} />
      </Drawer>

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar onOpenMobileNav={() => setMobileNavOpen(true)} />
        <main className="flex-1 overflow-y-auto p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
