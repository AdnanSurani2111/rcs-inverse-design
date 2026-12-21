import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import clsx from 'clsx';
import {
  LayoutDashboard, Database, Brain, FileCheck, Compass, Sun, Moon,
  Info as InfoIcon, Clock, X, Maximize2, Download, HelpCircle, Check,
  AlertCircle, AlertTriangle, Sparkles, Lock, ChevronLeft, ChevronRight, ChevronDown, ChevronUp, Eye,
} from 'lucide-react';
import { useTabs, useTheme, useToasts, useActivity, useSession, type TabKey } from '../store/app';
import { ABSTRACT, EDITION_NAME, MATERIAL, PROJECT_TITLE, ofMaterial } from '../edition';

/* ---------- Tab registry ------------------------------------------------ */

interface TabDef { key: TabKey; label: string; module: string; icon: ReactNode; info: string }
export const TABS: TabDef[] = [
  { key: 'data', module: 'Data Standardization', label: ofMaterial('Data Standardization'), icon: <Database size={20}/>,
    info: 'Upload the factory data (required) and literature data (optional), preview and clean each, merge them with MissForest gap-filling, and choose the target properties.' },
  { key: 'reverse', module: 'AI Inverse Design', label: ofMaterial('AI Inverse Design'), icon: <Brain size={20}/>,
    info: 'The model with the best cross-validated accuracy recommends candidate recipes that reach your desired property values; they are ranked and checked with the Module 3 protocol and standard mapping.' },
  { key: 'protocol', module: 'Validation Protocol Engine', label: ofMaterial('Validation Protocol Engine'), icon: <FileCheck size={20}/>,
    info: '3.1 Protocol, 3.2 Test Standard Mapping, 3.3 Expert Review Form, 3.4 Feedback and 3.5 Output Files for the candidate recipes.' },
  { key: 'autonomous', module: 'Autonomous Experiment', label: ofMaterial('Autonomous Experiment'), icon: <Compass size={20}/>,
    info: 'Results of the autonomous-experiment study: prediction uncertainty, next experiments with Module 3 validation, simulated closed loop and feedback retraining.' },
  { key: 'dashboard', module: 'Project Dashboard', label: ofMaterial('Project Dashboard'), icon: <LayoutDashboard size={20}/>,
    info: 'One-page summary for engineers: data quality, property ranges, key drivers, model accuracy, recommended candidate recipe, protocol status and experiment results.' },
];

export interface CapsLike { data_done?: boolean; reverse_done?: boolean; protocol_done?: boolean; autonomous_done?: boolean }

// Each tab unlocks only when the previous one is complete (enforced by the server too).
export function tabLockState(caps?: CapsLike): Record<TabKey, { locked: boolean; reason?: string }> {
  const c = caps ?? {};
  return {
    data: { locked: false },
    reverse: c.data_done ? { locked: false }
      : { locked: true, reason: 'Finish Data Standardization: clean and merge the data and select at least one target property.' },
    protocol: c.reverse_done ? { locked: false }
      : { locked: true, reason: 'Run AI Inverse Design to get candidate recipes first.' },
    autonomous: c.protocol_done ? { locked: false }
      : { locked: true, reason: 'Generate the protocol and save at least one feedback record first.' },
    dashboard: c.autonomous_done ? { locked: false }
      : { locked: true, reason: 'Review the Autonomous Experiment results and press Next first.' },
  };
}

