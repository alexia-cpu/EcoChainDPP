import { Outlet } from 'react-router'
import { TopBar } from './TopBar'
import { YoloModelPreloader } from '../features/scan/YoloModelPreloader'

export function AppLayout() {
  return (
    <div className="min-h-screen">
      <YoloModelPreloader />
      <TopBar />
      <main className="mx-auto max-w-6xl px-4 py-6 sm:py-8">
        <Outlet />
      </main>
    </div>
  )
}
