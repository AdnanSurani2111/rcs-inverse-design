import { create, type StateCreator } from 'zustand';
import axios from 'axios';
import type { SessionState } from '../types';

// ---- Session ------------------------------------------------------------

interface SessionStore {
  session: SessionState | null;
  loading: boolean;
  error: string | null;
  init: () => Promise<void>;
  setSession: (s: SessionState) => void;
  refresh: () => Promise<void>;
  reset: () => Promise<void>;
}

const LS_KEY = 'tera26.session_id.v3';

export const useSession = create<SessionStore>()((set: any, get: any) => ({
  session: null,
  loading: false,
  error: null,
  init: async () => {
    set({ loading: true, error: null });
    try {
      const existing = localStorage.getItem(LS_KEY);
      if (existing) {
        try {
          const r = await axios.get(`/api/v1/session/${existing}`);
          set({ session: r.data.state, loading: false });
          return;
        } catch { localStorage.removeItem(LS_KEY); }
      }
      const r = await axios.post('/api/v1/session');
      localStorage.setItem(LS_KEY, r.data.session_id);
      set({ session: r.data.state, loading: false });
    } catch (e: unknown) {
      set({ error: e instanceof Error ? e.message : 'init failed', loading: false });
    }
  },
  setSession: (s) => set({ session: s, error: null }),
  refresh: async () => {
    const s = get().session;
    if (!s) return;
    try {
      const r = await axios.get(`/api/v1/session/${s.id}`);
      set({ session: r.data.state });
    } catch {}
  },
  reset: async () => {
    localStorage.removeItem(LS_KEY);
    set({ session: null });
    await get().init();
  },
}));

// ---- Active tab ---------------------------------------------------------

export type TabKey = 'data' | 'reverse' | 'protocol' | 'autonomous' | 'dashboard';

interface TabStore {
  active: TabKey;
  setActive: (k: TabKey) => void;
}
const LS_TAB = 'tera26.active_tab.v3';
export const useTabs = create<TabStore>()((set: any) => ({
  active: (localStorage.getItem(LS_TAB) as TabKey) || 'data',
  setActive: (k) => {
    localStorage.setItem(LS_TAB, k);
    set({ active: k });
  },
}));

// ---- Theme --------------------------------------------------------------

type Theme = 'light' | 'dark';
interface ThemeStore { theme: Theme; toggle: () => void; set: (t: Theme) => void; }

export const useTheme = create<ThemeStore>()((set: any) => ({
  theme: (localStorage.getItem('tera26.theme') as Theme) || 'light',
  toggle: () => set((s: any) => {
    const next: Theme = s.theme === 'light' ? 'dark' : 'light';
    localStorage.setItem('tera26.theme', next);
    document.documentElement.classList.toggle('dark', next === 'dark');
    return { theme: next };
  }),
  set: (t: any) => {
    localStorage.setItem('tera26.theme', t);
    document.documentElement.classList.toggle('dark', t === 'dark');
    set({ theme: t });
  },
}));

// ---- Toasts -------------------------------------------------------------

export type ToastKind = 'success' | 'error' | 'info' | 'warn';
export interface Toast { id: number; kind: ToastKind; text: string; ttl: number; }
interface ToastStore {
  items: Toast[];
  push: (kind: ToastKind, text: string, ttl?: number) => void;
  dismiss: (id: number) => void;
}
export const useToasts = create<ToastStore>()((set: any, get: any) => ({
  items: [],
  push: (kind: any, text: any, ttl: any = 5000) => {
    const id = Date.now() + Math.random();
    set({ items: [...get().items, { id, kind, text, ttl }] });
    setTimeout(() => get().dismiss(id), ttl);
  },
  dismiss: (id: any) => set({ items: get().items.filter((t: any) => t.id !== id) }),
}));

// Convenience helper to extract an API error detail
export function apiError(e: unknown, fallback = 'Request failed'): string {
  const err = e as { response?: { data?: { detail?: unknown } }; message?: string };
  const d = err.response?.data?.detail;
  if (typeof d === 'string') return d;
  if (d && typeof d === 'object' && 'message' in (d as object)) return String((d as { message: string }).message);
  return err.message ?? fallback;
}

// ---- Activity timeline -------------------------------------------------

export interface ActivityEntry { ts: string; tab: TabKey; text: string; kind: ToastKind; }
interface ActivityStore {
  items: ActivityEntry[];
  drawerOpen: boolean;
  log: (tab: TabKey, text: string, kind?: ToastKind) => void;
  toggleDrawer: () => void;
  clear: () => void;
}
export const useActivity = create<ActivityStore>()((set: any, get: any) => ({
  items: [],
  drawerOpen: false,
  log: (tab: any, text: any, kind: any = 'info') => {
    const ts = new Date().toLocaleTimeString();
    set({ items: [{ ts, tab, text, kind }, ...get().items].slice(0, 200) });
  },
  toggleDrawer: () => set({ drawerOpen: !get().drawerOpen }),
  clear: () => set({ items: [] }),
}));

