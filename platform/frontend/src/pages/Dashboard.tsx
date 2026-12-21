import { SITEMAP_5 } from '../components/sitemaps';
import { useEffect, useState } from 'react';
import clsx from 'clsx';
import {
  Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip as RTooltip,
  XAxis, YAxis, ZAxis,
} from 'recharts';
import {
  Brain, Check, Database, Download, FileCheck, FlaskConical, Loader2, RotateCcw, Sparkles, Compass,
} from 'lucide-react';
import { Callout, CardShell, PageFooter, StatCard, StepMap, ModuleSection, PageBanner } from '../components/common';
import { BigStar, BoxPlot, Legend, SimpleTable, axisProps, fmt, usePalette, WrapTick, CHART_H } from '../components/charts';
import { downloadCSV, downloadUrl } from '../components/exports';
import { DS, Dash, Design, M4, VPE, apiErr } from '../api/client';
import { useSession, useTabs, useToasts } from '../store/app';
import { AllCandidatesTable, RecommendedRecipeCard } from '../components/CandidateTable';
import { ABSTRACT, Detail, Example, ofMaterial } from '../edition';
import { MODEL_ORDER, label, modelName, nameOf, profileName, resinName, sandName, shortOf, unitOf, xTitle, yTitle } from '../labels';

const T3 = ['bending_strength_MPa', 'loi_pct', 'afs_fn'];
const SHORT: Record<string, string> = Object.fromEntries(T3.map(t => [t, shortOf(t)]));
const UNIT: Record<string, string> = Object.fromEntries(T3.map(t => [t, unitOf(t)]));
const LABEL = new Proxy({} as Record<string, string>, { get: (_t, k: string) => label(k) });
const FORM = ['resin_pct', 'hexa_pct_of_resin', 'organic_content_pct', 'additive_pct_of_resin', 'ca_stearate_pct', 'coating_temp_C',
  'mixing_capacity_kg', 'cooling_water_pct', 'total_liquid_pct', 'stca_mixing_time_s', 'stca_mixing_stages'];

