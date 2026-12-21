import { useMemo, useState, type ReactNode } from 'react';
import clsx from 'clsx';
import { useTheme } from '../store/app';
import { Tooltip as Tip } from './common';

/** Validated categorical palette (fixed order, never cycled). Light / dark steps. */
const LIGHT = { s1: '#2a78d6', s2: '#eb6834', s3: '#1baf7a', s4: '#eda100', grid: '#e2e8f0', axis: '#64748b',
  text: '#0f172a', muted: '#94a3b8', target: '#0f172a', good: '#15803d', bad: '#b91c1c', surface: '#ffffff' };
const DARK = { s1: '#3987e5', s2: '#d95926', s3: '#199e70', s4: '#c98500', grid: '#1e293b', axis: '#94a3b8',
  text: '#f1f5f9', muted: '#64748b', target: '#f8fafc', good: '#4ade80', bad: '#f87171', surface: '#0f172a' };

export function usePalette() {
  const { theme } = useTheme();
  return theme === 'dark' ? DARK : LIGHT;
}

export const axisProps = (p: typeof LIGHT) => ({
  stroke: p.axis, tick: { fill: p.axis, fontSize: 13 }, tickLine: false, axisLine: { stroke: p.grid },
});

export const fmt = (v: unknown, nd = 3) =>
  v === null || v === undefined || v === '' ? '—'
    : typeof v === 'number' ? (Number.isInteger(v) ? String(v) : v.toFixed(nd)) : String(v);

/* ---------- Box plot (SVG) ------------------------------------------------ */

export interface Box { group: string; n?: number; q1?: number; median?: number; q3?: number;
  whisker_low?: number; whisker_high?: number; outliers?: number[]; n_outliers?: number; min?: number; max?: number }

/** One plot frame for the whole GUI: every chart has this height and sits in a two-column grid. */
export const CHART_H = 360;

export function BoxPlot({ boxes, colors, height = 200, title, width = 320, xLabel, yLabel }: {
  boxes: Box[]; colors: string[]; height?: number; title?: string; width?: number; xLabel?: string; yLabel?: string;
}) {
  const p = usePalette();
  const [hover, setHover] = useState<number | null>(null);
  const valid = boxes.filter(b => b.q1 !== undefined);
  if (!valid.length) return <div className="text-sm text-ink-500 py-6 text-center">No values to plot.</div>;
  const lo = Math.min(...valid.map(b => Math.min(b.whisker_low!, ...(b.outliers ?? []))));
  const hi = Math.max(...valid.map(b => Math.max(b.whisker_high!, ...(b.outliers ?? []))));
  const W = width, H = height, padL = yLabel ? 58 : 42, padB = xLabel ? 50 : 34, padT = 10;
  const span = hi - lo || 1;
  const y = (v: number) => padT + (H - padT - padB) * (1 - (v - lo) / span);
  const bw = (W - padL - 10) / boxes.length;
  const ticks = [lo, lo + span / 2, hi];
  return (
    <div className="relative">
      {title && <div className="text-xs font-medium text-ink-700 dark:text-ink-200 mb-1 mono">{title}</div>}
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ height: CHART_H }} preserveAspectRatio="xMidYMid meet" role="img" aria-label={`Box plot ${title ?? ''}`}>
        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={padL} x2={W - 6} y1={y(t)} y2={y(t)} stroke={p.grid} strokeWidth={1}/>
            <text x={padL - 4} y={y(t) + 3} fontSize={11} textAnchor="end" fill={p.axis}>{fmt(t, 2)}</text>
          </g>
        ))}
        {boxes.map((b, i) => {
          if (b.q1 === undefined) return (
            <text key={i} x={padL + bw * i + bw / 2} y={H / 2} fontSize={11} textAnchor="middle" fill={p.muted}>no data</text>);
          const cx = padL + bw * i + bw / 2, w = Math.min(34, bw * 0.55);
          const c = colors[i % colors.length];
          return (
            <g key={i} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} style={{ cursor: 'default' }}>
              <rect x={cx - bw / 2} y={padT} width={bw} height={H - padT - padB} fill="transparent"/>
              <line x1={cx} x2={cx} y1={y(b.whisker_low!)} y2={y(b.whisker_high!)} stroke={p.axis} strokeWidth={1.5}/>
              <line x1={cx - w / 4} x2={cx + w / 4} y1={y(b.whisker_low!)} y2={y(b.whisker_low!)} stroke={p.axis} strokeWidth={1.5}/>
              <line x1={cx - w / 4} x2={cx + w / 4} y1={y(b.whisker_high!)} y2={y(b.whisker_high!)} stroke={p.axis} strokeWidth={1.5}/>
              <rect x={cx - w / 2} y={y(b.q3!)} width={w} height={Math.max(1, y(b.q1!) - y(b.q3!))} rx={3}
                    fill={c} fillOpacity={hover === i ? 0.75 : 0.5} stroke={c} strokeWidth={1.5}/>
              <line x1={cx - w / 2} x2={cx + w / 2} y1={y(b.median!)} y2={y(b.median!)} stroke={p.text} strokeWidth={2}/>
              {(b.outliers ?? []).slice(0, 60).map((o, k) => (
                <circle key={k} cx={cx + ((k % 5) - 2) * 2} cy={y(o)} r={2.2} fill="none" stroke={c} strokeWidth={1.2}/>
              ))}
              <text x={cx} y={H - padB + 13} fontSize={11} textAnchor="middle" fill={p.axis}>{b.group.split(' ')[0]}</text>
              <text x={cx} y={H - padB + 24} fontSize={11} textAnchor="middle" fill={p.axis}>{b.group.split(' ')[1] ?? ''}</text>
            </g>
          );
        })}
        {yLabel && <text transform={`translate(12 ${padT + (H - padT - padB) / 2}) rotate(-90)`} fontSize={11} textAnchor="middle" fill={p.axis}>{yLabel}</text>}
        {xLabel && <text x={padL + (W - padL - 10) / 2} y={H - 6} fontSize={11} textAnchor="middle" fill={p.axis}>{xLabel}</text>}
      </svg>
      {hover !== null && boxes[hover]?.q1 !== undefined && (
        <div className="absolute top-6 right-1 z-10 rounded-lg shadow-lg bg-white/95 dark:bg-ink-900/95 border border-ink-200 dark:border-ink-700 px-3 py-2 text-[11px] mono pointer-events-none">
          <div className="font-semibold mb-0.5">{boxes[hover].group}</div>
          <div>n = {boxes[hover].n}</div>
          <div>median {fmt(boxes[hover].median)}</div>
          <div>Q1–Q3 {fmt(boxes[hover].q1)} – {fmt(boxes[hover].q3)}</div>
          <div>whiskers {fmt(boxes[hover].whisker_low)} – {fmt(boxes[hover].whisker_high)}</div>
          <div>outliers (IQR×1.5): {boxes[hover].n_outliers}</div>
        </div>
      )}
    </div>
  );
}

