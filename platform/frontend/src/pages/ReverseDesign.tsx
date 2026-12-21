import { SITEMAP_2 } from '../components/sitemaps';
import { useEffect, useMemo, useRef, useState } from 'react';
import clsx from 'clsx';
import {
  Bar, BarChart, CartesianGrid, Cell, ComposedChart, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer,
  Scatter, ScatterChart, Tooltip as RTooltip, XAxis, YAxis, ZAxis,
} from 'recharts';
import {
  Beaker, Brain, Download, Factory, FileArchive, FileSpreadsheet, FlaskConical, Gauge, Loader2, Play, Sparkles,
  Target as TargetIcon,
} from 'lucide-react';
import { Callout, CardShell, InfoTip, ModuleSection, PageBanner, PageFooter, StatCard, StepCard, StepMap } from '../components/common';
import { AllCandidatesTable, RecommendedRecipeCard } from '../components/CandidateTable';
import { Legend, SimpleTable, axisProps, fmt, usePalette, WrapTick, CHART_H } from '../components/charts';
import { downloadCSV, downloadUrl } from '../components/exports';
import { Design, apiErr } from '../api/client';
import { useActivity, useSession, useTabs, useToasts } from '../store/app';
import {
  FIELDS, MODEL_HELP, PROFILE_HELP, TARGETS, helpOf, label, modelName, nameOf, profileName, resinName, sandName,
  shortOf, unitOf, xTitle, yTitle,
} from '../labels';
import { ABSTRACT, Detail, Example, ofMaterial } from '../edition';

const PROFILES = ['Factory', 'Literature_A', 'Literature_B', 'Literature_C'];
const FORM_FIELDS = ['resin_pct', 'hexa_pct_of_resin', 'organic_content_pct', 'additive_pct_of_resin', 'ca_stearate_pct'];
const PROC_FIELDS = ['coating_temp_C', 'mixing_capacity_kg', 'cooling_water_pct', 'total_liquid_pct', 'stca_mixing_time_s', 'stca_mixing_stages'];

function useProfileColor() {
  const p = usePalette();
  return (pr: string) => ({ Factory: p.s1, Literature_A: p.s2, Literature_B: p.s3, Literature_C: p.s4 } as Record<string, string>)[pr] ?? p.muted;
}

function Badge({ ok, children }: { ok: boolean; children: React.ReactNode }) {
  return <span className={clsx('inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold',
    ok ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200'
       : 'bg-rose-100 text-rose-800 dark:bg-rose-900/40 dark:text-rose-200')}>{children}</span>;
}