export default function Dashboard() {
  const { session, reset } = useSession();
  const { setActive } = useTabs();
  const { push } = useToasts();
  const p = usePalette();
  const [d, setD] = useState<any>(null);
  const [sx, setSx] = useState('bending_strength_MPa');
  const [sy, setSy] = useState('loi_pct');
  const sid = session!.id;
  useEffect(() => { Dash.get(sid).then(setD).catch(e => push('error', apiErr(e).message)); }, [sid]); // eslint-disable-line
  if (!d) return <div className="flex items-center gap-2 text-ink-500"><Loader2 className="animate-spin" size={16}/> Building dashboard…</div>;

  const ds = d.dataset, s = ds.summary, des = d.design, best = des.best, prot = d.protocol, m4 = d.module4;
  const used = d.models.rows.find((r: any) => r.model === des.model);
  const fb = prot.feedback as any[];
  const lastFb = fb[fb.length - 1];
  const modelBars = T3.map(t => ({ t: nameOf(t), ...Object.fromEntries(d.models.rows.map((r: any) => [r.model, r.cv[t]?.r2])) }));
  const m4w = m4.models.find((r: any) => r.model === des.model) ?? m4.models[0];
  const startOver = async () => {
    if (!window.confirm('Start a new analysis? The current session and all its results will be cleared (download what you need first).')) return;
    await reset(); setActive('data'); push('info', 'New session started.');
  };
  const boxFor = (t: string) => ['factory', 'literature', 'all'].map(src => {
    const r = ds.property_stats.find((x: any) => x.target === t && x.source === src);
    return r ? { group: `${src} n=${r.n}`, n: r.n, q1: r.p25, median: r.median, q3: r.p75, whisker_low: r.min, whisker_high: r.max, outliers: [], n_outliers: 0 }
             : { group: src };
  });

  return (
    <div className="space-y-6">
      <PageBanner step="Module 5 of 5" title={ofMaterial('Project Dashboard')} sitemap={SITEMAP_5}
        brief={<>One-page summary: key numbers, the recommended recipe, how the target properties relate, model accuracy, protocol status and all downloads.</>}
        right={<button className="btn bg-white/15 hover:bg-white/25 text-white btn-sm" onClick={startOver}><RotateCcw size={14}/> Start a new analysis</button>}>
        One-page summary of the whole resin-coated sand (RCS) analysis, read-only. It collects the results of the four modules: the size and quality of the combined
        dataset (Module 1), the property ranges, property relationships and key drivers of the measured data, the accuracy of the Forward
        models (Hybrid Ensemble, Large DNN, Wide DNN, Basic DNN), the recommended candidate recipe and the ranking of all candidate recipes (Module 2), the
        protocol, expert review and feedback status (Module 3) and the key results of the autonomous experiment (Module 4), with links to
        download every output file.
      </PageBanner>
      <StepMap title="Progress of the Whole Analysis" steps={[
        { label: 'Module 1 Data Standardization of RCS', done: true, info: 'Factory and literature data uploaded, cleaned, merged with MissForest gap-filling, target properties selected.' },
        { label: 'Module 2 AI Inverse Design of RCS', done: true, info: 'Candidate recipes recommended for the desired properties and ranked.' },
        { label: 'Module 3 Validation Protocol Engine of RCS', done: true, info: '3.1 Protocol, 3.2 Test Standard Mapping, 3.3 Expert Review Form and 3.4 Feedback for the Candidate Recipe.' },
        { label: 'Module 4 Autonomous Experiment of RCS', done: true, info: 'Prediction uncertainty, Candidate DOE recipes, simulated closed loop and feedback-driven retraining reviewed.' },
        { label: 'Module 5 Project Dashboard of RCS', done: true, info: 'One-page summary of the whole analysis.' },
      ]}/>

      <ModuleSection n="5.1" title="Summary of the Analysis" info="Key numbers of all modules and the recommended candidate recipe.">
        <CardShell title="5.1.1 Key Numbers of the Analysis" info="Dataset size, gap-filling, target properties, model pair, candidate recipes, Module 3 check and feedback records.">
          <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-3">
        <StatCard label="Formulations" value={s.formulations_final} hint={`${s.factory_formulations} factory · ${s.literature_formulations} literature`} tone="brand"/>
        <StatCard label="Cells filled" value={s.cells_filled} hint={`${s.empty_cells_raw} empty in raw data`}/>
        <StatCard label="Target properties" value={ds.targets.length} hint={ds.targets.map((t: string) => nameOf(t)).join(', ')}/>
        <StatCard label="Model pair used" value={des.model_name} hint={`average cross-validated R² ${fmt(used?.avg_cv_r2, 3)}`} tone="ok"/>
        <StatCard label="Candidate recipes recommended" value={`${des.n_returned}/${des.n_requested}`} hint={`${des.n_pareto} on the Pareto front`} tone="ok"/>
        <StatCard label="Passed (Module 3 software check)" value={`${des.validation_pass}/${des.n_returned}`} tone={des.validation_pass === des.n_returned ? 'ok' : 'warn'}/>
        <StatCard label="Recommended candidate recipe" value={best ? '#' + best.recipe_id.split('_').pop() : '—'} hint={best ? `${best.recipe_id} · ${profileName(best.source_profile)}` : undefined}/>
        <StatCard label="Feedback records" value={fb.length} hint={lastFb ? `last Mean Absolute Percentage Error ${fmt(lastFb.mean_absolute_percentage_error_pct, 2)} %` : undefined}/>
          </div>
        </CardShell>
        {!ABSTRACT && <AllCandidatesTable d={des} rows={des.recipes} sandKg={des.sand_batch_kg ?? 100} withProps={false}
          title={`5.1.2 All Recommended Candidate Recipes (${des.recipes.length}) — Ranked Composition and Process`}
          exportUrl={{ xlsx: Design.exportUrl(sid, 'manufacturing', des.sand_batch_kg ?? 100), csv: Design.exportUrl(sid, 'all', des.sand_batch_kg ?? 100) }}/>}
        {best && (
          <CardShell title={`${ABSTRACT ? '5.1.2' : '5.1.3'} Recommended Candidate Recipe: ${best.recipe_id} (${modelName(des.model)})`}
            info="The candidate recipe taken to the Validation Protocol Engine (or, if none, the best-ranked candidate recipe). Composition and Process only. Model output — needs the Expert Review Form and laboratory release before any trial.">
          <RecommendedRecipeCard r={best} sandKg={best.quantities_kg?.sand ?? 100} title="Recommended Candidate Recipe"/>
          <div className="text-sm text-ink-500 mt-2">Protocol {prot.protocol_id}: weighing table and test standards are in the Validation Protocol Engine tab. <span className="chip-fail">Draft — not approved for laboratory use</span></div>
          </CardShell>
        )}
      </ModuleSection>

      <ModuleSection n="5.2" title={ABSTRACT ? 'Dataset Properties' : 'Dataset Properties and Process Window'} info="Property ranges, relationships and drivers of the combined cleaned dataset.">
        <div className="auto-grid">
        {!ABSTRACT && <CardShell title="5.2.1 Property Ranges by Source" enlargeable info="Box = 25th–75th percentile, line = median, whiskers = min / max of the final dataset."
          onExportCSV={() => downloadCSV('property_statistics.csv', ds.property_stats)}>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {T3.map(t => <BoxPlot key={t} title={label(t)} boxes={boxFor(t)} colors={[p.s1, p.s2, p.s3]} height={CHART_H} width={220} xLabel="Data source" yLabel={label(t).length > 34 ? 'AFS GFN [dimensionless]' : label(t)}/>)}
          </div>
          <Legend items={[{ label: 'factory', color: p.s1, shape: 'square' }, { label: 'literature', color: p.s2, shape: 'square' }, { label: 'all', color: p.s3, shape: 'square' }]}/>
        </CardShell>}

        <CardShell title={ABSTRACT ? '5.2.1 Relationships between the Target Properties' : '5.2.2 Relationships between the Target Properties'} enlargeable info="Measured formulations of the final dataset; the star is the recommended candidate recipe (predicted) and the dashed lines the targets."
          onExportCSV={() => downloadCSV('property_scatter.csv', ds.scatter)}>
          <div className="flex flex-wrap items-center gap-2 mb-1 text-xs">
            <span>x</span><select className="input !w-auto max-w-[42%] min-w-0 !py-1 text-xs" value={sx} onChange={e => setSx(e.target.value)}>{T3.map(t => <option key={t} value={t}>{nameOf(t)}</option>)}</select>
            <span>y</span><select className="input !w-auto max-w-[42%] min-w-0 !py-1 text-xs" value={sy} onChange={e => setSy(e.target.value)}>{T3.map(t => <option key={t} value={t}>{nameOf(t)}</option>)}</select>
            <Example className="w-full">x = Bending Strength, y = Loss on Ignition (LOI) shows whether stronger recipes need more binder.</Example>
            <div className="w-full"><Legend items={[{ label: 'Dot: measured factory formulation', color: p.s1 }, { label: 'Dot: measured literature formulation', color: p.s2 }, { label: 'Star: recommended candidate recipe (predicted)', color: p.s3 }, { label: 'Dashed lines: desired values', color: p.target, shape: 'line' as const }]}/></div>
          </div>
          <ResponsiveContainer width="100%" height={CHART_H}>
            <ScatterChart margin={{ top: 10, right: 20, bottom: 26, left: 14 }}>
              <CartesianGrid stroke={p.grid}/>
              <XAxis type="number" dataKey={sx} {...axisProps(p)} domain={['auto', 'auto']} tickFormatter={v => fmt(v, 1)} label={xTitle(label(sx), p.axis, -14)}/>
              <YAxis type="number" dataKey={sy} {...axisProps(p)} domain={['auto', 'auto']} tickFormatter={v => fmt(v, 1)} label={yTitle(label(sy), p.axis, -6)}/>
              <ZAxis range={[22, 22]}/>
              <RTooltip formatter={(v: number) => fmt(v, 3)}/>
              {sx in des.targets && <ReferenceLine x={des.targets[sx]} stroke={p.target} strokeDasharray="4 3"/>}
              {sy in des.targets && <ReferenceLine y={des.targets[sy]} stroke={p.target} strokeDasharray="4 3"/>}
              <Scatter data={ds.scatter.filter((q: any) => q.source === 'factory')} fill={p.s1} fillOpacity={0.5}/>
              <Scatter data={ds.scatter.filter((q: any) => q.source !== 'factory')} fill={p.s2} fillOpacity={0.5}/>
              {best && <Scatter data={[best.forward_recheck]} fill={p.s3} shape={(q: any) => <BigStar {...q} stroke={p.surface}/>}/>}
            </ScatterChart>
          </ResponsiveContainer>
        </CardShell>

        </div>
        <Detail><div className="auto-grid">
        <CardShell defaultOpen={false} title="5.2.3 Key Drivers of Each Property (factory data)" enlargeable
          info="Pearson correlation between each process / composition input and the property, factory formulations only. Correlation is not causation, but it shows which levers move each property."
          onExportCSV={() => downloadCSV('key_drivers.csv', ds.drivers.flatMap((x: any) => x.items.map((i: any) => ({ target: x.target, ...i }))))}>
          <Legend items={[{ label: 'raises the property (r > 0)', color: p.s2, shape: 'square' }, { label: 'lowers the property (r < 0)', color: p.s1, shape: 'square' }]}/>
          <div className={clsx('grid gap-2', ds.drivers.length > 1 ? 'grid-cols-1 md:grid-cols-3' : 'grid-cols-1')}>
            {ds.drivers.map((x: any) => (
              <div key={x.target}>
                <div className="text-xs font-medium text-center">{nameOf(x.target)}</div>
                <ResponsiveContainer width="100%" height={CHART_H}>
                  <BarChart layout="vertical" data={x.items.map((i: any) => ({ ...i, label: nameOf(i.feature) }))} margin={{ top: 4, right: 10, left: 12, bottom: 18 }}>
                    <CartesianGrid stroke={p.grid} horizontal={false}/>
                    <XAxis type="number" domain={[-1, 1]} {...axisProps(p)} tickFormatter={v => v.toFixed(1)} label={xTitle('Pearson correlation coefficient (r)', p.axis, -10)}/>
                    <YAxis type="category" dataKey="label" width={140} {...axisProps(p)} tick={{ fontSize: 9, fill: p.axis }} label={yTitle('Recipe input', p.axis, -10)}/>
                    <ReferenceLine x={0} stroke={p.axis}/>
                    <RTooltip formatter={(v: number) => `r = ${fmt(v, 3)}`}/>
                    <Bar dataKey="r" radius={4}>{x.items.map((i: any) => <Cell key={i.feature} fill={i.r >= 0 ? p.s2 : p.s1}/>)}</Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>))}
          </div>
        </CardShell>

        <CardShell defaultOpen={false} title="5.2.4 Factory Process Window" info="Range of every input in the measured factory formulations of your uploaded data. Calcium stearate and coating temperature are not recorded for factory rows."
          onExportCSV={() => downloadCSV('process_window.csv', ds.process_window)}>
          <table className="w-full text-sm">
            <thead><tr className="text-xs text-ink-500"><th className="text-left py-1">Input</th><th className="text-right">Min</th><th className="text-right">Median</th><th className="text-right">Max</th><th className="w-1/3 pl-3">Range position of median</th></tr></thead>
            <tbody>{ds.process_window.map((w: any) => {
              const pos = w.max > w.min ? (w.median - w.min) / (w.max - w.min) : 0.5;
              return (
                <tr key={w.feature} className={clsx('border-t border-ink-100 dark:border-ink-800', !w.recorded && 'opacity-50')}>
                  <td className="py-1.5">{LABEL[w.feature]}{!w.recorded && <span className="text-[10px] text-ink-500"> (not recorded)</span>}</td>
                  <td className="text-right mono pl-3">{fmt(w.min, 3)}</td><td className="text-right mono font-semibold pl-3">{fmt(w.median, 3)}</td><td className="text-right mono pl-3">{fmt(w.max, 3)}</td>
                  <td className="pl-3"><div className="relative h-2 rounded bg-ink-100 dark:bg-ink-800"><div className="absolute -top-0.5 w-2 h-3 rounded-sm" style={{ left: `calc(${pos * 100}% - 4px)`, background: p.s1 }}/></div></td>
                </tr>);
            })}</tbody>
          </table>
        </CardShell>
        </div>
        <CardShell defaultOpen={false} title="5.2.5 Source Profiles of the Training Data and Their Average Properties" info="The 234 training formulations grouped by which values the source recorded. Every recommendation request searches all four profiles."
          onExportCSV={() => downloadCSV('source_profiles.csv', ds.families)}>
          <SimpleTable rows={ds.families.map((f: any) => ({ 'Source profile': profileName(f.id), 'Training formulations': f.n,
            [`Mean ${label('bending_strength_MPa')}`]: f.bending_strength_MPa_mean, [`Mean ${label('loi_pct')}`]: f.loi_pct_mean, [`Mean ${label('afs_fn')}`]: f.afs_fn_mean,
            'Recommended candidate recipes': des.recipes.filter((r: any) => r.source_profile === f.id).length }))} digits={2} maxHeight="320px"
            highlight={r => best && profileName(best.source_profile) === r['Source profile'] ? 'bg-emerald-50/70 dark:bg-emerald-900/20' : undefined}/>
          <div className="text-xs text-ink-500 mt-1">Highlighted: profile of the recommended candidate recipe.</div>
        </CardShell></Detail>
      </ModuleSection>

      <ModuleSection n="5.3" title="Forward Model Accuracy" info="Cross-validated accuracy of the four pre-trained Forward models.">
        <div className="auto-grid">
        <CardShell defaultOpen={ABSTRACT} title="5.3.1 Forward Model Accuracy: Cross-Validated Coefficient of Determination (R²)" enlargeable info="R² in ten repeats of five-fold cross-validation for each property; dashed line = 0.88 project minimum."
          onExportCSV={() => downloadCSV('model_accuracy.csv', modelBars)}>
          <Legend items={MODEL_ORDER.map((v, i) => ({ label: modelName(v) + (v === des.model ? ' (used)' : ''), color: [p.s1, p.s2, p.s3, p.s4][i], shape: 'square' as const }))}/>
          <ResponsiveContainer width="100%" height={CHART_H}>
            <BarChart data={modelBars} margin={{ top: 10, right: 10, left: 12, bottom: 26 }} barGap={2}>
              <CartesianGrid stroke={p.grid} vertical={false}/>
              <XAxis dataKey="t" {...axisProps(p)} interval={0} height={58} tick={<WrapTick fill={p.axis} width={20}/>} label={xTitle('Property', p.axis, -18)}/>
              <YAxis domain={[0.75, 1]} {...axisProps(p)} tickFormatter={v => v.toFixed(2)} label={yTitle('Cross-validated R² [dimensionless]', p.axis, -2)}/>
              <ReferenceLine y={0.88} stroke={p.bad} strokeDasharray="4 3"/>
              <RTooltip formatter={(v: number) => fmt(v, 4)}/>
              {MODEL_ORDER.map((v, i) => <Bar key={v} dataKey={v} name={modelName(v)} fill={[p.s1, p.s2, p.s3, p.s4][i]} radius={[4, 4, 0, 0]}/>)}
            </BarChart>
          </ResponsiveContainer>
        </CardShell>
        </div>
      </ModuleSection>

      <ModuleSection n="5.4" title="Validation Protocol Engine and Autonomous Experiment Results" info="Status of the Validation Protocol Engine and key results of the Autonomous Experiment.">
        <div className="auto-grid">
        <CardShell defaultOpen={ABSTRACT} title="5.4.1 Validation Protocol Engine Status" info="Draft protocol, standards mapping and feedback records from the Validation Protocol Engine.">
          <div className="space-y-2 text-sm">
            <div className="flex justify-between"><span>Protocol</span><span className="mono font-semibold">{prot.protocol_id}</span></div>
            <div className="flex justify-between"><span>Status</span><span className="chip-fail">draft · not approved</span></div>
            <div className="flex justify-between"><span>Property names mapped</span><span className="mono">{prot.standards.coverage}</span></div>
            <div className="flex justify-between"><span>Verified direct test methods</span><span className="mono text-rose-600">{prot.standards.direct}</span></div>
            <div className="flex justify-between"><span>Review warnings</span><span className="mono">{prot.issues.length}</span></div>
            <div className="flex justify-between"><span>Feedback records</span><span className="mono">{fb.length} ({fb.filter(r => r.mode === 'DEMO_ASSUMED').length} demo)</span></div>
          </div>
          {lastFb && (
            <table className="w-full text-xs mt-3 mono">
              <thead><tr className="text-ink-500"><th className="text-left">Latest record</th><th className="text-right">Predicted</th><th className="text-right">Entered</th><th className="text-right">Absolute % error</th></tr></thead>
              <tbody>{lastFb.measurements.map((m: any) => (
                <tr key={m.property_key} className="border-t border-ink-100 dark:border-ink-800"><td>{SHORT[m.property_key]}</td>
                  <td className="text-right">{Number(m.model_predicted).toFixed(2)}</td><td className="text-right">{fmt(m.actual_measured, 2)}</td><td className="text-right">{fmt(m.absolute_percentage_error_pct, 2)}</td></tr>))}</tbody>
            </table>)}
        </CardShell>
        <CardShell defaultOpen={ABSTRACT} title="5.4.2 Autonomous Experiment — Key Results">
          <table className="w-full text-sm"><tbody>
            <tr className="border-b border-ink-100 dark:border-ink-800"><td className="py-1.5">{modelName(m4w.model)} uncertainty model test R²</td><td className="text-right mono">{T3.map(t => fmt(m4w[`test_r2_${t}`], 3)).join(' / ')}</td></tr>
            <tr className="border-b border-ink-100 dark:border-ink-800"><td className="py-1.5">Test coverage of the calibrated 90 % prediction interval</td><td className="text-right mono">{T3.map(t => Math.round(m4w[`cov90_${t}`] * 100) + '%').join(' / ')}</td></tr>
            <tr className="border-b border-ink-100 dark:border-ink-800"><td className="py-1.5">Best probability of hitting all targets, P(hit), of a Candidate DOE recipe</td><td className="text-right mono">{Math.round(m4.key.best_next_doe_p_hit * 100)} %</td></tr>
            <tr className="border-b border-ink-100 dark:border-ink-800"><td className="py-1.5">Candidate DOE recipes Passed (Module 3 software check)</td><td className="text-right mono">{m4.key.doe_pass} / {m4.key.doe_n}</td></tr>
            {!ABSTRACT && m4.key.strategies.filter((r: any) => r.request === 'module2_request').map((r: any) => (
              <tr key={r.strategy} className="border-b border-ink-100 dark:border-ink-800"><td className="py-1.5">{({ bo: 'Bayesian Optimization (BO)', hybrid: 'Hybrid (BO + uncertainty sampling)', random: 'Random selection', uncertainty: 'Uncertainty sampling' } as any)[r.strategy] ?? r.strategy} strategy</td>
                <td className="text-right mono text-xs">{r.reps_reaching_R2_target} runs reach R² 0.88 · {fmt(r.new_hits_acquired_mean, 1)} hits</td></tr>))}
          </tbody></table>
          <div className="text-xs text-ink-500 mt-2">Order of the three values: {T3.map(t => nameOf(t)).join(' / ')}.</div>
        </CardShell>
        </div>
      </ModuleSection>

      <ModuleSection n="5.5" title="Output Files" info="Links to the output files of every module.">
        <CardShell defaultOpen={ABSTRACT} title="5.5.1 Output Files of All Modules">
          <div className="space-y-2">
            {[
              ['Final combined dataset (CSV)', DS.fileUrl(sid, 'combined_clean_imputed.csv'), Database],
              ['All data-standardization outputs (ZIP)', DS.zipUrl(sid), Database],
              ['All Recommended Candidate Recipes (Excel)', Design.exportUrl(sid, 'manufacturing', best?.quantities_kg?.sand ?? 100), Brain],
              ['All AI Inverse Design outputs (ZIP)', Design.exportUrl(sid, 'zip'), Brain],
              ['Validation protocol outputs (ZIP)', VPE.fileUrl(sid, 'all'), FileCheck],
              ['Autonomous experiment results (ZIP)', M4.zipUrl(), FlaskConical],
            ].map(([l, u, I]: any) => (
              <button key={l} onClick={() => downloadUrl(u)} className="w-full flex items-center gap-2 px-3 py-2 rounded-lg border border-ink-200 dark:border-ink-700 hover:border-brand-400 text-sm text-left">
                <I size={15} className="text-brand-600"/>{l}<Download size={14} className="ml-auto text-ink-400"/></button>))}
          </div>
        </CardShell>
      </ModuleSection>
      <Callout tone="warn" title="Model Outputs Are Not Laboratory Results">All candidate recipes and predictions are model outputs, not laboratory data. Passed is a software decision, and the protocol is a draft that a materials expert must approve before any lab work.</Callout>
      <PageFooter/>
    </div>
  );
}
