import { Fragment, useEffect, useMemo, useState, type ReactNode } from 'react';
import clsx from 'clsx';
import { ArrowDownToLine, Loader2, RotateCcw } from 'lucide-react';
import { CardShell } from './common';
import { fmt } from './charts';
import { downloadCSV } from './exports';
import { CategoryBadge, PassBadge, ProtocolView, Reason, StandardsView, StatusCell } from './RecipeValidation';
import { VPE, apiErr } from '../api/client';
import { useToasts } from '../store/app';
import { label, nameOf, profileName, resinName, sandName, unitOf } from '../labels';
import { ABSTRACT, Example } from '../edition';

const COMP = ['resin_pct', 'hexa_pct_of_resin', 'additive_pct_of_resin', 'ca_stearate_pct'];
const PROC = ['coating_temp_C', 'mixing_capacity_kg', 'cooling_water_pct', 'total_liquid_pct', 'stca_mixing_time_s', 'stca_mixing_stages'];
const stdName = (s: any) => String(s.standard_id ?? '').startsWith(String(s.standard_body ?? '')) ? String(s.standard_id) : `${s.standard_body} ${s.standard_id}`;
const TONE = ['border-[#1E5F69]', 'border-[#7C513A]', 'border-[#5B497E]'];
const HEAD = ['bg-[#1E5F69]', 'bg-[#7C513A]', 'bg-[#5B497E]'];

/** The three best-ranked candidate recipes that Passed, completed with the next ranks if fewer than three Passed. */
export function topThree(cands: any[]): string[] {
  const byRank = [...cands].sort((a, b) => a.rank - b.rank);
  const pass = byRank.filter(c => c.validation?.pass), rest = byRank.filter(c => !c.validation?.pass);
  return [...pass, ...rest].slice(0, 3).map(c => c.recipe_id);
}

/**
 * Module 3: validation protocols of three material (candidate) recipes, side by side.
 * Each protocol is the Module 3 core protocol (3.1) and standard mapping (3.2) of one recipe.
 */