/* ---------- Correlation heatmap (diverging blue / grey / red) ------------- */

function divColor(v: number | null, dark: boolean) {
  if (v === null || v === undefined || Number.isNaN(v)) return dark ? '#1e293b' : '#f1f5f9';
  const t = Math.max(-1, Math.min(1, v));
  const neutral = dark ? [51, 65, 85] : [241, 245, 249];
  const pos = dark ? [230, 103, 103] : [211, 47, 47];
  const neg = dark ? [57, 135, 229] : [42, 120, 214];
  const end = t >= 0 ? pos : neg, a = Math.abs(t);
  const c = neutral.map((n, i) => Math.round(n + (end[i] - n) * a));
  return `rgb(${c.join(',')})`;
}

export function Heatmap({ columns, matrix, title }: { columns: string[]; matrix: (number | null)[][]; title?: string }) {
  const { theme } = useTheme();
  const [hover, setHover] = useState<[number, number] | null>(null);
  const n = columns.length;
  return (
    <div>
      {title && <div className="text-xs font-medium text-ink-700 dark:text-ink-200 mb-2">{title}</div>}
      <div className="overflow-auto scroll-thin">
        <div className="inline-grid gap-px" style={{ gridTemplateColumns: `210px repeat(${n}, 22px)` }}>
          {matrix.map((row, i) => (
            <div key={i} className="contents">
              <div className="text-[10px] text-ink-500 truncate pr-1 text-right leading-[22px]" title={columns[i]}>{columns[i]}</div>
              {row.map((v, j) => (
                <div key={j} onMouseEnter={() => setHover([i, j])} onMouseLeave={() => setHover(null)}
                     className={clsx('w-[22px] h-[22px] rounded-[3px]', hover && hover[0] === i && hover[1] === j && 'ring-2 ring-ink-900 dark:ring-white')}
                     style={{ background: divColor(v, theme === 'dark') }}/>
              ))}
            </div>
          ))}
        </div>
      </div>
      <div className="h-5 mt-1 text-[11px] mono text-ink-700 dark:text-ink-200">
        {hover ? <>r({columns[hover[0]]}, {columns[hover[1]]}) = <b>{fmt(matrix[hover[0]][hover[1]], 3)}</b></>
          : <span className="text-ink-500">Hover a cell to read the Pearson r. Blue = negative, red = positive.</span>}
      </div>
    </div>
  );
}

/* ---------- Legend ---------------------------------------------------------- */

