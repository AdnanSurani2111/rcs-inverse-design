import { useEffect, useRef, useState, type ReactNode } from 'react';
import clsx from 'clsx';
import { Beaker, ChevronsLeftRight, Factory, Target as TargetIcon } from 'lucide-react';
import { CardShell, InfoTip } from './common';
import { fmt } from './charts';
import { StatusCell } from './RecipeValidation';
import { downloadUrl } from './exports';
import { FIELDS, TARGETS, label, nameOf, profileName, resinName, sandName, unitOf } from '../labels';

/* "All Recommended Candidate Recipes": Composition, Process and Properties in ONE table,
   colour-separated, with a horizontal slider. The same columns and names as the exported
   All_Recommended_Candidate_Recipes.xlsx / .csv. */

export type Sec = 'ID' | 'A' | 'B' | 'C';
interface Col { sec: Sec; h: string; v: (r: any, d: any, kg: number) => any; digits?: number; help?: string }

export const SEC_NAME: Record<Sec, string> = { ID: 'Candidate Recipe', A: 'A · Composition', B: 'B · Process', C: 'C · Properties' };
const HEAD: Record<Sec, string> = {
  ID: 'bg-slate-600 text-white', A: 'bg-[#1E5F69] text-white', B: 'bg-[#7C513A] text-white', C: 'bg-[#5B497E] text-white',
};
const SUB: Record<Sec, string> = {
  ID: 'bg-slate-100 dark:bg-slate-800', A: 'bg-[#DDF0F0] dark:bg-teal-900/40', B: 'bg-[#F4E6DB] dark:bg-orange-900/30',
  C: 'bg-[#EDE7F6] dark:bg-violet-900/40',
};
const BODY: Record<Sec, string> = {
  ID: '', A: 'bg-[#F2FAFA] dark:bg-teal-900/10', B: 'bg-[#FBF5F0] dark:bg-orange-900/10', C: 'bg-[#F8F5FC] dark:bg-violet-900/10',
};

const resinKg = (r: any, kg: number) => kg * r.features.resin_pct / 100;
const tUnit = (t: string) => (unitOf(t) ? ` [${unitOf(t)}]` : '');

export function candidateColumns(withValidation = false, withProps = true): Col[] {
  const cols: Col[] = [
    { sec: 'ID', h: 'Rank', v: r => r.rank, digits: 0, help: 'Rank 1 = best: Pareto front first, then the smallest weighted normalised error.' },
    { sec: 'ID', h: 'Candidate Recipe ID', v: r => r.recipe_id },
    { sec: 'ID', h: 'Source Profile', v: r => profileName(r.source_profile) },
    { sec: 'ID', h: 'Pareto Front Rank', v: r => r.pareto_rank, digits: 0 },
  ];
  if (withValidation) cols.push({ sec: 'ID', h: 'Validation (Module 3 software check)', v: r => r.validation?.decision });
  cols.push(
    { sec: 'A', h: 'Sand Family', v: r => sandName(r.sand) },
    { sec: 'A', h: 'Sand Batch [kg]', v: (_r, _d, kg) => kg, digits: 2 },
    { sec: 'A', h: 'Resin Family', v: r => resinName(r.resin_family) },
    { sec: 'A', h: label('resin_pct'), v: r => r.features.resin_pct, help: FIELDS.resin_pct.help },
    { sec: 'A', h: 'Resin [kg]', v: (r, _d, kg) => resinKg(r, kg) },
    { sec: 'A', h: label('hexa_pct_of_resin'), v: r => r.features.hexa_pct_of_resin, help: FIELDS.hexa_pct_of_resin.help },
    { sec: 'A', h: 'Hexamine Curing Agent (Hexa) [kg]', v: (r, _d, kg) => resinKg(r, kg) * r.features.hexa_pct_of_resin / 100 },
    { sec: 'A', h: label('organic_content_pct'), v: r => r.features.resin_pct * (1 + r.features.hexa_pct_of_resin / 100), help: FIELDS.organic_content_pct.help },
    { sec: 'A', h: label('additive_pct_of_resin'), v: r => r.features.additive_pct_of_resin },
    { sec: 'A', h: 'Additive [kg]', v: (r, _d, kg) => resinKg(r, kg) * r.features.additive_pct_of_resin / 100 },
    { sec: 'A', h: label('ca_stearate_pct'), v: r => r.features.ca_stearate_pct, help: FIELDS.ca_stearate_pct.help },
    { sec: 'A', h: 'Additive Type', v: r => r.additive_type ?? '—' },
    { sec: 'A', h: label('raw_sand_gfn'), v: r => (r.features.raw_sand_gfn_missing >= 0.5 ? 'not stated' : r.features.raw_sand_gfn), digits: 1, help: FIELDS.raw_sand_gfn.help },
    { sec: 'A', h: label('sand_sphericity'), v: r => r.features.sand_sphericity, digits: 2, help: FIELDS.sand_sphericity.help },
    { sec: 'A', h: label('novolac_share'), v: r => r.features.novolac_share, digits: 2, help: FIELDS.novolac_share.help },
    ...['coating_temp_C', 'mixing_capacity_kg', 'cooling_water_pct', 'total_liquid_pct', 'stca_mixing_time_s', 'stca_mixing_stages']
      .map(k => ({ sec: 'B' as Sec, h: label(k), v: (r: any) => r.features[k], digits: k === 'stca_mixing_stages' ? 0 : 4, help: FIELDS[k].help })),
    ...(!withProps ? [] : TARGETS.flatMap(t => [
      { sec: 'C' as Sec, h: `Desired ${nameOf(t)}${tUnit(t)}`, v: (_r: any, d: any) => d.targets[t] },
      { sec: 'C' as Sec, h: `Predicted ${nameOf(t)}${tUnit(t)}`, v: (r: any) => r.forward_recheck[t], help: 'Fresh run of the Forward model on the final candidate recipe.' },
      { sec: 'C' as Sec, h: `Difference ${nameOf(t)}${tUnit(t)}`, v: (r: any, d: any) => Math.abs(r.forward_recheck[t] - d.targets[t]), help: '|Predicted − Desired|' },
    ])),
  );
  return cols;
}

