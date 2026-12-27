import { useState } from 'react';
import { Outlet } from 'react-router-dom';
import { Sidebar } from '@/components/layout/Sidebar';
import { Topbar } from '@/components/layout/Topbar';

export function AppLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  return (
    <div className="flex h-full min-h-screen bg-slate-50 dark:bg-slate-950">
      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar onToggleSidebar={() => setSidebarOpen(true)} />
        <main className="flex-1 px-3 py-5 sm:px-5 lg:px-7">
          <div className="mx-auto max-w-[1400px] animate-fade-in">
            <Outlet />
          </div>
        </main>
        <footer className="border-t border-slate-200 px-5 py-3 text-[11px] text-slate-400 dark:border-slate-800 dark:text-slate-500">
          TeamPulse · Intelligent team & project progress tracking · FastAPI + PostgreSQL + WebSockets
        </footer>
      </div>
    </div>
  );
}
