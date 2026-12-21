import { useEffect } from 'react';
import { Sidebar, TopBar, ToastContainer, ActivityDrawer, tabLockState, useAutoGrid } from './components/common';
import ErrorBoundary from './components/ErrorBoundary';
import { useSession, useTabs, useTheme } from './store/app';

import DataStandardization from './pages/DataStandardization';
import ReverseDesign from './pages/ReverseDesign';
import ValidationProtocol from './pages/ValidationProtocol';
import Autonomous from './pages/Autonomous';
import Dashboard from './pages/Dashboard';

export default function App() {
  const { session, loading, error, init } = useSession();
  const { active, setActive } = useTabs();
  const { theme } = useTheme();
  useAutoGrid();

  useEffect(() => {
    init();
    document.documentElement.classList.toggle('dark', theme === 'dark');
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Never show a tab whose prerequisites are missing (e.g. after a refresh or server restart).
  useEffect(() => {
    if (!session) return;
    const locks = tabLockState(session.capabilities);
    if (locks[active]?.locked) setActive('data');
  }, [session, active, setActive]);

  if (loading || !session) {
    return (
      <div className="h-full flex items-center justify-center">
        <div className="text-center">
          <div className="w-12 h-12 rounded-full border-4 border-brand-600 border-t-transparent animate-spin mx-auto"/>
          <p className="mt-3 text-sm text-ink-500">{loading ? 'Starting session…' : (error ?? 'Not ready')}</p>
        </div>
      </div>
    );
  }

  const Page =
    active === 'reverse' ? ReverseDesign :
    active === 'protocol' ? ValidationProtocol :
    active === 'autonomous' ? Autonomous :
    active === 'dashboard' ? Dashboard : DataStandardization;

  return (
    <div className="h-full flex">
      <Sidebar/>
      <div className="flex-1 flex flex-col min-w-0">
        <TopBar sessionId={session.id}/>
        <main className="flex-1 overflow-y-auto scroll-thin p-6 content-text">
          <div className="max-w-[1500px] mx-auto">
            <ErrorBoundary key={active}>
              <Page/>
            </ErrorBoundary>
          </div>
        </main>
      </div>
      <ToastContainer/>
      <ActivityDrawer/>
    </div>
  );
}