/** Horizontally scrollable, colour-sectioned table with a slider and section jump buttons. */
export interface SecCol { sec: Sec; h: string; v: (r: any) => any; digits?: number; help?: string; status?: boolean; rank?: boolean }
export function SectionedTable({ title, info, cols, rows, rowKey, exportUrl, note, names = SEC_NAME, defaultOpen = true, toolbar }: {
  title: string; info?: string; cols: SecCol[]; rows: any[]; rowKey: (r: any) => string;
  exportUrl?: { xlsx?: string; csv?: string }; note?: string; names?: Record<Sec, string>; defaultOpen?: boolean; toolbar?: ReactNode;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState(0);
  const [max, setMax] = useState(0);
  useEffect(() => {
    const el = box.current; if (!el) return;
    const upd = () => { setMax(Math.max(0, el.scrollWidth - el.clientWidth)); setPos(el.scrollLeft); };
    upd(); el.addEventListener('scroll', upd); window.addEventListener('resize', upd);
    const ro = new ResizeObserver(upd); ro.observe(el);
    return () => { el.removeEventListener('scroll', upd); window.removeEventListener('resize', upd); ro.disconnect(); };
  }, [rows.length]);
  const groups: { sec: Sec; n: number }[] = [];
  cols.forEach(c => { const g = groups[groups.length - 1]; if (g && g.sec === c.sec) g.n += 1; else groups.push({ sec: c.sec, n: 1 }); });
  const jump = (sec: Sec) => {
    const el = box.current; if (!el) return;
    const th = el.querySelector<HTMLElement>(`[data-sec="${sec}"]`);
    if (th) el.scrollTo({ left: Math.max(0, th.offsetLeft - 260), behavior: 'smooth' });
  };
  return (
    <CardShell title={title} info={info} defaultOpen={defaultOpen}
      onExportXLSX={exportUrl?.xlsx ? () => downloadUrl(exportUrl.xlsx!) : undefined}
      onExportCSV={exportUrl?.csv ? () => downloadUrl(exportUrl.csv!) : undefined}>
      {toolbar && <div className="mb-3">{toolbar}</div>}
      <div className="flex flex-wrap items-center gap-2 mb-2">
        {(['A', 'B', 'C'] as Sec[]).filter(x => cols.some(c => c.sec === x)).map(s => (
          <button key={s} onClick={() => jump(s)} className={clsx('btn-sm btn !text-white', HEAD[s])}>
            {s === 'A' ? <Beaker size={14}/> : s === 'B' ? <Factory size={14}/> : <TargetIcon size={14}/>}{names[s]}</button>))}
        <div className="flex items-center gap-2 flex-1 min-w-[240px]">
          <ChevronsLeftRight size={18} className="text-ink-500 shrink-0"/>
          <input type="range" min={0} max={max || 1} value={pos} disabled={!max} aria-label="Scroll the table left or right"
                 onChange={e => { const v = Number(e.target.value); setPos(v); if (box.current) box.current.scrollLeft = v; }}
                 className="w-full accent-brand-600 cursor-pointer"/>
        </div>
      </div>
      <div ref={box} className="overflow-x-auto overflow-y-auto max-h-[520px] scroll-thin border border-ink-200 dark:border-ink-800 rounded-lg">
        <table className="min-w-max text-sm border-separate border-spacing-0">
          <thead className="sticky top-0 z-20">
            <tr>{groups.map((g, i) => (
              <th key={i} colSpan={g.n} data-sec={g.sec} className={clsx('px-3 py-1.5 text-center font-bold tracking-wide uppercase text-[13px]', HEAD[g.sec])}>{names[g.sec]}</th>))}</tr>
            <tr>{cols.map((c, j) => (
              <th key={c.h} className={clsx('px-3 py-2 text-left align-bottom font-semibold border-b border-ink-200 dark:border-ink-700 min-w-[120px] max-w-[190px] whitespace-normal leading-tight', SUB[c.sec],
                j < 2 && 'sticky z-30', j === 0 && 'left-0 min-w-[64px]', j === 1 && 'left-[64px] min-w-[170px]')}>
                <span className="inline-flex items-start gap-1">{c.h}{c.help && <InfoTip text={c.help} size={14}/>}</span></th>))}</tr>
          </thead>
          <tbody>{rows.map(r => (
            <tr key={rowKey(r)} className={clsx(cols[0]?.rank && cols[0].v(r) === 1 && '[&>td]:!bg-amber-50 dark:[&>td]:!bg-amber-900/20 [&>td]:font-semibold')}>{cols.map((c, j) => {
              const v = c.v(r);
              return (
                <td key={c.h} className={clsx('px-3 py-1.5 border-b border-ink-100 dark:border-ink-800 whitespace-nowrap', BODY[c.sec],
                  typeof v === 'number' && 'text-right mono', j < 2 && 'sticky z-10 bg-white dark:bg-ink-900', j === 0 && 'left-0 font-bold', j === 1 && 'left-[64px] mono font-semibold')}>
                  {c.rank ? <RankBadge n={v}/> : c.status ? <StatusCell value={v}/> : typeof v === 'number' ? fmt(v, c.digits ?? 4) : v}</td>);
            })}</tr>))}</tbody>
        </table>
      </div>
      {note && <div className="text-xs text-ink-500 mt-2">{note}</div>}
    </CardShell>
  );
}

export function RankBadge({ n }: { n: number }) {
  return <span className={clsx('inline-flex w-8 h-8 rounded-full items-center justify-center font-bold text-base',
    n === 1 ? 'bg-amber-400 text-amber-950 ring-2 ring-amber-200' : n <= 3 ? 'bg-brand-600 text-white' : 'bg-ink-100 text-ink-700 dark:bg-ink-800 dark:text-ink-200')}>{n}</span>;
}

export function AllCandidatesTable({ d, rows, sandKg, exportUrl, title, toolbar, withProps = true }: { d: any; rows: any[]; sandKg: number; sid?: string; exportUrl?: { xlsx: string; csv: string }; title?: string; toolbar?: ReactNode; withProps?: boolean }) {
  const cols: SecCol[] = candidateColumns(false, withProps).map(c => ({ ...c, rank: c.h === 'Rank', v: (r: any) => c.v(r, d, sandKg) }));
  return (
    <SectionedTable title={title ?? `All Recommended Candidate Recipes (${rows.length}) — Composition, Process and Properties`}
      info="One table with the three sections side by side. Use the slider or the section buttons to move left / right. The Excel file has the same columns with the same colours."
      cols={cols} rows={[...rows].sort((a, b) => a.rank - b.rank)} rowKey={r => r.recipe_id} exportUrl={exportUrl} toolbar={toolbar}
      note="Sorted by Rank: Rank 1 (gold) is the best candidate recipe — Pareto front first, then the smallest weighted normalised error. Model predictions, not laboratory results."/>
  );
}

/** The values the user entered. */
export function DesiredValues({ d }: { d: any }) {
  return (
    <div className="rounded-xl border-2 border-brand-200 dark:border-brand-800 bg-brand-50/60 dark:bg-brand-900/20 p-4">
      <div className="font-semibold text-ink-900 dark:text-ink-50 mb-2 flex items-center gap-2">Desired properties you entered
        <InfoTip text="The values entered in the Candidate Recipe Recommendation form. Every candidate recipe is compared with these values."/></div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {TARGETS.filter(t => d.targets[t] !== undefined).map(t => (
          <div key={t} className="rounded-lg bg-white dark:bg-ink-900 border border-ink-200 dark:border-ink-700 px-3 py-2">
            <div className="text-sm text-ink-600 dark:text-ink-300">{nameOf(t)}</div>
            <div className="text-2xl font-bold mono text-brand-800 dark:text-brand-200">{fmt(d.targets[t], 3)} <span className="text-base font-medium text-ink-500">{unitOf(t)}</span></div>
          </div>))}
      </div>
      <div className="text-sm text-ink-600 dark:text-ink-300 mt-2">Model pair: <b>{d.model_name}</b> · Number of candidate recipes requested: <b>{d.n_requested}</b> · Reverse-model seed: <b>{d.reverse_seed}</b> · Sand batch: <b>{fmt(d.sand_batch_kg, 0)} kg</b></div>
    </div>
  );
}

/** Ranking of the candidate recipes, sorted by rank. */
export function RankingTable({ d, rows, selected, onSelect, title = 'Ranking of the Recommended Candidate Recipes' }: { d: any; rows: any[]; selected?: string; onSelect?: (id: string) => void; title?: string }) {
  const sorted = [...rows].sort((a, b) => a.rank - b.rank);
  return (
    <CardShell title={title}
      info="Rank 1 = best. Candidate recipes on the Pareto front (no other candidate recipe is better on every property) come first; inside a front, the smaller weighted normalised error ranks higher.">
      <div className="overflow-x-auto max-h-[460px] overflow-y-auto scroll-thin border border-ink-200 dark:border-ink-800 rounded-lg">
        <table className="min-w-full text-sm">
          <thead className="bg-ink-50 dark:bg-ink-800 sticky top-0"><tr className="text-left text-ink-700 dark:text-ink-200">
            <th className="px-3 py-2">Rank</th><th className="px-3">Candidate Recipe ID</th><th className="px-3">Source Profile</th>
            <th className="px-3">Pareto Front Rank</th><th className="px-3 text-right">Weighted normalised error</th>
            <th className="px-3 text-right">Largest error [training SD units]</th>
            {TARGETS.map(t => <th key={t} className="px-3 text-right">Predicted {nameOf(t)}{tUnit(t)}</th>)}</tr></thead>
          <tbody>{sorted.map(r => (
            <tr key={r.recipe_id} onClick={() => onSelect?.(r.recipe_id)}
                className={clsx('border-t border-ink-100 dark:border-ink-800', onSelect && 'cursor-pointer hover:bg-brand-50/50 dark:hover:bg-brand-900/20',
                  selected === r.recipe_id && 'ring-2 ring-inset ring-brand-500')}>
              <td className="px-3 py-1.5"><span className={clsx('inline-flex w-8 h-8 rounded-full items-center justify-center font-bold',
                r.rank === 1 ? 'bg-amber-400 text-amber-950' : r.rank <= 3 ? 'bg-brand-100 text-brand-800 dark:bg-brand-900/50 dark:text-brand-100' : 'bg-ink-100 text-ink-700 dark:bg-ink-800 dark:text-ink-200')}>{r.rank}</span></td>
              <td className="px-3 mono font-semibold">{r.recipe_id}</td>
              <td className="px-3">{profileName(r.source_profile)}</td>
              <td className="px-3 mono">{r.pareto_rank}</td>
              <td className="px-3 text-right mono">{fmt(r.score, 5)}</td>
              <td className="px-3 text-right mono">{fmt(r.max_sd_error, 3)}</td>
              {TARGETS.map(t => <td key={t} className="px-3 text-right mono">{fmt(r.forward_recheck[t], 3)}</td>)}
            </tr>))}</tbody>
        </table>
      </div>
      <div className="text-xs text-ink-500 mt-2">Desired values: {TARGETS.map(t => `${nameOf(t)} ${fmt(d.targets[t], 3)}${unitOf(t) ? ' ' + unitOf(t) : ''}`).join(' · ')}</div>
    </CardShell>
  );
}

/** Final Recommended Candidate Recipe: Composition and Process only. */
export function RecommendedRecipeCard({ r, sandKg, title = 'Recommended Candidate Recipe', showStatus = true }: { r: any; sandKg: number; title?: string; showStatus?: boolean }) {
  const f = r.features, rk = sandKg * f.resin_pct / 100;
  const comp: [string, string][] = [
    ['Sand Family', sandName(r.sand)], ['Resin Family', resinName(r.resin_family)],
    [label('resin_pct'), fmt(f.resin_pct, 4)], [`Resin [kg] (for ${fmt(sandKg, 0)} kg sand)`, fmt(rk, 4)],
    [label('hexa_pct_of_resin'), fmt(f.hexa_pct_of_resin, 4)], ['Hexamine Curing Agent (Hexa) [kg]', fmt(rk * f.hexa_pct_of_resin / 100, 4)],
    [label('organic_content_pct'), fmt(f.resin_pct * (1 + f.hexa_pct_of_resin / 100), 4)],
    [label('additive_pct_of_resin'), fmt(f.additive_pct_of_resin, 4)], ['Additive [kg]', fmt(rk * f.additive_pct_of_resin / 100, 4)],
    [label('ca_stearate_pct'), fmt(f.ca_stearate_pct, 4)],
    [label('raw_sand_gfn'), f.raw_sand_gfn_missing >= 0.5 ? 'not stated' : fmt(f.raw_sand_gfn, 1)],
    [label('sand_sphericity'), fmt(f.sand_sphericity, 2)],
  ];
  const proc: [string, string][] = ['coating_temp_C', 'mixing_capacity_kg', 'cooling_water_pct', 'total_liquid_pct', 'stca_mixing_time_s', 'stca_mixing_stages']
    .map(k => [label(k), fmt(f[k], k === 'stca_mixing_stages' ? 0 : 4)]);
  const List = ({ rows, sec }: { rows: [string, string][]; sec: Sec }) => (
    <div className="rounded-lg overflow-hidden border border-ink-200 dark:border-ink-700">
      <div className={clsx('px-3 py-1.5 font-bold text-sm', HEAD[sec])}>{SEC_NAME[sec]}</div>
      <table className="w-full text-sm"><tbody>{rows.map(([k, v]) => (
        <tr key={k} className={clsx('border-t border-ink-100 dark:border-ink-800', BODY[sec])}>
          <td className="px-3 py-1.5 text-ink-700 dark:text-ink-200">{k}</td><td className="px-3 py-1.5 text-right mono font-semibold">{v}</td></tr>))}</tbody></table>
    </div>);
  return (
    <div className="rounded-xl border-2 border-amber-300 dark:border-amber-700 p-4 bg-amber-50/40 dark:bg-amber-900/10">
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <span className="font-bold text-lg text-ink-900 dark:text-ink-50">{title}</span>
        <span className="mono font-semibold">{r.recipe_id}</span>
        {r.rank && <span className="chip bg-amber-400 text-amber-950 font-bold">Rank {r.rank}</span>}
        {showStatus && <StatusCell value={r.validation?.decision ?? r.decision}/>}
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 items-start"><List rows={comp} sec="A"/><List rows={proc} sec="B"/></div>
    </div>
  );
}