export default function ThreeProtocols({ sid, cands, onUse, selected }: {
  sid: string; cands: any; onUse: (id: string) => void; selected?: string;
}) {
  const { push } = useToasts();
  const all: any[] = cands.candidates;
  const [ids, setIds] = useState<string[]>(() => topThree(all));
  const [det, setDet] = useState<Record<string, any>>({});
  const [full, setFull] = useState(0);

  useEffect(() => {
    ids.filter(id => id && !det[id]).forEach(id =>
      VPE.m3detail(sid, id).then(d => setDet(x => ({ ...x, [id]: d }))).catch(e => push('error', apiErr(e).message)));
  }, [ids.join(','), sid]); // eslint-disable-line

  const rec = (id: string) => all.find(c => c.recipe_id === id);
  const picked = ids.map(id => ({ id, c: rec(id), d: det[id] }));
  const ready = picked.every(x => x.c && x.d);
  const targets: Record<string, number> = cands.targets ?? {};

  /* ---- comparison rows (attribute × protocol) ---- */
  const rows = useMemo(() => {
    if (!ready) return [];
    const out: { group: string; attr: string; cells: ReactNode[]; csv: unknown[] }[] = [];
    const add = (group: string, attr: string, f: (x: typeof picked[number], i: number) => [ReactNode, unknown]) => {
      const v = picked.map(f); out.push({ group, attr, cells: v.map(z => z[0]), csv: v.map(z => z[1]) });
    };
    add('Candidate recipe', 'Rank', x => [<b>{x.c.rank}</b>, x.c.rank]);
    add('Candidate recipe', 'Source profile', x => [profileName(x.c.source_profile), profileName(x.c.source_profile)]);
    add('Candidate recipe', 'Resin family / sand family', x => [`${resinName(x.c.resin_family)} / ${sandName(x.c.sand)}`, `${resinName(x.c.resin_family)} / ${sandName(x.c.sand)}`]);
    add('Validation result', 'Overall software check', x => [<StatusCell value={x.c.validation?.decision}/>, x.c.validation?.decision]);
    add('Validation result', '3.1 Protocol', x => [<PassBadge ok={!!x.d.protocol_passed} small/>, x.d.protocol_passed ? 'Passed' : 'Failed']);
    add('Validation result', '3.2 Standard mapping', x => [<PassBadge ok={!!x.d.mapping_passed} small/>, x.d.mapping_passed ? 'Passed' : 'Failed']);
    add('Validation result', 'Main reason', x => {
      const m = x.c.validation?.pass ? '' : String(x.c.validation?.row?.['Main reason'] ?? '');
      return [m ? <div className="flex flex-wrap gap-1 justify-center">{m.split(', ').map(k => <CategoryBadge key={k} c={k}/>)}</div> : <span className="text-ink-500">None — passed</span>, m || 'None'];
    });
    add('Validation result', 'Expert review / laboratory release', x => [<span className="inline-flex gap-1 flex-wrap justify-center"><StatusCell value={x.c.validation?.row?.['Expert review']}/><StatusCell value={x.c.validation?.row?.['Lab release']}/></span>,
      `${x.c.validation?.row?.['Expert review']} / ${x.c.validation?.row?.['Lab release']}`]);
    Object.keys(targets).forEach(t => add('Properties (desired vs predicted)', `${nameOf(t)}${unitOf(t) ? ` [${unitOf(t)}]` : ''} — desired ${fmt(targets[t], 3)}`, x => {
      const pr = Number(x.c.predicted?.[t]), dlt = Math.abs(pr - Number(targets[t]));
      return [<span className="mono">{fmt(pr, 3)} <span className="text-ink-500">(|Δ| {fmt(dlt, 3)})</span></span>, pr];
    }));
    if (!ABSTRACT) {
      COMP.forEach(k => add('Composition', label(k), x => [<span className="mono">{fmt(x.c.features?.[k], 4)}</span>, x.c.features?.[k]]));
      PROC.forEach(k => add('Process', label(k), x => [<span className="mono">{fmt(x.c.features?.[k], k === 'stca_mixing_stages' ? 0 : 3)}</span>, x.c.features?.[k]]));
    }
    add('Protocol', 'Resin-family protocol', x => [x.d.protocol.resin_family_protocol?.name ?? '—', x.d.protocol.resin_family_protocol?.name]);
    const mats = Array.from(new Set(picked.flatMap(x => (x.d.protocol.weighing_table ?? []).map((w: any) => w.material))));
    mats.forEach(m => add('Weighing table', `${m} [g]`, x => {
      const w = (x.d.protocol.weighing_table ?? []).find((q: any) => q.material === m);
      return [w ? (w.amount_g === null ? <span className="text-rose-600">not calculated</span> : <span className="mono">{fmt(w.amount_g, 3)}</span>) : '—', w?.amount_g ?? ''];
    }));
    if (!ABSTRACT) add('Protocol', 'Preparation steps', x => [String(x.d.protocol.preparation_steps?.length ?? 0), x.d.protocol.preparation_steps?.length]);
    const props = Array.from(new Set(picked.flatMap(x => (x.d.standards ?? []).map((s: any) => s.property_key))));
    props.forEach(k => add('Test standards', `Test method: ${nameOf(k)}`, x => {
      const s = (x.d.standards ?? []).find((q: any) => q.property_key === k);
      return [s ? <span className="mono font-semibold">{stdName(s)}</span> : '—', s ? stdName(s) : ''];
    }));
    add('Protocol', 'Issues found by the software check', x => {
      const n = x.d.protocol_issues.length + x.d.input_issues.length + x.d.method_issues.length + x.d.property_issues.length;
      return [<span className={clsx('mono font-semibold', n ? 'text-rose-600' : 'text-emerald-700')}>{n}</span>, n];
    });
    return out;
  }, [ready, ids.join(','), det]); // eslint-disable-line

  const csv = () => downloadCSV('Three_Validation_Protocols_Comparison.csv', rows.map(r => ({ Section: r.group, Item: r.attr,
    ...Object.fromEntries(ids.map((id, i) => [`Protocol ${i + 1} (${id})`, r.csv[i]])) })));

  const setOne = (i: number, id: string) => setIds(v => v.map((x, k) => (k === i ? id : x)));

  return (
    <div className="space-y-4">
      <CardShell title="Choice of the Three Material Recipes" info="Protocol 1, 2 and 3 are the validation protocols of three candidate (material) recipes. By default the three best-ranked recipes that Passed the software check are used.">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {ids.map((id, i) => (
            <div key={i}>
              <label className="label flex items-center gap-2"><span className={clsx('inline-block w-3 h-3 rounded-sm', HEAD[i])}/>Validation Protocol {i + 1} — Candidate Recipe</label>
              <select className="input" value={id} onChange={e => setOne(i, e.target.value)}>
                {[...all].sort((a, b) => a.rank - b.rank).map(c => (
                  <option key={c.recipe_id} value={c.recipe_id} disabled={ids.includes(c.recipe_id) && c.recipe_id !== id}>
                    Rank {c.rank} · {c.recipe_id} · {c.validation?.decision ?? '—'}</option>))}
              </select>
              <Example>{i === 0 ? 'the Rank 1 recipe that Passed' : i === 1 ? 'the next-ranked recipe that Passed' : 'a third recipe, e.g. one from another source profile'}</Example>
            </div>))}
        </div>
        <button className="btn-ghost btn-sm mt-3" onClick={() => setIds(topThree(all))}><RotateCcw size={14}/> Reset to the three best-ranked Passed recipes</button>
      </CardShell>

      {!ready ? <div className="flex items-center gap-2 text-sm text-ink-500"><Loader2 size={14} className="animate-spin"/> Building the three validation protocols…</div> : (<>
        <CardShell title="Side-by-Side Comparison of the Three Validation Protocols" onExportCSV={csv}
          info="One column per validation protocol. Compare the software check, the predicted properties, the weighing amounts and the test methods before choosing the recipe for the laboratory.">
          <div className="overflow-x-auto border border-ink-200 dark:border-ink-800 rounded-lg max-h-[620px] overflow-y-auto scroll-thin">
            <table className="min-w-full text-sm">
              <thead className="sticky top-0 z-10"><tr>
                <th className="px-3 py-2 text-left bg-ink-100 dark:bg-ink-800 min-w-[260px]">Item</th>
                {picked.map((x, i) => <th key={x.id} className={clsx('px-3 py-2 text-center text-white min-w-[220px]', HEAD[i])}>
                  Validation Protocol {i + 1}<div className="mono text-xs font-normal opacity-90">{x.id}</div></th>)}
              </tr></thead>
              <tbody>{rows.map((r, j) => (
                <Fragment key={j}>
                  {(j === 0 || rows[j - 1].group !== r.group) && <tr><td colSpan={4} className="px-3 py-1 bg-ink-50 dark:bg-ink-800/60 text-xs font-bold uppercase tracking-wide text-ink-600 dark:text-ink-300">{r.group}</td></tr>}
                  <tr className="border-t border-ink-100 dark:border-ink-800">
                    <td className="px-3 py-1.5 text-ink-700 dark:text-ink-200">{r.attr}</td>
                    {r.cells.map((c, i) => <td key={i} className="px-3 py-1.5 text-center">{c}</td>)}
                  </tr>
                </Fragment>))}</tbody>
            </table>
          </div>
        </CardShell>

        <div className="grid grid-cols-1 xl:grid-cols-3 gap-4 items-start">
          {picked.map((x, i) => {
            const p = x.d.protocol;
            const reasons = [...x.d.protocol_issues, ...x.d.input_issues, ...x.d.method_issues, ...x.d.property_issues];
            return (
              <div key={x.id} className={clsx('rounded-xl border-2 bg-white dark:bg-ink-900 overflow-hidden', TONE[i], selected === x.id && 'ring-4 ring-brand-200 dark:ring-brand-800')}>
                <div className={clsx('px-4 py-2 text-white', HEAD[i])}>
                  <div className="font-bold">Validation Protocol {i + 1}</div>
                  <div className="mono text-sm opacity-90">{x.id} · Rank {x.c.rank}</div>
                </div>
                <div className="p-4 space-y-3">
                  <div className="flex flex-wrap gap-1.5 items-center text-sm">
                    <PassBadge ok={!!x.c.validation?.pass}/>
                    <span className="chip-muted">3.1 {x.d.protocol_passed ? 'Passed' : 'Failed'}</span>
                    <span className="chip-muted">3.2 {x.d.mapping_passed ? 'Passed' : 'Failed'}</span>
                  </div>
                  <div className="text-sm"><b>{p.resin_family_protocol?.name ?? resinName(x.c.resin_family)}</b> · {sandName(x.c.sand)}</div>
                  {!ABSTRACT && p.resin_family_protocol?.curing && <div className="text-xs text-ink-600 dark:text-ink-300"><b>Curing:</b> {p.resin_family_protocol.curing}</div>}
                  <div>
                    <div className="text-xs font-semibold uppercase tracking-wide text-ink-500 mb-1">Weighing ({fmt((p.batch_sand_kg ?? 1) * 1000, 0)} g dry sand)</div>
                    <table className="w-full text-sm"><tbody>{(p.weighing_table ?? []).map((w: any) => (
                      <tr key={w.material} className="border-t border-ink-100 dark:border-ink-800"><td className="py-1">{w.material}</td>
                        <td className="py-1 text-right mono font-semibold">{w.amount_g === null ? <span className="text-rose-600">not calculated</span> : `${fmt(w.amount_g, 3)} g`}</td></tr>))}</tbody></table>
                  </div>
                  <div>
                    <div className="text-xs font-semibold uppercase tracking-wide text-ink-500 mb-1">Requested tests and test methods</div>
                    <table className="w-full text-sm"><tbody>{(p.requested_tests ?? []).map((t: any) => {
                      const s = (x.d.standards ?? []).find((q: any) => q.property_key === t.property_key);
                      return (<tr key={t.property_key} className="border-t border-ink-100 dark:border-ink-800 align-top">
                        <td className="py-1">{t.name}<div className="text-[11px] text-ink-500">target {fmt(t.target, 3)} · predicted {fmt(x.c.predicted?.[t.property_key], 3)}</div></td>
                        <td className="py-1 text-right mono text-xs font-semibold whitespace-nowrap">{s ? stdName(s) : '—'}</td></tr>);
                    })}</tbody></table>
                  </div>
                  {reasons.length > 0 && (
                    <div className="rounded-lg border border-rose-200 dark:border-rose-800 p-2 space-y-1 text-xs">
                      <div className="font-semibold text-rose-800 dark:text-rose-200">Reasons</div>
                      {reasons.slice(0, ABSTRACT ? 3 : 99).map((r: any, k: number) => <Reason key={k} r={r}/>)}
                      {ABSTRACT && reasons.length > 3 && <div className="text-ink-500">+ {reasons.length - 3} more (see Overview)</div>}
                    </div>)}
                  {!ABSTRACT && (
                    <details className="text-sm">
                      <summary className="cursor-pointer text-brand-700 dark:text-brand-300">Preparation steps ({p.preparation_steps?.length ?? 0})</summary>
                      <ol className="list-decimal ml-5 mt-1 space-y-1 text-xs text-ink-700 dark:text-ink-300">
                        {(p.preparation_steps ?? []).map((s: any) => <li key={s.step}><b>{s.stage}:</b> {s.instruction}</li>)}</ol>
                    </details>)}
                  <button className={clsx('btn-sm w-full justify-center', selected === x.id ? 'btn-secondary' : 'btn-primary')} onClick={() => onUse(x.id)} disabled={selected === x.id}>
                    <ArrowDownToLine size={14}/>{selected === x.id ? 'This is the Selected Candidate Recipe' : (ABSTRACT ? 'Use this recipe (writes its protocol)' : 'Use as Selected Candidate Recipe')}</button>
                </div>
              </div>);
          })}
        </div>

        {!ABSTRACT && (
          <CardShell title="Full Protocol and Test Standards of One Recipe" defaultOpen={false}
            info="The complete Module 3 protocol (3.1) and standard mapping (3.2) of Protocol 1, 2 or 3.">
            <div className="inline-flex rounded-lg border border-ink-200 dark:border-ink-700 p-0.5 mb-3">
              {picked.map((x, i) => <button key={x.id} onClick={() => setFull(i)} className={clsx('px-3 py-1 text-sm rounded-md', full === i ? clsx(HEAD[i], 'text-white') : 'text-ink-500')}>
                Validation Protocol {i + 1} · {x.id}</button>)}
            </div>
            <div className="space-y-6">
              <ProtocolView d={picked[full].d}/>
              <div className="font-semibold">Test standards</div>
              <StandardsView d={picked[full].d}/>
            </div>
          </CardShell>)}
      </>)}
    </div>
  );
}