/* ---------- Step 1: model selection ------------------------------------------------ */
function ModelSelect({ setup, model, setModel, sid }: { setup: any; model: string; setModel: (m: string) => void; sid: string }) {
  const p = usePalette();
  const [diag, setDiag] = useState<any>(null);
  const [dt, setDt] = useState<string>('bending_strength_MPa');
  const [show, setShow] = useState(false);
  useEffect(() => { if (show) { setDiag(null); Design.diagnostics(sid, model).then(setDiag).catch(() => {}); } }, [show, model, sid]);
  const colors = [p.s1, p.s2, p.s3, p.s4];
  const chart = TARGETS.map(t => ({ t: nameOf(t), ...Object.fromEntries(setup.models.map((m: any) => [m.model, m.cv[t]?.r2])) }));
  const parity = (diag?.parity?.[dt] ?? []).filter((r: any) => r.actual !== null && r.actual !== undefined);
  const ranking = [...setup.models.map((m: any) => ({ name: modelName(m.model), own: true, avg: m.avg_cv_r2, cv: m.cv })),
    ...(setup.others ?? []).map((m: any) => ({ name: m.model, own: false, avg: m.avg_cv_r2, cv: m.cv }))].sort((a, b) => b.avg - a.avg);
  const lo = parity.length ? Math.min(...parity.map((r: any) => Math.min(r.actual, r.predicted))) : 0;
  const hi = parity.length ? Math.max(...parity.map((r: any) => Math.max(r.actual, r.predicted))) : 1;
  const pc = useProfileColor();
  return (
    <div className="space-y-4">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="text-ink-500 text-xs border-b border-ink-200 dark:border-ink-700">
            <th className="text-left py-2 px-2">Model</th>
            {TARGETS.map(t => <th key={t} className="text-right py-2 px-2">Cross-validated Coefficient of Determination (R²): {nameOf(t)}</th>)}
            <th className="text-right py-2 px-2">Average cross-validated R²</th><th className="text-right py-2 px-2">Average test R²</th><th className="py-2 px-2 text-left">Status</th>
          </tr></thead>
          <tbody>
            {setup.models.map((m: any) => (
              <tr key={m.model} onClick={() => setModel(m.model)}
                  className={clsx('border-b border-ink-100 dark:border-ink-800 cursor-pointer',
                    model === m.model ? 'bg-brand-50 dark:bg-brand-900/30' : 'hover:bg-ink-50 dark:hover:bg-ink-800/40')}>
                <td className="py-2 px-2">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input type="radio" checked={model === m.model} onChange={() => setModel(m.model)}/>
                    <span className="font-semibold">{modelName(m.model)}</span><InfoTip text={MODEL_HELP[m.model]} size={14}/>
                    {setup.best === m.model && <span className="chip-brand">recommended</span>}
                  </label>
                </td>
                {TARGETS.map(t => <td key={t} className="text-right mono px-2">{fmt(m.cv[t]?.r2, 3)}</td>)}
                <td className="text-right mono font-semibold px-2">{fmt(m.avg_cv_r2, 3)}</td><td className="text-right mono px-2">{fmt(m.avg_test_r2, 3)}</td>
                <td className="px-2 whitespace-nowrap">{m.qualifies ? <Badge ok>test R² ≥ {setup.r2_min}</Badge> : <Badge ok={false}>test R² below {setup.r2_min}</Badge>}</td>
              </tr>))}
          </tbody>
        </table>
      </div>
      <Example>click the row <b>{modelName(setup.best ?? 'Hybrid')}</b> (marked “recommended”) to use the model pair with the highest cross-validated accuracy.</Example>
      <Callout tone="info" title={`Only the ${modelName(model)} runs`}>
        The Reverse network of the {modelName(model)} proposes the starting recipe, and its Forward model predicts the properties
        at every optimizer step. The other models are not loaded. The recommended model has the highest average R² in ten repeats
        of five-fold cross-validation over all 391 formulations.
      </Callout>
      <CardShell title="Comparison with Other Methods" info="Ten repeats of five-fold cross-validation on the same folds; only known property values are scored. RMSE = Root Mean Square Error, MAE = Mean Absolute Error."
        onExportCSV={() => downloadCSV('model_comparison.csv', ranking.map(r => ({ Model: r.name, 'Average R2': r.avg, ...Object.fromEntries(TARGETS.flatMap(t => [[`R2 ${nameOf(t)}`, r.cv[t].r2], [`RMSE ${label(t)}`, r.cv[t].rmse], [`MAE ${label(t)}`, r.cv[t].mae]])) })))}>
        <div className="overflow-x-auto"><table className="w-full text-sm">
          <thead>
            <tr className="text-ink-500 text-xs"><th/><th/>{TARGETS.map(t => <th key={t} colSpan={3} className="text-center px-2 pt-1">{label(t)}</th>)}</tr>
            <tr className="text-ink-500 text-xs border-b border-ink-200 dark:border-ink-700"><th className="text-left py-2 px-2">Method</th><th className="text-right px-2">Average R²</th>
              {TARGETS.flatMap(t => ['R²', 'RMSE', 'MAE'].map(x => <th key={t + x} className="text-right px-2">{x}</th>))}</tr>
          </thead>
          <tbody>{ranking.map((r, i) => (
            <tr key={r.name} className={clsx('border-b border-ink-100 dark:border-ink-800', i === 0 && 'bg-emerald-50/70 dark:bg-emerald-900/20 font-semibold')}>
              <td className="py-1.5 px-2">{r.name}</td><td className="text-right mono px-2">{fmt(r.avg, 3)}</td>
              {TARGETS.flatMap(t => [fmt(r.cv[t].r2, 3), fmt(r.cv[t].rmse, t === 'afs_fn' ? 2 : 3), fmt(r.cv[t].mae, t === 'afs_fn' ? 2 : 3)].map((v, k) => <td key={t + k} className="text-right mono px-2">{v}</td>))}
            </tr>))}</tbody>
        </table></div>
      </CardShell>
      <Detail><div className="auto-grid">
        <CardShell title="Cross-Validated Accuracy of the Four Forward Models" enlargeable
          info="Coefficient of Determination (R²) in ten repeats of five-fold cross-validation. 1.0 = perfect prediction.">
          <Legend items={setup.models.map((m: any, i: number) => ({ label: modelName(m.model), color: colors[i], shape: 'square' as const }))}/>
          <ResponsiveContainer width="100%" height={CHART_H}>
            <BarChart data={chart} margin={{ top: 10, right: 10, left: 10, bottom: 34 }}>
              <CartesianGrid stroke={p.grid} vertical={false}/>
              <XAxis dataKey="t" {...axisProps(p)} interval={0} height={58} tick={<WrapTick fill={p.axis} width={20}/>} label={xTitle('Property (dashed red line = minimum R² 0.88)', p.axis, -26)}/>
              <YAxis domain={[0.75, 1]} {...axisProps(p)} tickFormatter={v => v.toFixed(2)} label={yTitle('Coefficient of Determination (R²)', p.axis, -4)}/>
              <ReferenceLine y={setup.r2_min} stroke={p.bad} strokeDasharray="4 3"/>
              <RTooltip formatter={(v: number) => fmt(v, 4)}/>
              {setup.models.map((m: any, i: number) => <Bar key={m.model} dataKey={m.model} name={modelName(m.model)} fill={colors[i]} radius={[4, 4, 0, 0]}/>)}
            </BarChart>
          </ResponsiveContainer>
        </CardShell>
        <CardShell title={`${modelName(model)}: Measured vs Predicted Properties (test set)`} enlargeable
          info="Each point is one held-out test formulation. Points on the diagonal are perfect predictions.">
          {!show ? <button className="btn-secondary btn-sm" onClick={() => setShow(true)}>Show test-set predictions</button> : !diag ?
            <div className="text-sm text-ink-500 flex items-center gap-2"><Loader2 size={14} className="animate-spin"/> loading…</div> : (
            <>
              <div className="flex flex-wrap gap-1 mb-2">{TARGETS.map(t => (
                <button key={t} onClick={() => setDt(t)} className={clsx('btn-sm btn', dt === t ? 'bg-brand-600 text-white' : 'btn-ghost')}>{nameOf(t)}</button>))}</div>
              <Legend items={[...PROFILES.map(pr => ({ label: `Dot: test formulation from ${profileName(pr)}`, color: pc(pr) })), { label: 'Dashed line: perfect prediction (predicted = measured)', color: p.axis, shape: 'line' as const }]}/>
              <ResponsiveContainer width="100%" height={CHART_H}>
                <ScatterChart margin={{ top: 10, right: 10, left: 14, bottom: 30 }}>
                  <CartesianGrid stroke={p.grid}/>
                  <XAxis type="number" dataKey="actual" domain={[lo, hi]} {...axisProps(p)} tickFormatter={v => fmt(v, 1)} label={xTitle(`Measured ${label(dt)}`, p.axis, -18)}/>
                  <YAxis type="number" dataKey="predicted" domain={[lo, hi]} {...axisProps(p)} tickFormatter={v => fmt(v, 1)} label={yTitle(`Predicted ${label(dt)}`, p.axis, -6)}/>
                  <ReferenceLine segment={[{ x: lo, y: lo }, { x: hi, y: hi }]} stroke={p.axis} strokeDasharray="4 3"/>
                  <RTooltip formatter={(v: number) => fmt(v, 3)}/>
                  {PROFILES.map(pr => <Scatter key={pr} name={profileName(pr)} data={parity.filter((r: any) => r.profile === pr)} fill={pc(pr)} fillOpacity={0.75}/>)}
                </ScatterChart>
              </ResponsiveContainer>
              <div className="text-xs text-ink-600 dark:text-ink-300 mt-1">How to read: each dot is one of the {parity.length} held-out test formulations with a known value; its colour shows the source profile. A dot on the dashed line was predicted exactly; the further from the line, the larger the prediction error.</div>
            </>)}
        </CardShell>
      </div></Detail>
    </div>
  );
}