export function Legend({ items }: { items: { label: string; color: string; shape?: 'dot' | 'line' | 'square' }[] }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-700 dark:text-ink-200">
      {items.map(i => (
        <span key={i.label} className="inline-flex items-center gap-1.5">
          <span className={clsx('inline-block', i.shape === 'line' ? 'w-4 h-0.5' : i.shape === 'square' ? 'w-3 h-3 rounded-sm' : 'w-2.5 h-2.5 rounded-full')}
                style={{ background: i.color }}/>
          {i.label}
        </span>
      ))}
    </div>
  );
}

/* ---------- Simple sortable table with CSV export ------------------------- */

export function SimpleTable({ rows, columns, maxHeight = '360px', highlight, labels, digits = 4 }: {
  rows: Record<string, unknown>[]; columns?: string[]; maxHeight?: string;
  highlight?: (r: Record<string, unknown>) => string | undefined; labels?: Record<string, ReactNode>; digits?: number;
}) {
  const cols = useMemo(() => columns ?? (rows[0] ? Object.keys(rows[0]) : []), [columns, rows]);
  const [sort, setSort] = useState<{ c: string; d: 1 | -1 } | null>(null);
  const sorted = useMemo(() => {
    if (!sort) return rows;
    return [...rows].sort((a, b) => {
      const x = a[sort.c] as any, y = b[sort.c] as any;
      if (x === y) return 0;
      if (x === null || x === undefined) return 1;
      if (y === null || y === undefined) return -1;
      return (x > y ? 1 : -1) * sort.d;
    });
  }, [rows, sort]);
  if (!rows.length) return <div className="text-sm text-ink-500 py-4 text-center">No rows.</div>;
  return (
    <div className="border border-ink-200 dark:border-ink-800 rounded-lg overflow-auto scroll-thin" style={{ maxHeight }}>
      <table className="min-w-full text-xs">
        <thead className="bg-ink-50 dark:bg-ink-800 sticky top-0 z-10">
          <tr>{cols.map(c => (
            <th key={c} onClick={() => setSort(s => ({ c, d: s?.c === c && s.d === 1 ? -1 : 1 }))}
                className="px-3 py-2 text-left font-semibold text-ink-700 dark:text-ink-200 whitespace-nowrap cursor-pointer select-none hover:text-brand-700">
              {labels?.[c] ?? c}{sort?.c === c ? (sort.d === 1 ? ' ▲' : ' ▼') : ''}
            </th>))}</tr>
        </thead>
        <tbody>
          {sorted.map((r, i) => (
            <tr key={i} className={clsx('border-t border-ink-100 dark:border-ink-800 hover:bg-brand-50/50 dark:hover:bg-brand-900/20', highlight?.(r))}>
              {cols.map(c => {
                const v = r[c];
                return (
                  <td key={c} className="px-3 py-1.5 whitespace-nowrap mono text-[11px] text-ink-700 dark:text-ink-200">
                    {typeof v === 'boolean' ? (v ? '✓' : '✗') : fmt(v, digits)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function InfoDot({ text }: { text: string }) {
  return <Tip text={text}><span className="inline-flex w-4 h-4 rounded-full bg-ink-200 dark:bg-ink-700 text-[10px] items-center justify-center text-ink-700 dark:text-ink-200 cursor-help">i</span></Tip>;
}

/** Large star marker for "the recommended candidate recipe" in scatter charts. */
export function BigStar({ cx, cy, fill, stroke, r = 10 }: { cx?: number; cy?: number; fill?: string; stroke?: string; r?: number }) {
  if (cx === undefined || cy === undefined) return null;
  const pts = Array.from({ length: 10 }, (_, i) => {
    const a = (Math.PI / 5) * i - Math.PI / 2, rr = i % 2 ? r * 0.45 : r;
    return `${cx + rr * Math.cos(a)},${cy + rr * Math.sin(a)}`;
  }).join(' ');
  return <polygon points={pts} fill={fill} stroke={stroke ?? '#fff'} strokeWidth={1.5}/>;
}

/** X-axis tick that wraps long category names onto several lines (full names stay readable). */
export function WrapTick({ x, y, payload, fill, width = 16, fontSize = 12 }: {
  x?: number; y?: number; payload?: { value: string }; fill?: string; width?: number; fontSize?: number;
}) {
  const words = String(payload?.value ?? '').split(' ');
  const lines: string[] = [];
  words.forEach(w => {
    const last = lines[lines.length - 1];
    if (last && (last + ' ' + w).length <= width) lines[lines.length - 1] = last + ' ' + w; else lines.push(w);
  });
  return (
    <g transform={`translate(${x},${y})`}>
      <text textAnchor="middle" fill={fill} fontSize={fontSize}>
        {lines.map((l, i) => <tspan key={i} x={0} dy={i === 0 ? 12 : fontSize + 2}>{l}</tspan>)}
      </text>
    </g>
  );
}
