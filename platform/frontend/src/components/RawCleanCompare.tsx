import { useEffect, useMemo, useState, type ReactNode } from 'react';
import clsx from 'clsx';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis } from 'recharts';
import { ChevronLeft, ChevronRight, ChevronsDownUp, ChevronsUpDown, Loader2 } from 'lucide-react';
import { CardShell, StatCard } from './common';
import { BoxPlot, Legend, axisProps, fmt, usePalette, CHART_H } from './charts';
import { downloadCSV } from './exports';
import { DS } from '../api/client';
import { label as fullLabel, nameOf, xTitle, yTitle } from '../labels';
import { ABSTRACT, Example } from '../edition';
import type { PageData } from '../types';

type Row = Record<string, unknown>;

/* Column groups used by every table of Data Standardization. */
export const GROUPS: { key: string; title: string; test: (c: string) => boolean }[] = [
  { key: 'composition', title: 'Composition', test: c => ['resin_pct', 'hexa_pct_of_resin', 'organic_content_pct', 'additive_pct_of_resin',
      'ca_stearate_pct', 'ca_stearate_missing', 'has_additive', 'novolac_share', 'bisphenol_share', 'lubricant_in_resin', 'raw_sand_gfn', 'raw_sand_gfn_missing', 'sand_sphericity'].includes(c) || c.startsWith('add_') || c.startsWith('resin_family_') || c.startsWith('sand_family_') },
  { key: 'process', title: 'Process', test: c => ['coating_temp_C', 'coating_temp_missing', 'mixing_capacity_kg', 'cooling_water_pct',
      'total_liquid_pct', 'stca_mixing_time_s', 'stca_mixing_stages', 'factory_process_missing'].includes(c) },
  { key: 'properties', title: 'Properties', test: c => ['bending_strength_MPa', 'loi_pct', 'afs_fn', 'tensile_hot_MPa', 'tensile_cold_MPa', 'flow_seconds'].includes(c) },
];

/** Every row of a stored table (the preview endpoint returns at most 500 rows per page). */
export async function fetchAll(sid: string, name: string): Promise<{ columns: string[]; rows: Row[] }> {
  const first: PageData = await DS.preview(sid, name, 1, 500);
  const rows = [...first.rows];
  const pages = Math.ceil(first.total / first.page_size);
  for (let p = 2; p <= pages; p++) rows.push(...(await DS.preview(sid, name, p, 500)).rows);
  return { columns: first.columns, rows };
}

const isNum = (v: unknown) => typeof v === 'number' && Number.isFinite(v);
const empty = (v: unknown) => v === null || v === undefined || v === '' || (typeof v === 'number' && Number.isNaN(v));
const same = (a: unknown, b: unknown) => {
  if (empty(a) && empty(b)) return true;
  if (isNum(a) && isNum(b)) return Math.abs((a as number) - (b as number)) <= 1e-9 * Math.max(1, Math.abs(a as number));
  return String(a) === String(b);
};

interface Stat { column: string; count: number; empty: number; mean: number | null; sd: number | null; min: number | null; max: number | null;
  q1?: number; median?: number; q3?: number }
function stats(rows: Row[], col: string): Stat {
  const v = rows.map(r => r[col]).filter(isNum) as number[];
  const s = [...v].sort((a, b) => a - b);
  const q = (p: number) => s.length ? s[Math.min(s.length - 1, Math.max(0, Math.round(p * (s.length - 1))))] : undefined;
  const mean = v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
  const sd = v.length > 1 && mean !== null ? Math.sqrt(v.reduce((a, b) => a + (b - mean) ** 2, 0) / (v.length - 1)) : null;
  return { column: col, count: v.length, empty: rows.filter(r => empty(r[col])).length, mean, sd,
    min: s.length ? s[0] : null, max: s.length ? s[s.length - 1] : null, q1: q(0.25), median: q(0.5), q3: q(0.75) };
}

/**
 * Raw data and cleaned data side by side: key numbers, data tables, column statistics and plots.
 * matchRows = the two tables share the identifier column, so rows are aligned and changed cells highlighted.
 */
