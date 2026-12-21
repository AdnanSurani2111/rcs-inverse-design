import { useMemo, useState } from 'react';
import { Eye, EyeOff, Search, ChevronLeft, ChevronRight } from 'lucide-react';
import clsx from 'clsx';

interface Props {
  columns: string[];
  rows: Record<string, unknown>[];
  total: number;
  page: number;
  pageSize: number;
  onPage: (p: number) => void;
  onSearch?: (q: string) => void;
  maxHeight?: string;
}

export default function DataTable({
  columns, rows, total, page, pageSize, onPage, onSearch, maxHeight = '420px',
}: Props) {
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [q, setQ] = useState('');
  const visible = useMemo(() => columns.filter(c => !hidden.has(c)), [columns, hidden]);
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const toggle = (c: string) => {
    const n = new Set(hidden);
    if (n.has(c)) n.delete(c); else n.add(c);
    setHidden(n);
  };
  const showAll = () => setHidden(new Set());
  const hideAll = () => setHidden(new Set(columns));

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {onSearch && (
          <div className="relative grow min-w-[220px]">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink-500"/>
            <input className="input pl-9" placeholder="Search text columns…"
              value={q} onChange={e => setQ(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && onSearch(q)}/>
          </div>
        )}
        <button onClick={showAll} className="btn-ghost btn-sm"><Eye size={14}/> Show all</button>
        <button onClick={hideAll} className="btn-ghost btn-sm"><EyeOff size={14}/> Hide all</button>
        <div className="text-xs text-ink-500 ml-auto">
          {total.toLocaleString()} rows · {visible.length}/{columns.length} cols
        </div>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {columns.map(c => (
          <button key={c} onClick={() => toggle(c)}
            className={clsx('chip transition-colors cursor-pointer',
              hidden.has(c)
                ? 'bg-ink-100 dark:bg-ink-800 text-ink-500 line-through'
                : 'bg-brand-50 text-brand-700 hover:bg-brand-100 dark:bg-brand-900/30 dark:text-brand-300')}>
            {c}
          </button>
        ))}
      </div>
      <div className="border border-ink-200 dark:border-ink-800 rounded-xl overflow-auto scroll-thin bg-white dark:bg-ink-900"
           style={{ maxHeight }}>
        <table className="min-w-full text-xs">
          <thead className="bg-ink-50 dark:bg-ink-800 sticky top-0 z-10">
            <tr>{visible.map(c =>
              <th key={c} className="px-3 py-2 text-left font-semibold text-ink-700 dark:text-ink-200 whitespace-nowrap border-b border-ink-200 dark:border-ink-700">{c}</th>
            )}</tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={i} className={clsx(i % 2 && 'bg-ink-50/40 dark:bg-ink-800/30',
                'hover:bg-brand-50/50 dark:hover:bg-brand-900/20 transition-colors')}>
                {visible.map(c => {
                  const v = row[c];
                  return (
                    <td key={c} className="px-3 py-1.5 whitespace-nowrap mono text-[11px] text-ink-700 dark:text-ink-200 border-b border-ink-100/50 dark:border-ink-800/50">
                      {v === null || v === undefined
                        ? <span className="text-ink-300 italic">null</span>
                        : typeof v === 'number'
                          ? Number.isInteger(v) ? v : v.toFixed(4)
                          : String(v)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex items-center justify-between text-xs">
        <button onClick={() => onPage(Math.max(1, page - 1))} disabled={page <= 1} className="btn-ghost btn-sm">
          <ChevronLeft size={14}/> Prev
        </button>
        <span className="text-ink-500">page {page} of {totalPages}</span>
        <button onClick={() => onPage(Math.min(totalPages, page + 1))} disabled={page >= totalPages} className="btn-ghost btn-sm">
          Next <ChevronRight size={14}/>
        </button>
      </div>
    </div>
  );
}