/* ---------- small chart helpers ----------------------------------------------------- */
function FieldBars({ rows, field, title, filledKey, color, unitOverride, digits = 2 }: {
  rows: any[]; field: string; title?: string; filledKey?: string; color: string; unitOverride?: string; digits?: number;
}) {
  const p = usePalette();
  const data = rows.map(r => ({ id: r.recipe_id.replace(/^[A-Z]+_LBFGSB_/, '#'), full: r.recipe_id, v: r.features[field],
    filled: filledKey ? r.filled_fields.includes(field) : false }));
  return (
    <div className="rounded-lg border border-ink-200 dark:border-ink-700 p-2">
      <div className="text-xs font-semibold text-ink-800 dark:text-ink-100 mb-1 flex items-center gap-1">
        {title ?? nameOf(field)}{helpOf(field) && <InfoTip text={helpOf(field)!} size={14}/>}
      </div>
      <ResponsiveContainer width="100%" height={CHART_H}>
        <BarChart data={data} margin={{ top: 6, right: 6, left: 6, bottom: 22 }}>
          <CartesianGrid stroke={p.grid} vertical={false}/>
          <XAxis dataKey="id" {...axisProps(p)} tick={{ fill: p.axis, fontSize: 9 }} interval={0} angle={data.length > 12 ? -60 : 0} textAnchor={data.length > 12 ? 'end' : 'middle'} height={data.length > 12 ? 34 : 20}
                 label={xTitle('Candidate recipe number', p.axis, data.length > 12 ? -22 : -12)}/>
          <YAxis {...axisProps(p)} tickFormatter={v => fmt(v, digits)} width={48} label={yTitle(`Value [${unitOverride ?? unitOf(field) ?? ''}]`, p.axis, 0)}/>
          <RTooltip formatter={(v: number, _n, it: any) => [`${fmt(v, 4)} ${unitOverride ?? unitOf(field)}${it?.payload?.filled ? ' (filled-in encoding, not measured)' : ''}`, nameOf(field)]}
                    labelFormatter={(_l, pl: any) => pl?.[0]?.payload?.full ?? ''}/>
          <Bar dataKey="v" radius={[3, 3, 0, 0]}>
            {data.map((d, i) => <Cell key={i} fill={d.filled ? p.muted : color} fillOpacity={d.filled ? 0.45 : 0.9}/>)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/* ---------- Section A: formulation --------------------------------------------------- */
function Formulation({ rows, sandKg, setSandKg }: { rows: any[]; sandKg: number; setSandKg: (v: number) => void }) {
  const p = usePalette();
  const [kgText, setKgText] = useState(String(sandKg));
  const kgErr = !(Number(kgText) >= 1 && Number(kgText) <= 100000);
  const table = rows.map(r => {
    const f = r.features, resinKg = sandKg * f.resin_pct / 100;
    return {
      'Rank': r.rank, 'Candidate Recipe ID': r.recipe_id, 'Source Profile': profileName(r.source_profile), 'Sand Family': sandName(r.sand),
      'Sand Batch [kg]': sandKg, 'Resin Family': resinName(r.resin_family),
      [label('resin_pct')]: f.resin_pct, 'Resin [kg]': resinKg,
      [label('hexa_pct_of_resin')]: f.hexa_pct_of_resin, 'Hexamine Curing Agent (Hexa) [kg]': resinKg * f.hexa_pct_of_resin / 100,
      [label('organic_content_pct')]: f.organic_content_pct,
      [label('additive_pct_of_resin')]: f.additive_pct_of_resin, 'Additive [kg]': resinKg * f.additive_pct_of_resin / 100,
      [label('ca_stearate_pct')]: f.ca_stearate_pct,
    };
  });
  const kg = rows.map(r => {
    const f = r.features, resinKg = sandKg * f.resin_pct / 100;
    return { id: r.recipe_id.replace(/^[A-Z]+_LBFGSB_/, '#'), full: r.recipe_id, resin: resinKg,
             hexa: resinKg * f.hexa_pct_of_resin / 100, additive: resinKg * f.additive_pct_of_resin / 100 };
  });
  const fam = Object.entries(rows.reduce((a: any, r) => { const k = `${resinName(r.resin_family)} + ${sandName(r.sand)}`; a[k] = (a[k] ?? 0) + 1; return a; }, {}))
    .map(([k, v]) => ({ k, v: v as number }));
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <label className="label">Sand batch for the quantities [kg]</label>
          <input className={clsx('input mono !w-40', kgErr && 'input-invalid')} value={kgText} inputMode="decimal"
                 placeholder="e.g. 100" onChange={e => { setKgText(e.target.value); const v = Number(e.target.value); if (v >= 1 && v <= 100000) setSandKg(v); }}/>
          {kgErr ? <div className="text-xs text-rose-600 mt-1">Enter a sand mass between 1 and 100,000 kg.</div>
            : <Example>100 (kg) for a production batch, or 1 for a 1 kg laboratory batch.</Example>}
        </div>
        <div className="text-xs text-ink-500 max-w-xl pb-2">Resin [kg] = Sand batch × Resin % / 100; Hexamine [kg] and Additive [kg] are percentages of the resin mass.
          Organic Content = Resin × (1 + Hexa / 100).</div>
      </div>
      <CardShell title="Composition Values and Quantities of Each Candidate Recipe (table)" enlargeable defaultOpen={false} onExportCSV={() => downloadCSV('A_Composition.csv', table)}
        info="Composition of each candidate recipe, with the masses to weigh for the chosen sand batch. The same columns are in the All Recommended Candidate Recipes table above.">
        <SimpleTable rows={table} maxHeight="380px" digits={4}/>
      </CardShell>
      <div className="auto-grid">
        <CardShell title={`Binder Masses for a ${fmt(sandKg, 0)} kg Sand Batch`} enlargeable
          info="Stacked masses of resin, hexamine and additive per recipe for the sand batch entered above.">
          <Legend items={[{ label: 'Resin', color: p.s1, shape: 'square' }, { label: 'Hexamine (Hexa)', color: p.s2, shape: 'square' }, { label: 'Additive', color: p.s3, shape: 'square' }]}/>
          <ResponsiveContainer width="100%" height={CHART_H}>
            <BarChart data={kg} margin={{ top: 10, right: 10, left: 14, bottom: 34 }}>
              <CartesianGrid stroke={p.grid} vertical={false}/>
              <XAxis dataKey="id" {...axisProps(p)} interval={0} angle={-60} textAnchor="end" height={44} tick={{ fill: p.axis, fontSize: 9 }} label={xTitle('Candidate recipe number', p.axis, -26)}/>
              <YAxis {...axisProps(p)} tickFormatter={v => fmt(v, 2)} label={yTitle('Mass to weigh [kg]', p.axis, -6)}/>
              <RTooltip formatter={(v: number, n: string) => [`${fmt(v, 4)} kg`, n]} labelFormatter={(_l, pl: any) => pl?.[0]?.payload?.full ?? ''}/>
              <Bar dataKey="resin" name="Resin" stackId="a" fill={p.s1}/>
              <Bar dataKey="hexa" name="Hexamine (Hexa)" stackId="a" fill={p.s2}/>
              <Bar dataKey="additive" name="Additive" stackId="a" fill={p.s3} radius={[3, 3, 0, 0]}/>
            </BarChart>
          </ResponsiveContainer>
        </CardShell>
        <CardShell title="Material Families of the Recommended Candidate Recipes" enlargeable info="How many candidate recipes use each resin family + sand family combination.">
          <ResponsiveContainer width="100%" height={CHART_H}>
            <BarChart data={fam} layout="vertical" margin={{ top: 10, right: 20, left: 10, bottom: 26 }}>
              <CartesianGrid stroke={p.grid} horizontal={false}/>
              <XAxis type="number" allowDecimals={false} {...axisProps(p)} label={xTitle('Number of candidate recipes', p.axis, -14)}/>
              <YAxis type="category" dataKey="k" width={250} {...axisProps(p)} tick={{ fill: p.axis, fontSize: 12 }} label={yTitle('Resin family + sand family', p.axis, -8)}/>
              <RTooltip/>
              <Bar dataKey="v" name="Candidate recipes" fill={p.s1} radius={[0, 4, 4, 0]}/>
            </BarChart>
          </ResponsiveContainer>
        </CardShell>
      </div>
      <CardShell title="Composition Values of Each Candidate Recipe (one plot per ingredient)">
      <div className="auto-grid keep-width">
        {FORM_FIELDS.map((f, i) => <FieldBars key={f} rows={rows} field={f} filledKey="x" color={[p.s1, p.s2, p.s3, p.s4, p.s1][i]} digits={2}/>)}
      </div>
      <div className="text-[11px] text-ink-500 mt-2">Grey bars = filled-in source encoding (the source did not record this value); it is not a measurement and the laboratory decides the real setting.</div>
      </CardShell>
    </div>
  );
}

/* ---------- Section B: process ------------------------------------------------------- */
function Process({ rows }: { rows: any[] }) {
  const p = usePalette();
  const table = rows.map(r => ({
    'Rank': r.rank, 'Candidate Recipe ID': r.recipe_id, 'Source Profile': profileName(r.source_profile),
    ...Object.fromEntries(PROC_FIELDS.map(f => [label(f), r.features[f]])),
    'Filled-in (not recorded) values': r.filled_fields.length ? r.filled_fields.map((f: string) => nameOf(f)).join(', ') : 'none',
  }));
  const liq = rows.map(r => ({ id: r.recipe_id.replace(/^[A-Z]+_LBFGSB_/, '#'), full: r.recipe_id,
    cool: r.features.cooling_water_pct, other: Math.max(0, r.features.total_liquid_pct - r.features.cooling_water_pct) }));
  return (
    <div className="space-y-4">
      <CardShell title="Process Settings of Each Candidate Recipe (table)" enlargeable defaultOpen={false} onExportCSV={() => downloadCSV('B_Process.csv', table)}
        info="Process settings of each candidate recipe. Values the source did not record are stored filled-in encodings (listed in the last column).">
        <SimpleTable rows={table} maxHeight="380px" digits={4}/>
      </CardShell>
      <CardShell title="Process Settings of Each Candidate Recipe (one plot per setting)">
      <div className="auto-grid keep-width">
        {PROC_FIELDS.filter(f => f !== 'total_liquid_pct' && f !== 'cooling_water_pct').map((f, i) =>
          <FieldBars key={f} rows={rows} field={f} filledKey="x" color={[p.s1, p.s2, p.s3, p.s4][i]} digits={f === 'mixing_capacity_kg' ? 0 : 2}/>)}
        <div className="rounded-lg border border-ink-200 dark:border-ink-700 p-2">
          <div className="text-xs font-semibold text-ink-800 dark:text-ink-100 mb-1">Liquid balance: Cooling Water + other liquid = Total Liquid</div>
          <ResponsiveContainer width="100%" height={CHART_H}>
            <BarChart data={liq} margin={{ top: 6, right: 6, left: 6, bottom: 22 }}>
              <CartesianGrid stroke={p.grid} vertical={false}/>
              <XAxis dataKey="id" {...axisProps(p)} tick={{ fill: p.axis, fontSize: 9 }} interval={rows.length > 12 ? 1 : 0} label={xTitle('Candidate recipe number', p.axis, -12)}/>
              <YAxis {...axisProps(p)} tickFormatter={v => fmt(v, 2)} width={48} label={yTitle('[%]', p.axis, 0)}/>
              <RTooltip formatter={(v: number, n: string) => [`${fmt(v, 4)} %`, n]} labelFormatter={(_l, pl: any) => pl?.[0]?.payload?.full ?? ''}/>
              <Bar dataKey="cool" name="Cooling Water" stackId="l" fill={p.s1}/>
              <Bar dataKey="other" name="Other liquid (Total − Cooling)" stackId="l" fill={p.s3} radius={[3, 3, 0, 0]}/>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
      <div className="text-[11px] text-ink-500 mt-2">Grey bars = filled-in source encoding (not recorded by the source, not a measurement).</div>
      </CardShell>
    </div>
  );
}

/* ---------- Section C: properties ---------------------------------------------------- */
function Diagnostics({ d }: { d: any }) {
  const p = usePalette();
  const pc = useProfileColor();
  const att = d.attempts.filter((a: any) => a.accepted && a.final_target_loss > 0);
  const prof = d.profiles.map((r: any) => ({ k: profileName(r.source_profile), pool: r.candidate_pool_count,
    qual: r.quality_qualified_candidates, sel: r.selected_l_bfgs_b_count, starts: r.starts_run }));
  const rej = Object.entries(d.rejections ?? {}).map(([k, v]) => ({ reason: k.replace(/_/g, ' '), count: v }));
  const best = [...d.recipes].sort((a: any, b: any) => a.rank - b.rank)[0];
  const KEYS = ['resin_pct', 'hexa_pct_of_resin', 'organic_content_pct', 'additive_pct_of_resin', 'ca_stearate_pct',
    'coating_temp_C', 'mixing_capacity_kg', 'cooling_water_pct', 'total_liquid_pct', 'stca_mixing_time_s', 'stca_mixing_stages'];
  const span = KEYS.map(k => {
    const v = d.recipes.map((r: any) => Number(r.features[k])).sort((a: number, b: number) => a - b);
    return { k, sec: KEYS.indexOf(k) < 5 ? 'Composition' : 'Process', best: Number(best.features[k]), min: v[0], max: v[v.length - 1], med: v[Math.floor(v.length / 2)] };
  });
  return (
    <div className="space-y-4">
      <CardShell title={`Rank 1 Candidate Recipe ${best.recipe_id}: Composition and Process within the Range of All Candidate Recipes`}
        info="For each composition value and process setting: the value of the Rank 1 candidate recipe (marker) on the range from the smallest to the largest value of all recommended candidate recipes."
        onExportCSV={() => downloadCSV('Best_Recommended_Composition_and_Process.csv', span.map(r => ({ Section: r.sec, Field: label(r.k), 'Rank 1 value': r.best, Minimum: r.min, Median: r.med, Maximum: r.max })))}>
        <table className="w-full text-sm">
          <thead><tr className="text-ink-500 text-left"><th className="py-1">Section</th><th>Field</th><th className="text-right">Rank 1 value</th><th className="text-right">Minimum</th><th className="text-right">Median</th><th className="text-right">Maximum</th><th className="w-1/4 pl-4">Position of the Rank 1 value</th></tr></thead>
          <tbody>{span.map(r => {
            const pos = r.max > r.min ? (r.best - r.min) / (r.max - r.min) : 0.5;
            return (
              <tr key={r.k} className="border-t border-ink-100 dark:border-ink-800">
                <td className="py-1.5"><span className={clsx('chip text-white', r.sec === 'Composition' ? 'bg-[#1E5F69]' : 'bg-[#7C513A]')}>{r.sec}</span></td>
                <td>{label(r.k)}</td><td className="text-right mono font-semibold">{fmt(r.best, 4)}</td>
                <td className="text-right mono">{fmt(r.min, 4)}</td><td className="text-right mono">{fmt(r.med, 4)}</td><td className="text-right mono">{fmt(r.max, 4)}</td>
                <td className="pl-4"><div className="relative h-2 rounded bg-ink-100 dark:bg-ink-800"><div className="absolute -top-1 w-3 h-4 rounded-sm bg-amber-500" style={{ left: `calc(${pos * 100}% - 6px)` }}/></div></td>
              </tr>);
          })}</tbody>
        </table>
      </CardShell>
      <Detail>
      <div className="text-sm font-semibold text-ink-700 dark:text-ink-200 pt-2">How the optimizer found the candidate recipes</div>
      <div className="auto-grid">
        <CardShell title="Search Effort per Source Profile" enlargeable
          info="Every request searches all four source profiles. Pool = distinct training-supported recipes; Qualified = every property within 1.0 SD, predicted inside the training range, optimizer converged; Selected = chosen source-balanced.">
          <Legend items={[{ label: 'Distinct candidates', color: p.s1, shape: 'square' }, { label: 'Quality-qualified', color: p.s3, shape: 'square' }, { label: 'Selected', color: p.s2, shape: 'square' }]}/>
          <ResponsiveContainer width="100%" height={CHART_H}>
            <BarChart data={prof} margin={{ top: 10, right: 10, left: 14, bottom: 26 }}>
              <CartesianGrid stroke={p.grid} vertical={false}/>
              <XAxis dataKey="k" {...axisProps(p)} label={xTitle('Source profile', p.axis, -16)}/>
              <YAxis allowDecimals={false} {...axisProps(p)} label={yTitle('Number of candidate recipes', p.axis, -4)}/>
              <RTooltip/>
              <Bar dataKey="pool" name="Distinct candidates" fill={p.s1} radius={[3, 3, 0, 0]}/>
              <Bar dataKey="qual" name="Quality-qualified" fill={p.s3} radius={[3, 3, 0, 0]}/>
              <Bar dataKey="sel" name="Selected" fill={p.s2} radius={[3, 3, 0, 0]}/>
            </BarChart>
          </ResponsiveContainer>
        </CardShell>
        <CardShell title="Multi-Start Optimizer: Objective Before and After Optimization" enlargeable
          info="Each point is one accepted optimizer start. Objective = Σ ((prediction − target) / training SD)². Lower is better (logarithmic axis).">
          <Legend items={PROFILES.map(pr => ({ label: `Dot: optimizer start of ${profileName(pr)}`, color: pc(pr) }))}/>
          <ResponsiveContainer width="100%" height={CHART_H}>
            <ScatterChart margin={{ top: 10, right: 10, left: 16, bottom: 26 }}>
              <CartesianGrid stroke={p.grid}/>
              <XAxis type="number" dataKey="start_number" {...axisProps(p)} label={xTitle('Optimizer start number', p.axis, -16)}/>
              <YAxis type="number" dataKey="final_target_loss" scale="log" domain={['auto', 'auto']} allowDataOverflow {...axisProps(p)}
                     tickFormatter={v => Number(v).toExponential(0)} label={yTitle('Final objective (log scale)', p.axis, -8)}/>
              <RTooltip formatter={(v: number) => Number(v).toExponential(3)}/>
              {PROFILES.map(pr => <Scatter key={pr} data={att.filter((a: any) => a.source_profile === pr)} fill={pc(pr)} fillOpacity={0.6}/>)}
            </ScatterChart>
          </ResponsiveContainer>
        </CardShell>
      </div>
      <div className="auto-grid">
        <CardShell title="Search Summary per Source Profile (table)" onExportCSV={() => downloadCSV('Profile_Search_Summary.csv', d.profiles)}>
          <SimpleTable rows={prof.map((r: any) => ({ 'Source profile': r.k, 'Optimizer starts': r.starts, 'Distinct candidates': r.pool,
            'Quality-qualified': r.qual, 'Selected': r.sel }))} maxHeight="220px"/>
        </CardShell>
        <CardShell title="Reasons Why Optimizer Starts Were Not Kept" onExportCSV={() => downloadCSV('Rejection_counts.csv', rej as any)}>
          <SimpleTable rows={rej as any} maxHeight="220px"/>
        </CardShell>
      </div>
      </Detail>
    </div>
  );
}

/* ---------- Results ------------------------------------------------------------------ */
function Results({ d, sid }: { d: any; sid: string }) {
  const [set, setSet] = useState<'all' | 'pareto'>('all');
  const [sec, setSec] = useState<'formulation' | 'process' | 'diagnostics'>(ABSTRACT ? 'diagnostics' : 'formulation');
  const [sandKg, setSandKg] = useState<number>(d.sand_batch_kg ?? 100);
  const rows = set === 'all' ? d.recipes : d.recipes.filter((r: any) => r.pareto_selected);
  const best = [...d.recipes].sort((a: any, b: any) => a.rank - b.rank)[0];
  const SECS = [
    { k: 'formulation', t: '2.4.1 Composition Plots', i: <Beaker size={15}/> },
    { k: 'process', t: '2.4.2 Process Plots', i: <Factory size={15}/> },
    { k: 'diagnostics', t: '2.4.3 Best Recommended Optimal Composition and Process', i: <Gauge size={15}/> },
  ] as const;
  const exportUrls = { xlsx: Design.exportUrl(sid, 'manufacturing', sandKg), csv: Design.exportUrl(sid, set === 'all' ? 'all' : 'pareto', sandKg) };
  return (
    <div className="space-y-8">
      <ModuleSection n={ABSTRACT ? '2.2' : '2.3'} title={`Recommended Candidate Recipes — ${d.model_name}`} done
        info="Summary of the run, all candidate recipes ranked (Composition and Process) and the Rank 1 candidate recipe.">
        <CardShell title={ABSTRACT ? '2.2.1 Recommendation Summary' : '2.3.1 Recommendation Summary'} info="Model pair, number of candidate recipes, Pareto candidate recipes, optimizer starts and run time.">
          <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-3">
            <StatCard label="Model pair used" value={d.model_name} hint={`Reverse + Forward ${d.model_name}, Reverse-model seed ${d.reverse_seed}`} tone="brand"/>
            <StatCard label="Recommended candidate recipes" value={`${d.n_returned} / ${d.n_requested}`} hint="every property within 1.0 training standard deviation (SD)" tone="ok"/>
            <StatCard label="Pareto candidate recipes (Pareto Front Rank 1)" value={d.n_pareto} hint="no other candidate recipe is better on every property"/>
            {!ABSTRACT && <StatCard label="Optimizer starts" value={d.n_starts} hint={`${d.n_converged} converged, ${d.n_pool} distinct candidate recipes`}/>}
            {!ABSTRACT && <StatCard label="Run time" value={`${fmt(d.seconds, 1)} s`} hint={new Date(d.created_at).toLocaleString()}/>}
          </div>
        </CardShell>
        <AllCandidatesTable d={d} rows={rows} sandKg={sandKg} sid={sid} exportUrl={exportUrls} withProps={false}
          title={`${ABSTRACT ? '2.2.2' : '2.3.2'} All Recommended Candidate Recipes (${rows.length}) — Ranked Composition and Process`}
          toolbar={
            <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2 text-sm rounded-lg bg-brand-50/70 dark:bg-brand-900/20 border border-brand-100 dark:border-brand-800 px-3 py-2">
              <span className="font-semibold text-ink-800 dark:text-ink-100">Desired properties entered by the user:</span>
              {TARGETS.filter(t => d.targets[t] !== undefined).map(t => (
                <span key={t} className="chip bg-white dark:bg-ink-900 border border-ink-200 dark:border-ink-700 text-ink-800 dark:text-ink-100">
                  {nameOf(t)} = <b className="mono">{fmt(d.targets[t], 3)}</b>{unitOf(t) && unitOf(t) !== 'dimensionless' ? ` ${unitOf(t)}` : ''}</span>))}
              <span className="text-ink-500 text-xs">({d.model_name}, Reverse-model seed {d.reverse_seed})</span>
            </div>
            <div className="flex flex-wrap items-end gap-3">
              <div><label className="label">Candidate recipes shown</label>
                <div className="inline-flex rounded-lg border border-ink-200 dark:border-ink-700 p-0.5">
                  {(['all', 'pareto'] as const).map(k => (
                    <button key={k} onClick={() => setSet(k)} className={clsx('btn-sm btn', set === k ? 'bg-brand-600 text-white' : 'btn-ghost')}>
                      {k === 'all' ? `All recommended candidate recipes (${d.n_returned})` : `Pareto candidate recipes (${d.n_pareto})`}</button>))}
                </div></div>
              <div><label className="label">Sand batch [kg]</label>
                <input className="input mono !w-32 !py-1" defaultValue={sandKg} inputMode="decimal" placeholder="e.g. 100"
                       onChange={e => { const v = Number(e.target.value); if (v >= 1 && v <= 100000) setSandKg(v); }}/>
                <Example>100 → the kg columns show the masses for 100 kg of sand.</Example></div>
              <div className="ml-auto flex flex-wrap gap-2">
                <button className="btn-secondary btn-sm" onClick={() => downloadUrl(exportUrls.xlsx)}><FileSpreadsheet size={14}/> All Recommended Candidate Recipes (Excel)</button>
                <button className="btn-secondary btn-sm" onClick={() => downloadUrl(exportUrls.csv)}><Download size={14}/> All Recommended Candidate Recipes (CSV)</button>
              </div>
            </div>
            </div>}/>
        {best && <CardShell title={ABSTRACT ? '2.2.3 Recommended Candidate Recipe (Rank 1)' : '2.3.3 Recommended Candidate Recipe (Rank 1)'} info="The best-ranked candidate recipe: Composition and Process.">
          <RecommendedRecipeCard r={best} sandKg={sandKg} title="Recommended Candidate Recipe" showStatus={false}/></CardShell>}
      </ModuleSection>

      {!ABSTRACT && <ModuleSection n="2.4" title={ABSTRACT ? 'Best Recommended Optimal Composition and Process' : 'Composition and Process Plots'} done
        info={ABSTRACT ? 'Composition and process of the Rank 1 candidate recipe on the range of all recommended candidate recipes.'
          : '2.4.1 Composition Plots, 2.4.2 Process Plots and 2.4.3 Best Recommended Optimal Composition and Process. Choose one with the buttons; every plot can be collapsed.'}>
        {!ABSTRACT && <div className="flex flex-wrap gap-1 border-b border-ink-200 dark:border-ink-700">
          {SECS.map(s => (
            <button key={s.k} onClick={() => setSec(s.k)}
              className={clsx('px-3 py-2 text-sm font-medium flex items-center gap-1.5 border-b-2 -mb-px',
                sec === s.k ? 'border-brand-600 text-brand-700 dark:text-brand-300' : 'border-transparent text-ink-500 hover:text-ink-800')}>
              {s.i}{s.t}</button>))}
        </div>}
        {sec === 'formulation' && <Formulation rows={rows} sandKg={sandKg} setSandKg={setSandKg}/>}
        {sec === 'process' && <Process rows={rows}/>}
        {sec === 'diagnostics' && <Diagnostics d={d}/>}
      </ModuleSection>}

      {ABSTRACT ? (
        <div className="card flex flex-wrap items-center gap-3">
          <FileArchive size={18} className="text-brand-600"/>
          <div className="text-sm"><b>All output files of the recommendation</b><div className="text-xs text-ink-500">Excel / CSV of the candidate recipes and every file of the run</div></div>
          <button className="btn-primary btn-sm ml-auto" onClick={() => downloadUrl(Design.exportUrl(sid, 'zip', sandKg))}><FileArchive size={14}/> Download ZIP</button>
        </div>) :
      <ModuleSection n="2.5" title="Output Files of the Recommendation" done
        info="Every file written by this recommendation run, and all of them as one ZIP file.">
        <CardShell title={`2.5.1 Output Files (${d.files.length})`}>
          <div className="mb-3"><button className="btn-primary btn-sm" onClick={() => downloadUrl(Design.exportUrl(sid, 'zip', sandKg))}><FileArchive size={14}/> All output files (ZIP)</button></div>
          {!ABSTRACT && <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-1">
            {d.files.map((f: string) => (
              <button key={f} className="text-left text-xs mono px-2 py-1 rounded hover:bg-ink-100 dark:hover:bg-ink-800 flex items-center gap-1"
                      onClick={() => downloadUrl(Design.fileUrl(sid, f))}><Download size={12}/>{f}</button>))}
          </div>}
          {ABSTRACT && <div className="flex flex-wrap gap-2">
            <button className="btn-secondary btn-sm" onClick={() => downloadUrl(exportUrls.xlsx)}><FileSpreadsheet size={14}/> All Recommended Candidate Recipes (Excel)</button>
            <button className="btn-secondary btn-sm" onClick={() => downloadUrl(exportUrls.csv)}><Download size={14}/> All Recommended Candidate Recipes (CSV)</button>
          </div>}
        </CardShell>
      </ModuleSection>}
    </div>
  );
}

/* ---------- Page --------------------------------------------------------------------- */
export default function ReverseDesign() {
  const { session, setSession } = useSession();
  const { setActive } = useTabs();
  const { push } = useToasts();
  const { log } = useActivity();
  const [setup, setSetup] = useState<any>(null);
  const [model, setModel] = useState<string>('Hybrid');
  const [vals, setVals] = useState<Record<string, string>>({});
  const [n, setN] = useState(10);
  const [seed, setSeed] = useState(42);
  const [touched, setTouched] = useState(false);
  const [serverErr, setServerErr] = useState<Record<string, string>>({});
  const [job, setJob] = useState<any>(null);
  const [result, setResult] = useState<any>(null);
  const timer = useRef<number | null>(null);
  const fails = useRef(0);
  const sid = session!.id;

  useEffect(() => {
    Design.setup(sid).then(s => {
      setSetup(s);
      setModel(s.best ?? 'Hybrid');
      setVals(Object.fromEntries(s.targets.map((t: any) => [t.target, String(t.default)])));
      if (s.last) Design.result(sid).then(r => {
        setResult(r); setModel(r.model); setN(r.n_requested); setSeed(r.reverse_seed);
        setVals(Object.fromEntries(Object.entries(r.targets).map(([k, v]) => [k, String(v)])));
      }).catch(() => {});
    }).catch(e => push('error', apiErr(e).message));
    return () => { if (timer.current) window.clearInterval(timer.current); };
  }, [sid]); // eslint-disable-line

  const errors = useMemo(() => {
    const e: Record<string, string> = {};
    (setup?.targets ?? []).forEach((t: any) => {
      const raw = (vals[t.target] ?? '').trim();
      if (raw === '') e[t.target] = 'Required: enter a desired value.';
      else if (Number.isNaN(Number(raw))) e[t.target] = 'Must be a number.';
      else if (Number(raw) < t.min || Number(raw) > t.max) e[t.target] = `Out of range: enter a value between ${fmt(t.min, 3)} and ${fmt(t.max, 3)} (training data).`;
    });
    return { ...e, ...serverErr };
  }, [vals, setup, serverErr]);
  const valid = setup && Object.keys(errors).length === 0;
  const busy = job?.status === 'running';

  const poll = () => {
    if (timer.current) window.clearInterval(timer.current);
    fails.current = 0;
    timer.current = window.setInterval(async () => {
      try {
        const r = await Design.job(sid);
        setJob(r.job);
        if (r.job?.status !== 'running') {
          window.clearInterval(timer.current!); timer.current = null;
          setSession(r.state);
          if (r.job?.status === 'done') {
            const res = await Design.result(sid);
            setResult(res);
            push('success', `${res.n_returned} candidate recipes recommended by the ${res.model_name}; ${res.n_pareto} on the Pareto front.`, 8000);
            log('reverse', `Recommended ${res.n_returned} candidate recipes (${res.model_name})`, 'success');
          } else push('error', r.job?.error ?? 'The optimisation stopped.');
        }
      } catch (e) {
        fails.current += 1;
        if (fails.current >= 5) {
          window.clearInterval(timer.current!); timer.current = null;
          setJob({ status: 'error', error: 'The server is not responding. Look at the black server window (or run.log) and start run.bat again.' });
          push('error', 'The server is not responding. Please restart run.bat and send run.log if it happens again.', 12000);
        }
        return;
      }
      fails.current = 0;
    }, 1000);
  };

  const run = async () => {
    setTouched(true);
    if (!setup || !valid) { push('error', 'Please correct the highlighted fields.'); return; }
    try {
      const r = await Design.run(sid, { model, n_recipes: n, reverse_seed: seed, sand_batch_kg: result?.sand_batch_kg ?? 100,
        targets: Object.fromEntries(setup.targets.map((t: any) => [t.target, Number(vals[t.target])])) });
      setJob(r.job); setSession(r.state); setResult(null);
      poll();
    } catch (e) {
      const er = apiErr(e, 'Candidate recipe recommendation failed');
      setServerErr(er.fields); push('error', er.message);
    }
  };

  if (!setup) return <div className="flex items-center gap-2 text-ink-500"><Loader2 className="animate-spin" size={16}/> Loading models…</div>;
  const fieldCls = (k: string) => clsx('input mono', touched && errors[k] && 'input-invalid');

  return (
    <div className="space-y-8">
      <PageBanner step="Module 2 of 5" title={ofMaterial('AI Inverse Design')} sitemap={SITEMAP_2}
        brief={<>Enter the properties you need (typical values are already filled in) and press <b>Recommend Candidate Recipes</b>. The AI returns ranked recipes (composition and process) that are predicted to give these properties.</>}>
        Inverse design starts from the properties you need and finds the resin-coated sand (RCS) recipe that gives them. You enter the desired
        Bending Strength [MPa], Loss on Ignition (LOI) [%] and American Foundry Society Grain Fineness Number (AFS GFN). The selected
        model pair (Hybrid Ensemble, Large, Wide or Basic Deep Neural Network) is used: its Reverse network proposes starting recipes for the four
        source profiles (Factory, Literature A, B, C), and a bounded gradient optimizer (Limited-memory Broyden–Fletcher–Goldfarb–Shanno with
        bounds, L-BFGS-B) adjusts each recipe until its Forward network predicts the desired values. Only candidate recipes inside the training
        data are kept; they are ranked (Pareto front first, then smallest error). Output: ranked candidate recipes with Composition, Process
        and predicted Properties, as tables, plots and an Excel / CSV file.
      </PageBanner>

      <StepMap steps={ABSTRACT ? [
        { label: '2.1 Desired Properties', done: !!result, info: 'Check the desired values (the training medians are filled in) and press Recommend Candidate Recipes.' },
        { label: '2.2 Recommended Candidate Recipes', done: !!result, info: 'Ranked candidate recipes, the Rank 1 recipe and the downloads.' },
      ] : [
        { label: '2.1 Model Pair Selection', done: true, info: 'Choose one of the four pre-trained model pairs: Hybrid Ensemble, Large DNN, Wide DNN or Basic DNN. Only the selected pair runs.' },
        { label: '2.2 Desired Properties and Recommendation', done: !!result, info: 'Enter one desired value per property inside the training-data range and click Recommend Candidate Recipes.' },
        { label: '2.3 Recommended Candidate Recipes', done: !!result, info: 'Summary, the ranked table of all candidate recipes (Composition and Process) and the Rank 1 candidate recipe.' },
        { label: ABSTRACT ? '2.4 Best Composition and Process' : '2.4 Composition and Process Plots', done: !!result, info: ABSTRACT ? 'The best recommended optimal Composition and Process.' : 'Composition plots, Process plots and the best recommended optimal Composition and Process.' },
        { label: '2.5 Output Files', done: !!result, info: 'Download single output files or all of them as one ZIP file.' },
      ]}/>

      {!ABSTRACT && <ModuleSection n="2.1" title="Model Pair Selection" done
        info="Four pre-trained model pairs (Reverse + Forward). Only the pair you select is run.">
        <StepCard n="2.1.1" title="Selection of the Model Pair" status="done"
          info="Cross-validated Coefficient of Determination (R²) of each Forward model; click a row to select the pair.">
          <ModelSelect setup={setup} model={model} setModel={setModel} sid={sid}/>
        </StepCard>
      </ModuleSection>}

      <ModuleSection n={ABSTRACT ? '2.1' : '2.2'} title="Candidate Recipe Recommendation based on Desired Properties" done={!!result}
        info="Enter one desired value per property inside the range of the 234 training formulations (no extrapolation).">
      <StepCard n={ABSTRACT ? '2.1.1' : '2.2.1'} title="Desired Property Values and Recommendation Settings" status={result ? 'done' : 'active'}
        info="Enter one desired value per property inside the range of the 234 training formulations (no extrapolation), then choose the model pair, the number of candidate recipes and the Reverse-model seed.">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {setup.targets.map((t: any) => (
            <div key={t.target} className="rounded-xl border border-ink-200 dark:border-ink-700 p-4">
              <div className="flex items-start gap-2 mb-2"><TargetIcon size={15} className="text-brand-600 mt-0.5 shrink-0"/>
                <span className="font-semibold text-ink-900 dark:text-ink-50 leading-tight">{label(t.target)}</span><InfoTip text={helpOf(t.target) ?? ''} size={15}/></div>
              <label className="label">Desired value <span className="text-rose-600">*</span></label>
              <input className={fieldCls(t.target)} inputMode="decimal" value={vals[t.target] ?? ''} placeholder={`e.g. ${fmt(t.median, 2)}`}
                     onChange={e => { setVals(v => ({ ...v, [t.target]: e.target.value })); setServerErr({}); }} onBlur={() => setTouched(true)}/>
              <div className="text-xs mt-1 min-h-[1rem]">
                {touched && errors[t.target] ? <span className="text-rose-600 dark:text-rose-400 font-medium">{errors[t.target]}</span>
                  : <span className="text-ink-500">Training range <span className="mono">{fmt(t.min, 3)}</span> – <span className="mono">{fmt(t.max, 3)}</span> · median {fmt(t.median, 2)} · SD {fmt(t.sd, 2)}</span>}
              </div>
              <Example>type <span className="mono font-semibold">{fmt(t.median, 2)}</span>{unitOf(t.target) ? ` ${unitOf(t.target)}` : ''} (the training median); any number between {fmt(t.min, 2)} and {fmt(t.max, 2)} is accepted.</Example>
            </div>))}
        </div>
        <div className="flex flex-wrap items-start gap-4 mt-5">
          <div>
            <label className="label">Model pair</label>
            <select className={clsx('input', ABSTRACT ? '!w-[22rem]' : '!w-60')} value={model} onChange={e => setModel(e.target.value)}>
              {setup.models.map((m: any) => <option key={m.model} value={m.model}>{modelName(m.model)}{setup.best === m.model ? ' (recommended)' : ''}{ABSTRACT ? ` · average cross-validated R² ${fmt(m.avg_cv_r2, 3)}` : ''}</option>)}
            </select>
            <Example>{modelName(setup.best ?? 'Hybrid')} (recommended)</Example>
          </div>
          <div>
            <label className="label">Number of candidate recipes</label>
            <select className="input !w-40" value={n} onChange={e => setN(Number(e.target.value))}>
              {setup.n_choices.map((c: number) => <option key={c} value={c}>{c} candidate recipes</option>)}
            </select>
            <Example>10 for a quick run, 30 for more choice</Example>
          </div>
          {!ABSTRACT && <div>
            <label className="label flex items-center gap-1">Reverse-model seed
              <InfoTip text="Five Reverse networks were trained with different random seeds. Seed 42 is the default; the seed is fixed before the run and never chosen by test performance." size={14}/></label>
            <select className="input !w-28" value={seed} onChange={e => setSeed(Number(e.target.value))}>
              {setup.seeds.map((s: number) => <option key={s} value={s}>{s}</option>)}
            </select>
            <Example>42 (default)</Example>
          </div>}
          <button className="btn-primary mt-5" onClick={run} disabled={busy || (touched && !valid)}>
            {busy ? <Loader2 size={16} className="animate-spin"/> : <Play size={16}/>}
            {busy ? 'Recommending…' : result ? 'Recommend Candidate Recipes Again' : 'Recommend Candidate Recipes'}
          </button>
          <span className="text-xs text-ink-500 flex items-center gap-1 mt-7"><Brain size={13}/> {10 * n + 60} optimizer starts · about 10–40 s</span>
        </div>
        <details className={clsx('mt-4 text-sm', ABSTRACT && 'hidden')}>
          <summary className="cursor-pointer text-brand-700 dark:text-brand-300">Search space: the four source profiles of the {setup.train_rows} training formulations</summary>
          <div className="mt-2"><SimpleTable rows={setup.profiles.map((r: any) => ({ 'Source profile': profileName(r.profile),
            'Calcium Stearate Not Recorded': r.flags[0], 'Coating Temperature Not Recorded': r.flags[1], 'Factory Process Not Recorded': r.flags[2],
            'Training formulations': r.train_rows, 'Meaning': PROFILE_HELP[r.profile] }))} maxHeight="240px"/></div>
        </details>
      </StepCard>

      {busy && (
        <div className="card border-brand-300">
          <div className="flex items-center gap-3"><Loader2 size={20} className="animate-spin text-brand-600"/>
            <div className="flex-1">
              <div className="font-semibold">Recommending {n} candidate recipes with the {modelName(model)} pair…</div>
              <div className="text-xs text-ink-500 mt-0.5">{job?.progress}</div>
              <div className="h-2 rounded-full bg-ink-100 dark:bg-ink-800 mt-2 overflow-hidden">
                <div className="h-full bg-brand-600 transition-all" style={{ width: `${Math.round((job?.fraction ?? 0) * 100)}%` }}/></div>
            </div>
            <span className="mono text-sm">{Math.round((job?.fraction ?? 0) * 100)} %</span>
          </div>
        </div>
      )}
      {job?.status === 'error' && <Callout tone="bad" title="No candidate recipes were produced">{job.error}</Callout>}
      </ModuleSection>

      {result && <Results d={result} sid={sid}/>}
      {!result && !busy && (
        <div className="text-sm text-ink-500 flex items-center gap-2"><FlaskConical size={15}/> Recommended candidate recipes appear here after you click Recommend Candidate Recipes.
          <button className="underline" onClick={() => setActive('data')}>Back to Data Standardization</button></div>
      )}
      <PageFooter/>
    </div>
  );
}