export function Sidebar() {
  const { active, setActive } = useTabs();
  const { session } = useSession();
  const { push } = useToasts();
  const locks = tabLockState(session?.capabilities);
  return (
    <aside className="w-80 shrink-0 bg-gradient-to-b from-white via-ink-50/40 to-brand-50/20
                      border-r border-ink-200 dark:from-ink-900 dark:via-ink-900 dark:to-ink-900/80
                      dark:border-ink-800 flex flex-col">
      <header className="px-5 py-4 border-b border-ink-100 dark:border-ink-800">
        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-xl bg-gradient-to-br from-brand-500 to-brand-700
                         flex items-center justify-center text-white shadow-lg shadow-brand-600/30">
            <Sparkles size={22}/>
          </div>
          <div className="min-w-0">
            <div className="font-bold text-base text-ink-900 dark:text-ink-50 leading-tight">{PROJECT_TITLE}</div>
            <div className="text-[11px] text-ink-500">{MATERIAL}</div>
            <span className={clsx('inline-block mt-1 px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wide',
              ABSTRACT ? 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-200' : 'bg-brand-100 text-brand-800 dark:bg-brand-900/50 dark:text-brand-200')}>
              {EDITION_NAME}</span>
          </div>
        </div>
      </header>

      <nav className="flex-1 overflow-y-auto py-4 px-3 scroll-thin space-y-2">
        {TABS.map((t, i) => {
          const on = t.key === active;
          const lock = locks[t.key];
          const disabled = lock.locked && !on;
          const handle = () => {
            if (disabled) { push('warn', lock.reason ?? 'Locked — complete prior steps first.'); return; }
            setActive(t.key);
          };
          return (
            <button key={t.key} onClick={handle} disabled={disabled}
              className={clsx(
                'relative w-full group px-3 py-3 rounded-xl flex items-start gap-3 text-left transition-all',
                on ? 'bg-gradient-to-r from-brand-600 to-brand-700 text-white shadow-lg shadow-brand-600/30'
                   : disabled
                     ? 'bg-white/40 dark:bg-ink-800/30 opacity-60 cursor-not-allowed'
                     : 'bg-white dark:bg-ink-800/70 border border-ink-200/60 dark:border-ink-800 '
                       + 'hover:border-brand-300 hover:shadow-md hover:-translate-y-0.5',
              )}>
              {/* Number badge */}
              <div className={clsx(
                'absolute -left-1 top-1/2 -translate-y-1/2 w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-bold',
                on ? 'bg-white text-brand-700 shadow'
                   : disabled ? 'bg-ink-200 text-ink-500 dark:bg-ink-700'
                              : 'bg-brand-100 text-brand-700 dark:bg-brand-900/50 dark:text-brand-300',
              )}>{i + 1}</div>

              <div className={clsx(
                'ml-3 shrink-0 w-10 h-10 rounded-lg flex items-center justify-center transition-all',
                on ? 'bg-white/20 text-white'
                   : disabled ? 'bg-ink-100 dark:bg-ink-800 text-ink-400'
                              : 'bg-gradient-to-br from-brand-50 to-brand-100 text-brand-700 '
                                + 'dark:from-brand-900/50 dark:to-brand-900/30 dark:text-brand-300 '
                                + 'group-hover:from-brand-100 group-hover:to-brand-200')}>
                {disabled ? <Lock size={18}/> : t.icon}
              </div>

              <div className="min-w-0 flex-1 py-0.5">
                <div className="flex items-start gap-1.5">
                  <span className={clsx('text-sm font-semibold leading-snug break-words',
                    on ? 'text-white'
                       : disabled ? 'text-ink-500 dark:text-ink-400'
                                  : 'text-ink-900 dark:text-ink-100')}>
                    {t.label}
                  </span>
                  <Tooltip text={t.info} side="right">
                    <InfoIcon size={13} className={clsx('mt-0.5 shrink-0 cursor-help',
                      on ? 'text-white/80 hover:text-white'
                         : 'text-ink-400 hover:text-brand-600')}/>
                  </Tooltip>
                </div>
                {disabled && lock.reason && (
                  <div className="text-[10px] text-ink-500 mt-1 leading-tight">{lock.reason}</div>
                )}
              </div>
            </button>
          );
        })}
      </nav>

      <footer className="px-5 py-3 border-t border-ink-100 dark:border-ink-800">
        <div className="text-[10px] text-ink-500 text-center">
          {PROJECT_TITLE} · {MATERIAL} Recipe Recommendation Suite · {EDITION_NAME}
        </div>
      </footer>
    </aside>
  );
}

/* ---------- Top bar ----------------------------------------------------- */

export function TopBar({ sessionId }: { sessionId?: string }) {
  const { theme, toggle } = useTheme();
  const { toggleDrawer } = useActivity();
  const { active } = useTabs();
  const current = TABS.find(t => t.key === active);
  return (
    <header className="h-14 px-6 flex items-center justify-between bg-white/80 backdrop-blur
                       border-b border-ink-200 dark:bg-ink-900/80 dark:border-ink-800">
      <div className="flex items-center gap-3">
        <div className="text-sm"><span className="font-semibold text-ink-900 dark:text-ink-100">{PROJECT_TITLE}</span>
          <span className="text-ink-400 mx-2">/</span><span className="text-ink-500">{current?.label}</span></div>
      </div>
      <div className="flex items-center gap-2">
        {sessionId && (
          <div className="text-[11px] text-ink-500 mono">
            session <span className="font-semibold">{sessionId.slice(0, 8)}</span>
          </div>
        )}
        <button onClick={toggleDrawer} className="btn-ghost btn-sm" title="Activity timeline">
          <Clock size={14}/> Activity
        </button>
        <button onClick={toggle} className="btn-ghost btn-sm" title="Toggle theme">
          {theme === 'light' ? <Moon size={14}/> : <Sun size={14}/>}
        </button>
      </div>
    </header>
  );
}

/* ---------- Toasts ------------------------------------------------------ */

export function ToastContainer() {
  const { items, dismiss } = useToasts();
  return (
    <div className="fixed top-4 right-4 space-y-2 z-50">
      {items.map((t) => {
        const cls =
          t.kind === 'success' ? 'bg-emerald-600' :
          t.kind === 'error'   ? 'bg-rose-600'    :
          t.kind === 'warn'    ? 'bg-amber-500'   :
                                 'bg-brand-600';
        const Icon =
          t.kind === 'success' ? Check :
          t.kind === 'error'   ? AlertCircle :
          t.kind === 'warn'    ? AlertTriangle :
                                 InfoIcon;
        return (
          <div key={t.id}
            className={clsx('text-white rounded-lg shadow-lg px-4 py-3 flex items-center gap-3 max-w-md animate-slide-in', cls)}>
            <Icon size={16}/>
            <div className="text-sm flex-1">{t.text}</div>
            <button onClick={() => dismiss(t.id)} className="opacity-70 hover:opacity-100">
              <X size={14}/>
            </button>
          </div>
        );
      })}
    </div>
  );
}

/* ---------- Tooltip ----------------------------------------------------- */

/* Portal-based Tooltip — escapes overflow:auto clipping (critical for sidebar). */
type TooltipSide = 'top' | 'bottom' | 'left' | 'right';
export function Tooltip({ text, children, side = 'bottom', width = 280 }: {
  text: string; children: ReactNode; side?: TooltipSide; width?: number;
}) {
  const [show, setShow] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number } | null>(null);
  const anchorRef = useRef<HTMLSpanElement>(null);

  useLayoutEffect(() => {
    if (!show || !anchorRef.current) return;
    const r = anchorRef.current.getBoundingClientRect();
    const margin = 10;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    let top = 0, left = 0;
    if (side === 'right') {
      top = r.top + r.height / 2;
      left = r.right + margin;
    } else if (side === 'left') {
      top = r.top + r.height / 2;
      left = r.left - margin - width;
    } else if (side === 'top') {
      top = r.top - margin;
      left = r.left + r.width / 2 - width / 2;
    } else {
      top = r.bottom + margin;
      left = r.left + r.width / 2 - width / 2;
    }
    // Clamp to viewport with 8-px safety margin
    left = Math.max(8, Math.min(vw - width - 8, left));
    top = Math.max(8, Math.min(vh - 8, top));
    setCoords({ top, left });
  }, [show, side, width]);

  const transform = side === 'left' || side === 'right' ? 'translateY(-50%)'
                 : side === 'top' ? 'translateY(-100%)' : 'none';

  return (
    <>
      <span
        ref={anchorRef}
        className="inline-block"
        onMouseEnter={() => setShow(true)}
        onMouseLeave={() => setShow(false)}
      >
        {children}
      </span>
      {show && coords && createPortal(
        <span
          role="tooltip"
          style={{
            position: 'fixed', top: coords.top, left: coords.left,
            width: `${width}px`, transform,
          }}
          className={clsx(
            'z-[9999] px-3 py-2 rounded-lg text-[12px] leading-snug',
            'bg-ink-900 text-white shadow-2xl pointer-events-none',
            'whitespace-normal break-words'
          )}>
          {text}
        </span>,
        document.body
      )}
    </>
  );
}


/* ---------- "i" icon with a definition ------------------------------------ */

export function InfoTip({ text, size = 16, light }: { text: string; size?: number; light?: boolean }) {
  return (
    <Tooltip text={text} width={320}>
      <span onClick={e => e.stopPropagation()} aria-label={text}
        className={clsx('inline-flex items-center justify-center rounded-full cursor-help font-serif italic font-bold leading-none select-none',
          light ? 'bg-white/20 text-white hover:bg-white/35' : 'bg-brand-100 text-brand-700 hover:bg-brand-600 hover:text-white dark:bg-brand-900/50 dark:text-brand-200')}
        style={{ width: size, height: size, fontSize: size * 0.72 }}>i</span>
    </Tooltip>
  );
}

/* ---------- Page banner (full width) ---------------------------------------- */

export function PageBanner({ step, title, children, right, sitemap, brief }: {
  step: string; title: string; children: ReactNode; right?: ReactNode; sitemap?: SiteNode[]; brief?: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const [mapOpen, setMapOpen] = useState(false);
  return (
    <div className="card bg-gradient-to-br from-brand-600 to-brand-800 text-white border-0">
      <div className="flex flex-wrap items-start gap-4">
        <div className="flex-1 min-w-0 basis-[600px]">
          <div className="flex items-center gap-2 text-brand-100 text-sm font-medium uppercase tracking-wider"><Sparkles size={15}/> {step}</div>
          <h1 className="text-[30px] font-bold mt-1">{title}</h1>
          {ABSTRACT && brief && <p className="text-[15px] leading-relaxed text-brand-50 mt-2">{brief}</p>}
          {!ABSTRACT && <div className="flex flex-wrap gap-2 mt-3">
            <button onClick={() => setOpen(v => !v)} className="btn btn-sm bg-white/15 hover:bg-white/25 text-white">
              {open ? <><ChevronUp size={14}/> Hide Module Definition</> : <><Eye size={14}/> View Module Definition (Brief Context)</>}
            </button>
            {sitemap && <button onClick={() => setMapOpen(v => !v)} className="btn btn-sm bg-white/15 hover:bg-white/25 text-white">
              {mapOpen ? <><ChevronUp size={14}/> Hide Module Sitemap</> : <><Eye size={14}/> View Module Sitemap (Section Tree)</>}
            </button>}
          </div>}
          {open && <p className="text-[16px] leading-relaxed text-brand-50 mt-3 w-full">{children}</p>}
        </div>
        {right && <div className="shrink-0 self-start">{right}</div>}
      </div>
      {sitemap && mapOpen && <div className="mt-4 rounded-xl bg-white text-ink-900 dark:bg-ink-900 dark:text-ink-50 p-4"><SiteTree nodes={sitemap}/></div>}
    </div>
  );
}

/* ---------- Module sitemap (section tree) ----------------------------------- */

export interface SiteNode { n?: string; t: string; c?: SiteNode[] }

function SiteTree({ nodes, depth = 0 }: { nodes: SiteNode[]; depth?: number }) {
  const go = (n?: string) => { if (!n) return; document.getElementById(`sec-${n}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); };
  return (
    <ul className={clsx(depth > 0 && 'ml-5 border-l-2 border-brand-200 dark:border-brand-800 pl-3')}>
      {nodes.map((x, i) => (
        <li key={i} className="py-0.5">
          <div className="flex items-center gap-2">
            {depth > 0 && <span className="w-3 border-t-2 border-brand-200 dark:border-brand-800 -ml-3"/>}
            <button onClick={() => go(x.n)} className={clsx('text-left hover:underline', depth === 0 ? 'font-bold text-[17px]' : depth === 1 ? 'font-semibold' : 'text-ink-700 dark:text-ink-300')}>
              {x.n && <span className={clsx('inline-block mr-2 px-1.5 rounded font-bold', depth === 0 ? 'bg-brand-700 text-white' : depth === 1 ? 'bg-brand-100 text-brand-800 dark:bg-brand-900/60 dark:text-brand-100' : 'bg-ink-100 text-ink-700 dark:bg-ink-800 dark:text-ink-200')}>{x.n}</span>}{x.t}
            </button>
          </div>
          {x.c && <SiteTree nodes={x.c} depth={depth + 1}/>}
        </li>))}
    </ul>
  );
}

/* ---------- Self-adjusting two-column grid ------------------------------------
   Children that are open share rows two by two with equal height; collapsed children move
   below and span the whole row; a single open child also spans the whole row. Works inside
   its own container only. Use className="auto-grid". */

export function useAutoGrid() {
  useEffect(() => {
    const isOpen = (el: Element): boolean => {
      const o = el.getAttribute('data-open');
      if (o !== null) return o === 'true';
      const inner = el.querySelectorAll('[data-open]');
      return inner.length === 0 ? true : Array.from(inner).some(e => e.getAttribute('data-open') === 'true');
    };
    let raf = 0;
    const apply = () => {
      document.querySelectorAll<HTMLElement>('.auto-grid').forEach(g => {
        const kids = Array.from(g.children) as HTMLElement[];
        const open = kids.filter(isOpen);
        kids.forEach((k, idx) => {
          const o = open.includes(k);
          k.style.order = String(o ? idx : 1000 + idx);
          const lone = !g.classList.contains('keep-width') && o && open.length % 2 === 1 && k === open[open.length - 1];
          k.style.gridColumn = !o || lone ? '1 / -1' : '';
        });
      });
    };
    const schedule = () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(apply); };
    const mo = new MutationObserver(schedule);
    mo.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['data-open'] });
    schedule();
    return () => { mo.disconnect(); cancelAnimationFrame(raf); };
  }, []);
}

/* ---------- Step progress map of the current tab ----------------------------- */

export interface MapStep { label: string; info: string; done: boolean; optional?: boolean }

/** Ordered sub-steps of a tab: completed = green with a tick, in progress = blue, to do = grey. */
export function StepMap({ steps, title = 'Progress in This Module', onJump, current: cur }: {
  steps: MapStep[]; title?: string; onJump?: (index: number) => void; current?: number;
}) {
  const current = cur ?? steps.findIndex(s => !s.done && !s.optional);
  const state = (i: number) => i === cur ? 'current' : steps[i].done ? 'done' : i === current ? 'current' : steps[i].optional ? 'optional' : 'todo';
  const nDone = steps.filter(s => s.done).length;
  return (
    <nav className="card !py-4" aria-label={title}>
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="font-semibold text-ink-900 dark:text-ink-50 flex items-center gap-2">{title}
          <span className="text-sm font-normal text-ink-500">{nDone} of {steps.length} completed</span></div>
        {!ABSTRACT && <div className="flex flex-wrap gap-3 text-xs text-ink-600 dark:text-ink-300">
          <span className="inline-flex items-center gap-1.5"><span className="w-3 h-3 rounded-full bg-emerald-600"/>Completed</span>
          <span className="inline-flex items-center gap-1.5"><span className="w-3 h-3 rounded-full bg-brand-600 ring-2 ring-brand-200"/>In progress</span>
          <span className="inline-flex items-center gap-1.5"><span className="w-3 h-3 rounded-full bg-ink-300 dark:bg-ink-600"/>To do</span>
          <span className="inline-flex items-center gap-1.5"><span className="w-3 h-3 rounded-full bg-amber-300"/>Optional</span>
        </div>}
      </div>
      <ol className="flex flex-wrap items-stretch gap-y-3">
        {steps.map((s, i) => {
          const st = state(i);
          return (
            <li key={s.label} className="flex items-center">
              <div onClick={() => onJump?.(i)}
                className={clsx('flex items-center gap-2 rounded-xl border px-3 py-2 text-sm transition-colors', onJump && 'cursor-pointer',
                  st === 'done' && 'bg-emerald-50 border-emerald-300 text-emerald-900 dark:bg-emerald-900/20 dark:border-emerald-700 dark:text-emerald-100',
                  st === 'current' && 'bg-brand-50 border-brand-500 text-brand-900 ring-2 ring-brand-200 dark:bg-brand-900/30 dark:text-brand-100 dark:ring-brand-800',
                  st === 'todo' && 'bg-ink-50 border-ink-200 text-ink-500 dark:bg-ink-800/50 dark:border-ink-700 dark:text-ink-400',
                  st === 'optional' && 'bg-amber-50 border-amber-200 text-amber-900 dark:bg-amber-900/20 dark:border-amber-800 dark:text-amber-100')}>
                <span className={clsx('w-6 h-6 shrink-0 rounded-full flex items-center justify-center text-xs font-bold text-white',
                  st === 'done' ? 'bg-emerald-600' : st === 'current' ? 'bg-brand-600' : st === 'optional' ? 'bg-amber-400' : 'bg-ink-300 dark:bg-ink-600')}>
                  {st === 'done' ? <Check size={14} strokeWidth={3}/> : i + 1}
                </span>
                <span className="font-medium whitespace-nowrap">{s.label}{s.optional && !s.done ? ' (optional)' : ''}</span>
                <InfoTip text={s.info} size={15}/>
              </div>
              {i < steps.length - 1 && <ChevronRight size={18} className={clsx('mx-1 shrink-0', steps[i].done ? 'text-emerald-500' : 'text-ink-300 dark:text-ink-600')}/>}
            </li>);
        })}
      </ol>
    </nav>
  );
}

/* ---------- Metric info (explain-this-metric) --------------------------- */

const METRIC_INFO: Record<string, string> = {
  'R²': 'Coefficient of determination. 1.0 is perfect, 0 is "as good as predicting the mean", negative is worse than that. For materials R²≥0.85 is strong.',
  'RMSE': 'Root-mean-square error — same units as the target. Penalises large errors more than MAE.',
  'MAE': 'Mean absolute error — average absolute prediction error, same units as the target.',
  'KFold': 'Random 5-fold cross-validation. Optimistic for datasets with recipe-level duplicates.',
  'GroupKFold': 'Holds out whole source groups (factory / literature). Harder but more honest test of cross-source generalisation.',
  'LOI': 'Loss on Ignition (LOI) — mass fraction of organic binder burnt off during firing. Lower usually means cleaner castings but weaker bond.',
  'AFS GFN': 'American Foundry Society Grain Fineness Number (AFS GFN). Weighted average of sieve-retention percentages. Higher = finer grain.',
  'EI': 'Expected Improvement acquisition — balances exploration of uncertain regions with exploitation of promising ones.',
  'UCB': 'Upper Confidence Bound — pick candidates with the best mean + κ·σ. Larger κ explores more.',
  'PI': 'Probability of Improvement — pick candidates most likely to beat the best observed value.',
};

export function MetricInfo({ name }: { name: string }) {
  const info = METRIC_INFO[name];
  if (!info) return null;
  return <Tooltip text={info}><HelpCircle size={12} className="text-ink-400 hover:text-brand-600"/></Tooltip>;
}

/* ---------- Modal (fullscreen for charts/tables) ------------------------ */

export function Modal({ open, onClose, title, children }: {
  open: boolean; onClose: () => void; title?: string; children: ReactNode;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 bg-ink-900/60 flex items-center justify-center p-6 animate-fade-in"
         onClick={onClose}>
      <div className="bg-white dark:bg-ink-900 rounded-xl shadow-2xl max-w-[95vw] max-h-[92vh] w-full flex flex-col"
           onClick={(e) => e.stopPropagation()}>
        <header className="px-5 py-3 border-b border-ink-100 dark:border-ink-800 flex items-center justify-between">
          <div className="font-semibold text-ink-900 dark:text-ink-100">{title ?? 'Enlarged view'}</div>
          <button onClick={onClose} className="btn-ghost btn-sm"><X size={14}/></button>
        </header>
        <div className="flex-1 overflow-auto p-5 scroll-thin">{children}</div>
      </div>
    </div>
  );
}

/* ---------- Card wrapper with export + enlarge --------------------------- */

interface CardShellProps {
  title: string;
  info?: string;
  children: ReactNode;
  onExportCSV?: () => void;
  onExportXLSX?: () => void;
  onExportPDF?: () => void;
  enlargeable?: boolean;
  enlargeContent?: ReactNode;
  className?: string;
  /** Collapsible cards: false = only the heading is shown until the user clicks View. */
  defaultOpen?: boolean;
}
export function CardShell({
  title, info, children, onExportCSV, onExportXLSX, onExportPDF,
  enlargeable, enlargeContent, className, defaultOpen = true,
}: CardShellProps) {
  const [open, setOpen] = useState(false);
  const [shown, setShown] = useState(defaultOpen);
  const bodyRef = useRef<HTMLDivElement>(null);
  return (
    <>
      <section className={clsx('card flex flex-col', className)} data-open={shown ? 'true' : 'false'}
        id={typeof title === 'string' && /^\d+(\.\d+)+\s/.test(title) ? `sec-${title.split(' ')[0]}` : undefined}>
        <header className={clsx('flex items-center justify-between', shown && 'mb-3')}>
          <div className="flex items-center gap-2 cursor-pointer select-none" onClick={() => setShown(v => !v)}>
            {shown ? <ChevronDown size={15} className="text-ink-400"/> : <ChevronRight size={15} className="text-ink-400"/>}
            <h3 className="font-semibold text-[17px] text-ink-900 dark:text-ink-50">{title}</h3>
            {info && <InfoTip text={info}/>}
          </div>
          <div className="flex items-center gap-1">
            {onExportCSV && <Tooltip text="Download as CSV">
              <button onClick={onExportCSV} className="btn-ghost btn-sm !px-2"><Download size={14}/>CSV</button>
            </Tooltip>}
            {onExportXLSX && <Tooltip text="Download as Excel">
              <button onClick={onExportXLSX} className="btn-ghost btn-sm !px-2"><Download size={14}/>XLSX</button>
            </Tooltip>}
            {onExportPDF && <Tooltip text="Download as PDF">
              <button onClick={onExportPDF} className="btn-ghost btn-sm !px-2"><Download size={14}/>PDF</button>
            </Tooltip>}
            {enlargeable && shown && <Tooltip text="Enlarge">
              <button onClick={() => setOpen(true)} className="btn-ghost btn-sm !px-2"><Maximize2 size={14}/></button>
            </Tooltip>}
            <button onClick={() => setShown(v => !v)} className={clsx('btn-sm !px-2', shown ? 'btn-ghost' : 'btn-secondary')}
                    title={shown ? 'Hide this table / chart' : 'Show this table / chart'}>
              {shown ? <><ChevronUp size={14}/>Collapse</> : <><Eye size={14}/>View</>}
            </button>
          </div>
        </header>
        {shown && <div ref={bodyRef} className="flex-1 flex flex-col justify-center">{children}</div>}
      </section>
      {enlargeable && (
        <Modal open={open} onClose={() => setOpen(false)} title={title}>
          {enlargeContent ?? children}
        </Modal>
      )}
    </>
  );
}

/* ---------- Stat card --------------------------------------------------- */

export function StatCard({
  label, value, hint, tone = 'default', icon,
}: {
  label: string; value: ReactNode; hint?: string;
  tone?: 'default' | 'ok' | 'warn' | 'bad' | 'brand';
  icon?: ReactNode;
}) {
  const toneCls = {
    default: 'from-ink-100 to-ink-50 text-ink-900 dark:from-ink-800 dark:to-ink-800 dark:text-ink-100',
    ok:      'from-emerald-50 to-white text-emerald-900 dark:from-emerald-900/30 dark:to-ink-800 dark:text-emerald-200',
    warn:    'from-amber-50 to-white text-amber-900 dark:from-amber-900/30 dark:to-ink-800 dark:text-amber-200',
    bad:     'from-rose-50 to-white text-rose-900 dark:from-rose-900/30 dark:to-ink-800 dark:text-rose-200',
    brand:   'from-brand-50 to-white text-brand-900 dark:from-brand-900/30 dark:to-ink-800 dark:text-brand-100',
  }[tone];
  return (
    <div className={clsx('card-flat relative overflow-hidden bg-gradient-to-br', toneCls)}>
      {icon && <div className="absolute right-3 top-3 opacity-20 text-3xl">{icon}</div>}
      <div className="text-xs opacity-70 font-medium">{label}</div>
      <div className="text-2xl font-semibold mono mt-1">{value}</div>
      {hint && <div className="text-[10px] opacity-60 mt-1">{hint}</div>}
    </div>
  );
}

/* ---------- Activity drawer -------------------------------------------- */

export function ActivityDrawer() {
  const { items, drawerOpen, toggleDrawer, clear } = useActivity();
  if (!drawerOpen) return null;
  return (
    <div className="fixed inset-y-0 right-0 w-96 z-40 bg-white dark:bg-ink-900 border-l border-ink-200 dark:border-ink-800 shadow-2xl animate-slide-in flex flex-col">
      <header className="px-4 py-3 border-b border-ink-100 dark:border-ink-800 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Clock size={16} className="text-brand-600"/>
          <div className="font-semibold text-ink-900 dark:text-ink-100">Activity</div>
        </div>
        <div className="flex gap-1">
          <button onClick={clear} className="btn-ghost btn-sm text-xs">Clear</button>
          <button onClick={toggleDrawer} className="btn-ghost btn-sm !px-2"><X size={14}/></button>
        </div>
      </header>
      <div className="flex-1 overflow-y-auto p-4 scroll-thin space-y-2">
        {items.length === 0 ? (
          <div className="text-sm text-ink-500 text-center py-6">No activity yet.</div>
        ) : items.map((e, i) => {
          const dot = e.kind === 'success' ? 'bg-emerald-500'
                    : e.kind === 'error' ? 'bg-rose-500'
                    : e.kind === 'warn' ? 'bg-amber-500' : 'bg-brand-500';
          return (
            <div key={i} className="flex items-start gap-2 text-sm">
              <div className={clsx('mt-1.5 w-2 h-2 rounded-full shrink-0', dot)}/>
              <div className="flex-1">
                <div className="text-ink-900 dark:text-ink-100">{e.text}</div>
                <div className="text-[10px] text-ink-500 mt-0.5">{e.ts} · {e.tab}</div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/* ---------- Simple section with header --------------------------------- */

export function Section({ title, children, right, info }: {
  title: string; children: ReactNode; right?: ReactNode; info?: string;
}) {
  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold text-ink-900 dark:text-ink-50 flex items-center gap-2">
          {title}
          {info && <InfoTip text={info}/>}
        </h2>
        <div>{right}</div>
      </div>
      {children}
    </section>
  );
}

/* ---------- Page Footer with Back / Next navigation -------------------- */

export function PageFooter({ onBeforeNext, nextLabel }: {
  onBeforeNext?: () => Promise<boolean>; nextLabel?: string;
} = {}) {
  const { active, setActive } = useTabs();
  const { session } = useSession();
  const { push } = useToasts();
  const [busy, setBusy] = useState(false);
  const locks = tabLockState(session?.capabilities);

  const idx = TABS.findIndex(t => t.key === active);
  const prev = idx > 0 ? TABS[idx - 1] : null;
  const next = idx < TABS.length - 1 ? TABS[idx + 1] : null;
  const nextLock = next ? locks[next.key] : null;
  const canGoNext = !!next && (!nextLock?.locked || !!onBeforeNext);

  const goNext = async () => {
    if (!next) return;
    if (onBeforeNext) {
      setBusy(true);
      try { if (!(await onBeforeNext())) return; } finally { setBusy(false); }
      setActive(next.key); window.scrollTo({ top: 0 });
      return;
    }
    if (nextLock?.locked) { push('warn', nextLock.reason ?? 'Complete the current tab first.'); return; }
    setActive(next.key);
  };

  return (
    <footer className="mt-10 pt-5 border-t border-ink-200 dark:border-ink-800 flex items-center justify-between gap-4">
      <button onClick={() => prev && setActive(prev.key)} disabled={!prev}
        className={clsx('btn', prev
          ? 'bg-white text-ink-900 border border-ink-200 hover:border-brand-400 hover:text-brand-700 dark:bg-ink-800 dark:text-ink-100 dark:border-ink-700'
          : 'bg-ink-100 text-ink-400 cursor-not-allowed dark:bg-ink-800/50')}
        title={prev ? `Go to ${prev.label}` : 'This is the first page'}>
        <ChevronLeft size={16}/><span>{prev ? prev.label : 'Start'}</span>
      </button>
      <div className="text-xs text-ink-500 text-center">
        Module {idx + 1} of {TABS.length}
        {nextLock?.locked && !onBeforeNext && (
          <div className="text-[11px] text-rose-600 dark:text-rose-400 mt-0.5 max-w-md">{nextLock.reason}</div>
        )}
      </div>
      <button onClick={goNext} disabled={!canGoNext || busy}
        className={clsx('btn', canGoNext
          ? 'bg-gradient-to-r from-brand-600 to-brand-700 text-white hover:from-brand-700 hover:to-brand-800 shadow-sm hover:shadow-md'
          : 'bg-ink-100 text-ink-400 cursor-not-allowed dark:bg-ink-800/50')}
        title={next ? (nextLock?.locked && !onBeforeNext ? nextLock.reason : `Go to ${next.label}`) : 'This is the last page'}>
        <span>{nextLabel ?? (next ? next.label : 'Finished')}</span><ChevronRight size={16}/>
      </button>
    </footer>
  );
}

/* ---------- Numbered step card used inside a page ------------------------ */

export function StepCard({ n, title, info, status, children, right, muted, defaultOpen = true }: {
  n: number | string; title: string; info?: string; status?: 'todo' | 'done' | 'active' | 'optional' | 'locked';
  children: ReactNode; right?: ReactNode; muted?: boolean; defaultOpen?: boolean;
}) {
  const [shown, setShown] = useState(defaultOpen);
  const badge = status === 'done' ? 'bg-emerald-600 text-white'
    : status === 'locked' ? 'bg-ink-200 text-ink-500 dark:bg-ink-700'
    : status === 'optional' ? 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-200'
    : 'bg-brand-600 text-white';
  return (
    <section className={clsx('card', muted && 'opacity-60')} data-open={shown ? 'true' : 'false'} id={n !== '' ? `sec-${n}` : undefined}>
      <header className={clsx('flex items-start justify-between gap-3', shown && 'mb-4')}>
        <div className="flex items-start gap-3 cursor-pointer select-none min-w-0" onClick={() => setShown(v => !v)}>
          {shown ? <ChevronDown size={16} className="text-ink-400 mt-2 shrink-0"/> : <ChevronRight size={16} className="text-ink-400 mt-2 shrink-0"/>}
          {(n !== '' || status === 'done' || status === 'locked') && (
          <div className={clsx('h-8 min-w-[2rem] px-2 shrink-0 rounded-full flex items-center justify-center gap-1 text-sm font-bold', badge)}>
            {status === 'done' && <Check size={15} strokeWidth={3}/>}{status === 'locked' && <Lock size={13}/>}{n}
          </div>)}
          <h3 className="font-semibold text-lg text-ink-900 dark:text-ink-50 flex items-center gap-2 flex-wrap pt-0.5">
            {title}
            {info && <InfoTip text={info}/>}
            {status === 'optional' && <span className="chip-warn">optional</span>}
          </h3>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {shown && right}
          <button onClick={() => setShown(v => !v)} className={clsx('btn-sm !px-2', shown ? 'btn-ghost' : 'btn-secondary')}
                  title={shown ? 'Hide this section' : 'Show this section'}>
            {shown ? <><ChevronUp size={14}/>Collapse</> : <><Eye size={14}/>View</>}
          </button>
        </div>
      </header>
      {shown && children}
    </section>
  );
}

/** Numbered top-level section of a tab (1.1, 1.2 …) that groups its sub-sections. */
export function ModuleSection({ n, title, info, children, defaultOpen = true, done }: {
  n: string; title: string; info?: string; children: ReactNode; defaultOpen?: boolean; done?: boolean;
}) {
  const [shown, setShown] = useState(defaultOpen);
  return (
    <section className="space-y-4" id={`sec-${n}`}>
      <header className="flex items-center justify-between gap-3 border-b-2 border-brand-200 dark:border-brand-800 pb-2">
        <div className="flex items-center gap-3 cursor-pointer select-none min-w-0" onClick={() => setShown(v => !v)}>
          {shown ? <ChevronDown size={18} className="text-ink-500 shrink-0"/> : <ChevronRight size={18} className="text-ink-500 shrink-0"/>}
          {(n || done) && <span className={clsx('px-2.5 py-1 rounded-lg text-white font-bold text-base inline-flex items-center gap-1', done ? 'bg-emerald-600' : 'bg-brand-700')}>
            {done && <Check size={15} strokeWidth={3}/>}{n}</span>}
          <h2 className="text-xl font-bold text-ink-900 dark:text-ink-50">{title}</h2>
          {info && <InfoTip text={info}/>}
        </div>
        <button onClick={() => setShown(v => !v)} className={clsx('btn-sm !px-2 shrink-0', shown ? 'btn-ghost' : 'btn-secondary')}
                title={shown ? 'Hide this section' : 'Show this section'}>
          {shown ? <><ChevronUp size={14}/>Collapse</> : <><Eye size={14}/>View</>}
        </button>
      </header>
      {shown && children}
    </section>
  );
}

/* ---------- Callout ------------------------------------------------------- */

export function Callout({ tone = 'info', title, children }: {
  tone?: 'info' | 'warn' | 'ok' | 'bad'; title?: string; children: ReactNode;
}) {
  const cls = {
    info: 'bg-brand-50 border-brand-200 text-brand-900 dark:bg-brand-900/20 dark:border-brand-800 dark:text-brand-100',
    warn: 'bg-amber-50 border-amber-300 text-amber-900 dark:bg-amber-900/20 dark:border-amber-800 dark:text-amber-100',
    ok: 'bg-emerald-50 border-emerald-300 text-emerald-900 dark:bg-emerald-900/20 dark:border-emerald-800 dark:text-emerald-100',
    bad: 'bg-rose-50 border-rose-300 text-rose-900 dark:bg-rose-900/20 dark:border-rose-800 dark:text-rose-100',
  }[tone];
  const Icon = tone === 'ok' ? Check : tone === 'bad' ? AlertCircle : tone === 'warn' ? AlertTriangle : InfoIcon;
  return (
    <div className={clsx('rounded-lg border px-4 py-3 text-sm flex gap-3', cls)}>
      <Icon size={16} className="mt-0.5 shrink-0"/>
      <div className="min-w-0">{title && <div className="font-semibold mb-0.5">{title}</div>}{children}</div>
    </div>
  );
}