export default function RawCleanCompare({ sid, rawNames, cleanName, what, matchRows = true, rawLabel = 'Raw data (uploaded)',
  cleanLabel = 'Cleaned data', version = 0 }: {
  sid: string; rawNames: string[]; cleanName: string; what: string; matchRows?: boolean; rawLabel?: string; cleanLabel?: string; version?: number;
}) {
  const p = usePalette();
  const [raw, setRaw] = useState<{ columns: string[]; rows: Row[] } | null>(null);
  const [clean, setClean] = useState<{ columns: string[]; rows: Row[] } | null>(null);
  const [err, setErr] = useState('');
  const [grp, setGrp] = useState('properties');
  const [colPick, setCol] = useState('');
  const [page, setPage] = useState(1);
  const [page2, setPage2] = useState(1);
  const [onlyChanged, setOnlyChanged] = useState(false);
  const [allOpen, setAllOpen] = useState<boolean | null>(null);
  const [ver, setVer] = useState(0);
  const PS = 10;

  useEffect(() => {
    setRaw(null); setClean(null); setErr('');
    Promise.all([Promise.all(rawNames.map(n => fetchAll(sid, n))), fetchAll(sid, cleanName)]).then(([rs, c]) => {
      const cols = Array.from(new Set(rs.flatMap(r => r.columns)));
      setRaw({ columns: cols, rows: rs.flatMap(r => r.rows) }); setClean(c);
    }).catch(() => setErr('The comparison could not be loaded. Clean the data again and reopen this section.'));
  }, [sid, rawNames.join(','), cleanName, version]); // eslint-disable-line

  const idCol = raw?.columns.includes('formulation_id') ? 'formulation_id' : raw?.columns[0] ?? '';
  const numCols = useMemo(() => !raw || !clean ? [] :
    raw.columns.filter(c => c !== idCol && clean.columns.includes(c) && [...raw.rows, ...clean.rows].some(r => isNum(r[c]))), [raw, clean, idCol]);
  const groupCols = (g: string) => g === 'all' ? numCols : numCols.filter(GROUPS.find(x => x.key === g)!.test);
  const shown = groupCols(grp);
  const col = numCols.includes(colPick) ? colPick : (groupCols('properties')[0] ?? numCols[0] ?? '');

  /* Rows aligned by identifier (k-th occurrence of an id in raw ↔ k-th occurrence in cleaned). */
  const aligned = useMemo(() => {
    if (!raw || !clean || !matchRows) return [];
    const key = (rows: Row[]) => { const seen: Record<string, number> = {}; return rows.map(r => { const id = String(r[idCol]); seen[id] = (seen[id] ?? 0) + 1; return `${id}#${seen[id]}`; }); };
    const ck = key(clean.rows), map = new Map(ck.map((k, i) => [k, clean.rows[i]]));
    return key(raw.rows).map((k, i) => {
      const r = raw.rows[i], c = map.get(k) ?? null;
      const changed = c ? numCols.filter(x => !same(r[x], c[x])) : [];
      return { id: String(r[idCol]), r, c, changed };
    });
  }, [raw, clean, matchRows, idCol, numCols]);

  if (err) return <div className="text-sm text-rose-600">{err}</div>;
  if (!raw || !clean) return <div className="flex items-center gap-2 text-sm text-ink-500"><Loader2 size={14} className="animate-spin"/> Loading the raw and the cleaned data…</div>;

  const removed = aligned.filter(a => !a.c).length;
  const changedRows = aligned.filter(a => a.c && a.changed.length).length;
  const changedCells = aligned.reduce((n, a) => n + a.changed.length, 0);
  const emptyRaw = raw.rows.reduce((n, r) => n + numCols.filter(c => empty(r[c])).length, 0);
  const emptyClean = clean.rows.reduce((n, r) => n + numCols.filter(c => empty(r[c])).length, 0);
  const sRaw = shown.map(c => stats(raw.rows, c)), sClean = shown.map(c => stats(clean.rows, c));
  const statRows = (s: Stat[]) => s.map(x => ({ 'Data column': fullLabel(x.column), 'Values': x.count, 'Empty cells': x.empty,
    'Mean': x.mean, 'SD': x.sd, 'Min': x.min, 'Max': x.max }));

  const grpSel = (
    <div className="inline-flex flex-wrap rounded-lg border border-ink-200 dark:border-ink-700 p-0.5">
      {[...GROUPS, { key: 'all', title: 'All columns' }].map(x => (
        <button key={x.key} onClick={() => { setGrp(x.key); setPage(1); }} className={clsx('px-3 py-1 text-xs rounded-md', grp === x.key ? 'bg-brand-600 text-white' : 'text-ink-500')}>
          {x.title} ({groupCols(x.key).length})</button>))}
    </div>);
  const colSel = (
    <div>
      <select className="input !w-auto max-w-full !py-1 text-xs" value={col} onChange={e => setCol(e.target.value)} aria-label="Data column to compare">
        {numCols.map(c => <option key={c} value={c}>{fullLabel(c)}</option>)}
      </select>
      <Example>choose “{fullLabel(groupCols('properties')[0] ?? numCols[0])}” to compare its distribution before and after cleaning.</Example>
    </div>);
  const card = (title: string, body: ReactNode, o: { info?: string; csv?: () => void; open?: boolean; enlarge?: boolean } = {}) => (
    <CardShell key={`${title}-${ver}`} title={title} info={o.info} onExportCSV={o.csv} enlargeable={o.enlarge}
      defaultOpen={allOpen ?? o.open ?? true}>{body}</CardShell>);

  /* ---- side-by-side data tables ---- */
  const Pager = ({ pg, set, total }: { pg: number; set: (n: number) => void; total: number }) => {
    const pages = Math.max(1, Math.ceil(total / PS));
    return (
      <div className="flex items-center justify-between text-xs mt-1">
        <button className="btn-ghost btn-sm" disabled={pg <= 1} onClick={() => set(pg - 1)}><ChevronLeft size={14}/> Prev</button>
        <span className="text-ink-500">page {pg} of {pages} · {total} rows</span>
        <button className="btn-ghost btn-sm" disabled={pg >= pages} onClick={() => set(pg + 1)}>Next <ChevronRight size={14}/></button>
      </div>);
  };
  const tableCols = shown;
  const Tbl = ({ rows, side }: { rows: { id: string; v: Row | null; changed: string[]; removed?: boolean }[]; side: 'raw' | 'clean' }) => (
    <div className="border border-ink-200 dark:border-ink-800 rounded-lg overflow-auto scroll-thin max-h-[420px]">
      <table className="min-w-full text-xs">
        <thead className={clsx('sticky top-0 z-10', side === 'raw' ? 'bg-slate-100 dark:bg-slate-800' : 'bg-emerald-50 dark:bg-emerald-900/30')}>
          <tr><th className="px-2 py-2 text-left whitespace-nowrap">Formulation ID</th>
            {tableCols.map(c => <th key={c} className="px-2 py-2 text-left font-semibold min-w-[96px] max-w-[160px] whitespace-normal leading-tight">{fullLabel(c)}</th>)}</tr>
        </thead>
        <tbody>{rows.map((r, i) => (
          <tr key={i} className={clsx('border-t border-ink-100 dark:border-ink-800', r.removed && 'bg-rose-50 dark:bg-rose-900/20')}>
            <td className="px-2 py-1 mono font-semibold whitespace-nowrap">{r.id}</td>
            {r.removed && side === 'clean'
              ? <td colSpan={tableCols.length} className="px-2 py-1 text-rose-700 dark:text-rose-300 italic">removed by cleaning</td>
              : tableCols.map(c => {
                  const v = r.v?.[c], ch = r.changed.includes(c);
                  return <td key={c} className={clsx('px-2 py-1 mono text-right whitespace-nowrap',
                    ch && (side === 'clean' ? (empty(v) ? 'bg-rose-100 text-rose-800 dark:bg-rose-900/40 dark:text-rose-200 font-semibold' : 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-100 font-semibold') : 'bg-amber-50 dark:bg-amber-900/20'))}>
                    {empty(v) ? <span className="text-ink-400">—</span> : fmt(v, 4)}</td>;
                })}
          </tr>))}</tbody>
      </table>
    </div>);
  const list = onlyChanged ? aligned.filter(a => !a.c || a.changed.length) : aligned;
  const slice = list.slice((page - 1) * PS, page * PS);
  const tables = matchRows ? (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-3">{grpSel}
        <label className="flex items-center gap-2 text-xs cursor-pointer"><input type="checkbox" checked={onlyChanged} onChange={e => { setOnlyChanged(e.target.checked); setPage(1); }}/>
          Show only rows changed or removed by cleaning</label></div>
      <Legend items={[{ label: 'value changed by cleaning', color: '#f59e0b', shape: 'square' }, { label: 'value set empty by cleaning', color: '#f43f5e', shape: 'square' }, { label: 'row removed by cleaning', color: '#fecdd3', shape: 'square' }]}/>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-3">
        <div><div className="font-semibold text-sm mb-1">{rawLabel}</div><Tbl side="raw" rows={slice.map(a => ({ id: a.id, v: a.r, changed: a.changed, removed: !a.c }))}/></div>
        <div><div className="font-semibold text-sm mb-1">{cleanLabel}</div><Tbl side="clean" rows={slice.map(a => ({ id: a.id, v: a.c, changed: a.changed, removed: !a.c }))}/></div>
      </div>
      <Pager pg={page} set={setPage} total={list.length}/>
    </div>
  ) : (
    <div className="space-y-2">
      {grpSel}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-3">
        <div><div className="font-semibold text-sm mb-1">{rawLabel}</div>
          <Tbl side="raw" rows={raw.rows.slice((page - 1) * PS, page * PS).map(r => ({ id: String(r[idCol]), v: r, changed: [] }))}/>
          <Pager pg={page} set={setPage} total={raw.rows.length}/></div>
        <div><div className="font-semibold text-sm mb-1">{cleanLabel}</div>
          <Tbl side="clean" rows={clean.rows.slice((page2 - 1) * PS, page2 * PS).map(r => ({ id: String(r[idCol]), v: r, changed: [] }))}/>
          <Pager pg={page2} set={setPage2} total={clean.rows.length}/></div>
      </div>
    </div>);

  /* ---- plots ---- */
  const miss = numCols.map(c => ({ column: c, raw: raw.rows.filter(r => empty(r[c])).length, clean: clean.rows.filter(r => empty(r[c])).length }))
    .filter(m => m.raw || m.clean);
  const missMax = Math.max(1, ...miss.map(m => Math.max(m.raw, m.clean)));
  const missChart = (key: 'raw' | 'clean', color: string, t: string) => (
    <div><div className="text-sm font-semibold text-center">{t}</div>
      <ResponsiveContainer width="100%" height={CHART_H} className="compact-ticks">
        <BarChart data={miss} layout="vertical" margin={{ top: 6, right: 16, bottom: 22, left: 8 }}>
          <CartesianGrid stroke={p.grid} horizontal={false}/>
          <XAxis type="number" domain={[0, missMax]} allowDecimals={false} {...axisProps(p)} label={xTitle('Empty cells [count]', p.axis, -14)}/>
          <YAxis type="category" dataKey="column" width={170} interval={0} {...axisProps(p)} tick={{ fontSize: 11, fill: p.axis }} tickFormatter={nameOf}/>
          <RTooltip labelFormatter={v => fullLabel(String(v))}/>
          <Bar dataKey={key} name="Empty cells" fill={color} radius={[0, 4, 4, 0]}/>
        </BarChart>
      </ResponsiveContainer></div>);

  const vr = raw.rows.map(r => r[col]).filter(isNum) as number[], vc = clean.rows.map(r => r[col]).filter(isNum) as number[];
  const lo = Math.min(...vr, ...vc), hi = Math.max(...vr, ...vc), NB = 12, w = (hi - lo) / NB || 1;
  const hist = (v: number[]) => Array.from({ length: NB }, (_, i) => ({ x: lo + w * (i + 0.5), label: `${fmt(lo + w * i, 3)} – ${fmt(lo + w * (i + 1), 3)}`,
    n: v.filter(x => (i === NB - 1 ? x >= lo + w * i : x >= lo + w * i && x < lo + w * (i + 1))).length }));
  const hR = hist(vr), hC = hist(vc), hMax = Math.max(1, ...hR.map(h => h.n), ...hC.map(h => h.n));
  const histChart = (data: typeof hR, color: string, t: string, n: number) => (
    <div><div className="text-sm font-semibold text-center">{t} · {n} values</div>
      <ResponsiveContainer width="100%" height={CHART_H}>
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 26, left: 12 }} barCategoryGap={1}>
          <CartesianGrid stroke={p.grid} vertical={false}/>
          <XAxis dataKey="x" {...axisProps(p)} tickFormatter={v => fmt(v, 2)} tick={{ fontSize: 11, fill: p.axis }} label={xTitle(fullLabel(col), p.axis, -16)}/>
          <YAxis domain={[0, hMax]} allowDecimals={false} {...axisProps(p)} label={yTitle('Number of rows', p.axis, -2)}/>
          <RTooltip labelFormatter={(_l, pl: any) => pl?.[0]?.payload?.label ?? ''}/>
          <Bar dataKey="n" name="Rows" fill={color} radius={[3, 3, 0, 0]}/>
        </BarChart>
      </ResponsiveContainer></div>);
  const bR = stats(raw.rows, col), bC = stats(clean.rows, col);
  const box = (s: Stat, g: string) => s.count ? { group: g, n: s.count, q1: s.q1, median: s.median, q3: s.q3, whisker_low: s.min ?? 0, whisker_high: s.max ?? 0, outliers: [], n_outliers: 0 } : { group: g };

  const keyNumbers = (
    <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
      <StatCard label={`Rows: ${rawLabel.split(' (')[0].toLowerCase()} → cleaned`} value={`${raw.rows.length} → ${clean.rows.length}`} tone={clean.rows.length < raw.rows.length ? 'warn' : 'ok'}/>
      <StatCard label="Empty cells (numeric columns)" value={`${emptyRaw} → ${emptyClean}`} tone={emptyClean <= emptyRaw ? 'ok' : 'warn'}/>
      <StatCard label="Numeric data columns compared" value={numCols.length}/>
      {matchRows && <StatCard label="Rows removed by cleaning" value={removed} tone={removed ? 'warn' : 'ok'}/>}
      {matchRows && <StatCard label="Rows with changed values" value={changedRows} tone={changedRows ? 'warn' : 'ok'}/>}
      {matchRows && <StatCard label="Cells changed or set empty" value={changedCells} tone={changedCells ? 'warn' : 'ok'}/>}
    </div>);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-ink-600 dark:text-ink-300">{rawLabel} on the left, {cleanLabel.toLowerCase()} on the right. Every table and plot can be viewed or collapsed.</span>
        <div className="ml-auto flex gap-1">
          <button className="btn-secondary btn-sm" onClick={() => { setAllOpen(true); setVer(v => v + 1); }}><ChevronsUpDown size={14}/> View all</button>
          <button className="btn-secondary btn-sm" onClick={() => { setAllOpen(false); setVer(v => v + 1); }}><ChevronsDownUp size={14}/> Collapse all</button>
        </div>
      </div>
      {keyNumbers}
      {!ABSTRACT && card(`Side-by-Side Data Tables: ${what}`, tables, {
        info: matchRows ? 'The same formulations on both sides. Highlighted cells were changed (amber) or set empty (red) by cleaning; red rows were removed.'
                        : 'The raw rows (left) and the cleaned, gap-filled formulations (right). Identical literature recipes were averaged, so the rows are not one-to-one.',
        open: true })}
      {card(`Side-by-Side Column Statistics: ${what}`, (
        <div className="space-y-2">
          {grpSel}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-3">
            <div><div className="font-semibold text-sm mb-1">{rawLabel}</div>
              <StatTable rows={statRows(sRaw)} other={statRows(sClean)}/></div>
            <div><div className="font-semibold text-sm mb-1">{cleanLabel}</div>
              <StatTable rows={statRows(sClean)} other={statRows(sRaw)} mark/></div>
          </div>
          <div className="text-xs text-ink-500">SD = Standard Deviation; Min / Max = smallest / largest value. Values that differ between raw and cleaned data are highlighted on the cleaned side.</div>
        </div>), {
        info: 'Count, empty cells, mean, standard deviation, minimum and maximum of each numeric column before and after cleaning.',
        csv: () => downloadCSV(`${what.replace(/\W+/g, '_')}_raw_vs_cleaned_statistics.csv`, shown.map((c, i) => ({ column: c,
          raw_values: sRaw[i].count, cleaned_values: sClean[i].count, raw_empty: sRaw[i].empty, cleaned_empty: sClean[i].empty,
          raw_mean: sRaw[i].mean, cleaned_mean: sClean[i].mean, raw_sd: sRaw[i].sd, cleaned_sd: sClean[i].sd,
          raw_min: sRaw[i].min, cleaned_min: sClean[i].min, raw_max: sRaw[i].max, cleaned_max: sClean[i].max }))) })}
      {numCols.length > 0 && card(`Distribution of One Column: Raw vs Cleaned (${nameOf(col)})`, (
        <div className="space-y-2">
          {colSel}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">{histChart(hR, p.s1, rawLabel, vr.length)}{histChart(hC, p.s3, cleanLabel, vc.length)}</div>
          <div className="text-xs text-ink-500">Both histograms use the same bins and the same vertical axis, so the bars can be compared directly.</div>
        </div>), { info: 'Histogram of the selected column before (left) and after (right) cleaning.', enlarge: true })}
      {!ABSTRACT && miss.length > 0 && card('Empty Cells per Column: Raw vs Cleaned', (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">{missChart('raw', p.s1, rawLabel)}{missChart('clean', p.s3, cleanLabel)}</div>),
        { info: 'Empty cells of every numeric column, raw (left) and cleaned (right), on the same axis.', enlarge: true,
          csv: () => downloadCSV(`${what.replace(/\W+/g, '_')}_empty_cells_raw_vs_cleaned.csv`, miss) })}
      {!ABSTRACT && numCols.length > 0 && card(`Box Plot: Raw vs Cleaned (${nameOf(col)})`, (
        <div className="space-y-2">{colSel}
          <BoxPlot boxes={[box(bR, 'Raw data'), box(bC, 'Cleaned data')]} colors={[p.s1, p.s3]} height={CHART_H} width={520}
            xLabel="Data version" yLabel={fullLabel(col)}/>
          <div className="text-xs text-ink-500">Box = 25th–75th percentile, line = median, whiskers = minimum / maximum.</div>
        </div>), { info: 'Spread of the selected column before and after cleaning, side by side.', enlarge: true })}
    </div>
  );
}

function StatTable({ rows, other, mark }: { rows: Record<string, unknown>[]; other: Record<string, unknown>[]; mark?: boolean }) {
  if (!rows.length) return <div className="text-sm text-ink-500">No numeric columns in this group.</div>;
  const cols = Object.keys(rows[0]);
  return (
    <div className="border border-ink-200 dark:border-ink-800 rounded-lg overflow-auto scroll-thin max-h-[380px]">
      <table className="min-w-full text-xs">
        <thead className="bg-ink-50 dark:bg-ink-800 sticky top-0"><tr>{cols.map((c, j) => <th key={c} className={clsx('px-2 py-2 leading-tight align-bottom', j === 0 ? 'text-left' : 'text-right')}>{c}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => (
          <tr key={i} className="border-t border-ink-100 dark:border-ink-800">{cols.map((c, j) => {
            const diff = mark && j > 0 && !same(r[c], other[i]?.[c]);
            return <td key={c} className={clsx('px-2 py-1', j === 0 ? 'min-w-[150px] max-w-[220px] whitespace-normal leading-tight' : 'whitespace-nowrap mono text-right', diff && 'bg-amber-100 dark:bg-amber-900/40 font-semibold')}>{j > 0 ? fmt(r[c], 3) : String(r[c])}</td>;
          })}</tr>))}</tbody>
      </table>
    </div>
  );
}
