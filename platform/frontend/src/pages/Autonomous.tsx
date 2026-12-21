import { SITEMAP_4 } from '../components/sitemaps';
import { useEffect, useMemo, useState } from 'react';
import clsx from 'clsx';
import {
  Area, Bar, BarChart, CartesianGrid, ComposedChart, ErrorBar, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter,
  Tooltip as RTooltip, XAxis, YAxis,
} from 'recharts';
import { Download, FileArchive, Image as ImageIcon, Loader2, Sparkles } from 'lucide-react';
import { Callout, CardShell, ModuleSection, PageFooter, StatCard, PageBanner, StepMap } from '../components/common';
import { SectionedTable, type SecCol, type Sec } from '../components/CandidateTable';
import { humanRows, humanValue } from '../components/humanize';
import { Legend, SimpleTable, axisProps, fmt, usePalette, WrapTick, CHART_H } from '../components/charts';
import { downloadCSV, downloadUrl } from '../components/exports';
import { M4, apiErr } from '../api/client';
import { useActivity, useSession, useToasts } from '../store/app';
import Module3Overview from '../components/RecipeValidation';
import { ABSTRACT, Detail, Example, ofMaterial } from '../edition';
import { FIELDS, MODEL_NAMES, MODEL_ORDER, label, modelName, nameOf, resinName, sandName, shortOf, unitOf, xTitle, yTitle } from '../labels';

const T3 = ['bending_strength_MPa', 'loi_pct', 'afs_fn'];
const SHORT: Record<string, string> = Object.fromEntries(T3.map(t => [t, label(t)]));
/* k = key of the saved Module 4 result folder; n = section number shown in the GUI (in order 4.1 … 4.5). */
const STEPS = [
  { k: 'overview', n: '4.1', t: 'Overview of the Autonomous-Experiment Study', i: 'Key numbers, test-set accuracy and interval coverage of the uncertainty models, what each step does and the model versions.' },
  { k: '4.1', n: '4.2', t: 'Prediction Uncertainty', i: 'Calibrated 90 % prediction intervals of the four Forward models: test formulations, point accuracy and uncertainty methods compared.' },
  { k: '4.3', n: '4.3', t: 'Next Experiments (Design of Experiments, DOE)', i: 'Six Candidate DOE recipes (four by Bayesian Optimization, two for exploration) with Composition, Process and Predicted Properties, the Module 3 check and the laboratory feedback template.' },
  { k: '4.4', n: '4.4', t: 'Simulated Closed Loop', i: 'Simulated rounds of experiment → retraining that compare four selection strategies: random selection, uncertainty sampling, Bayesian Optimization (BO) and hybrid.' },
  { k: '4.5', n: '4.5', t: 'Feedback-Driven Retraining (Dry Run)', i: 'Laboratory results in the feedback template are checked, the model is retrained and promoted only if it is not worse. Tested with synthetic data.' },
];
const FIG_NAMES: Record<string, string> = {
  '01_coverage_nominal_vs_test.png': 'Test Coverage vs Nominal Coverage of the Prediction Interval',
  '02_test_predictions_90pct_intervals.png': 'Measured vs Predicted Values with the Calibrated 90 % Prediction Interval',
  '03_sigma_vs_abs_error_test.png': 'Prediction Uncertainty (σ) vs Absolute Prediction Error',
  '01_batch_in_property_space.png': 'Candidate DOE Recipes in the Property Space',
  '01_learning_curves_module2_request.png': 'Learning Curves — Request of the AI Inverse Design Module',
  '01_learning_curves_rare_request.png': 'Learning Curves — Rare Request (few matching recipes)',
};
const STRAT: Record<string, string> = { bo: 'Bayesian Optimization (BO)', hybrid: 'Hybrid (BO + uncertainty sampling)',
  random: 'Random selection', uncertainty: 'Uncertainty sampling' };
const PURPOSE: Record<string, string> = { BO_PROB_HIT: 'Most likely to hit the target (Bayesian Optimization)',
  EXPLORE_MAX_UNCERTAINTY: 'Exploration: where the model is least sure' };
const versionName = (v: string) => String(v).replace(/^(Hybrid|Basic|Large|Wide)_v(\d+)$/, (_m, a, b) => `${MODEL_NAMES[a] ?? a}, version ${b}`);
const famOf = (r: any, pre: string) => Object.keys(r).find(k => k.startsWith(pre) && Number(r[k]) === 1)?.slice(pre.length) ?? '';

function Gallery({ paths, prefix, start }: { paths: string[]; prefix: string; start: number }) {
  return (
    <div className="space-y-4">
      {paths.map((p, k) => {
        const f = p.split('/').pop() ?? p;
        return (
          <CardShell key={p} title={prefix ? `${prefix}.${start + k} ${FIG_NAMES[f] ?? f}` : (FIG_NAMES[f] ?? f)} enlargeable
            enlargeContent={<div className="bg-white rounded p-2"><img src={M4.fileUrl(p)} className="w-full" alt={FIG_NAMES[f] ?? f}/>
              <a className="btn-secondary btn-sm mt-2 inline-flex" href={M4.fileUrl(p)} download><Download size={14}/> Download PNG</a></div>}>
            <div className="bg-white rounded p-1"><img src={M4.fileUrl(p)} alt={FIG_NAMES[f] ?? f} className="w-full object-contain" style={{ height: CHART_H }}/></div>
            <div className="text-[11px] text-ink-500 mt-1 flex items-center gap-1"><ImageIcon size={12}/>{f} · use the enlarge button to view full size</div>
          </CardShell>);
      })}
    </div>
  );
}

function Summary({ text, title }: { text: string; title: string }) {
  return (
    <CardShell defaultOpen={false} title={title} info="Plain-text report written by the Module 4 run.">
      <pre className="p-3 rounded-lg bg-ink-900 text-ink-100 text-[11px] overflow-auto max-h-80 scroll-thin">{text}</pre>
    </CardShell>
  );
}

/* ---------- Overview ---------- */
function Overview({ o }: { o: any }) {
  const p = usePalette();
  const hy = o.key.strategies.find((r: any) => r.request === 'module2_request' && r.strategy === 'hybrid');
  const rnd = o.key.strategies.find((r: any) => r.request === 'module2_request' && r.strategy === 'random');
  const colors = [p.s1, p.s2, p.s3, p.s4];
  const bars = T3.map(t => ({ t: nameOf(t), ...Object.fromEntries(o.models.map((m: any) => [m.model, m[`test_r2_${t}`]])) }));
  const cov = T3.map(t => ({ t: nameOf(t), ...Object.fromEntries(o.models.map((m: any) => [m.model, m[`cov90_${t}`] * 100])) }));
  return (
    <div className="space-y-5">
      <CardShell title="4.1.1 Key Numbers of the Study" info="Test-set Coefficient of Determination (R²) of each uncertainty model, best probability of hitting the targets and the Module 3 check of the Candidate DOE recipes.">
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-3">
        {o.models.map((m: any) => (
          <StatCard key={m.model} label={`${modelName(m.model)} uncertainty model — test R²`} tone="ok"
            value={T3.map(t => fmt(m[`test_r2_${t}`], 2)).join(' / ')} hint="Bending Strength / Loss on Ignition (LOI) / American Foundry Society Grain Fineness Number (AFS GFN) · 5 seeds + calibration"/>))}
        <StatCard label="Best probability of hitting all targets, P(hit), of a Candidate DOE recipe" value={`${Math.round(o.key.best_next_doe_p_hit * 100)} %`} hint="Request: Bending Strength 6.5 MPa, LOI 3.0 %, AFS GFN 60" tone="brand"/>
        <StatCard label="Candidate DOE recipes Passed (Module 3 software check)" value={`${o.key.doe_pass} / ${o.key.doe_n}`} tone={o.key.doe_pass < o.key.doe_n ? 'warn' : 'ok'} hint="3.1 Protocol + 3.2 Standard mapping"/>
      </div>
      </CardShell>
      {!ABSTRACT && <div className="auto-grid">
        <CardShell title="4.1.2 Test-Set Accuracy of the Uncertainty Models" enlargeable info="Coefficient of Determination (R²) of the 5-seed ensemble mean on the 51 test formulations.">
          <Legend items={o.models.map((m: any, i: number) => ({ label: modelName(m.model), color: colors[i], shape: 'square' as const }))}/>
          <ResponsiveContainer width="100%" height={CHART_H}>
            <BarChart data={bars} margin={{ top: 10, right: 10, left: 22, bottom: 30 }}>
              <CartesianGrid stroke={p.grid} vertical={false}/>
              <XAxis dataKey="t" {...axisProps(p)} interval={0} height={58} tick={<WrapTick fill={p.axis} width={20}/>} label={xTitle('Property', p.axis, -20)}/>
              <YAxis domain={[0.8, 1]} {...axisProps(p)} tickFormatter={v => v.toFixed(2)} label={yTitle('Test R² [dimensionless]', p.axis, -4)}/>
              <ReferenceLine y={0.88} stroke={p.bad} strokeDasharray="4 3"/>
              <RTooltip formatter={(v: number) => fmt(v, 3)}/>
              {o.models.map((m: any, i: number) => <Bar key={m.model} dataKey={m.model} name={modelName(m.model)} fill={colors[i]} radius={[4, 4, 0, 0]}/>)}
            </BarChart>
          </ResponsiveContainer>
        </CardShell>
        <CardShell title="4.1.3 Test Coverage of the Calibrated 90 % Prediction Interval" enlargeable info="Share of test formulations whose measured value falls inside the calibrated 90 % Prediction Interval (PI). Target ≈ 90 %.">
          <Legend items={o.models.map((m: any, i: number) => ({ label: modelName(m.model), color: colors[i], shape: 'square' as const }))}/>
          <ResponsiveContainer width="100%" height={CHART_H}>
            <BarChart data={cov} margin={{ top: 10, right: 10, left: 12, bottom: 30 }}>
              <CartesianGrid stroke={p.grid} vertical={false}/>
              <XAxis dataKey="t" {...axisProps(p)} interval={0} height={58} tick={<WrapTick fill={p.axis} width={20}/>} label={xTitle('Property', p.axis, -20)}/>
              <YAxis domain={[50, 100]} {...axisProps(p)} label={yTitle('Test coverage [%]', p.axis, -4)}/>
              <ReferenceLine y={90} stroke={p.axis} strokeDasharray="4 3" label={{ value: 'nominal 90 %', fill: p.axis, fontSize: 12, position: 'insideBottomRight' }}/>
              <RTooltip formatter={(v: number) => `${fmt(v, 1)} %`}/>
              {o.models.map((m: any, i: number) => <Bar key={m.model} dataKey={m.model} name={modelName(m.model)} fill={colors[i]} radius={[4, 4, 0, 0]}/>)}
            </BarChart>
          </ResponsiveContainer>
        </CardShell>
      </div>}
      <Detail><div className="grid grid-cols-1 xl:grid-cols-[1.5fr_1fr] gap-4 items-start">
        <CardShell defaultOpen={false} title="4.1.4 Description of Steps 4.2 – 4.5">
          <table className="w-full text-sm">
            <tbody>
              {[['4.2', 'Prediction Uncertainty', 'For each Forward model (Hybrid Ensemble, Large DNN, Wide DNN, Basic DNN), 5 networks are trained with different random seeds; conformal calibration turns their disagreement into a calibrated 90 % prediction interval.'],
                ['4.3', 'Next Experiments (DOE)', 'Recommends 6 Candidate DOE recipes: 4 most likely to hit the target (Bayesian Optimization) + 2 where the model is least sure (exploration). Each is checked with the Module 3 protocol (3.1) and standard mapping (3.2): Passed or Failed.'],
                ['4.4', 'Simulated Closed Loop', 'Offline comparison of four selection strategies: random selection, uncertainty sampling, Bayesian Optimization (BO) and hybrid (saved results).'],
                ['4.5', 'Feedback-Driven Retraining', 'Takes laboratory results in the feedback template, checks them, retrains and promotes the model only if it is not worse (tested with synthetic data).']]
                .map(([k, t, d]) => (
                  <tr key={k} className="border-b border-ink-100 dark:border-ink-800 align-top">
                    <td className="py-2 pr-2"><span className="chip-brand">{k}</span></td><td className="py-2 pr-3 font-semibold whitespace-nowrap">{t}</td>
                    <td className="py-2 text-ink-700 dark:text-ink-300">{d}</td></tr>))}
            </tbody>
          </table>
        </CardShell>
        <CardShell defaultOpen={false} title="4.1.5 Model Versions">
          <table className="w-full text-sm"><tbody>{Object.entries(o.registry.models).map(([m, r]: any) => {
            const v = r.versions.find((x: any) => x.version === r.current);
            return (<tr key={m} className="border-b border-ink-100 dark:border-ink-800"><td className="py-1.5 font-semibold">{modelName(m)}</td>
              <td className="mono">{versionName(r.current)}</td><td className="text-xs text-ink-500">{v?.created_at?.slice(0, 10)} · {v?.n_train_rows} training rows · {v?.conformal?.n_calibration} calibration rows</td></tr>);
          })}</tbody></table>
          <div className="text-xs text-ink-500 mt-2">Steps 4.3 – 4.5 were run with the {MODEL_NAMES[o.doe_model]} (the recommended model).
            Hybrid strategy: {hy?.reps_reaching_R2_target ?? '—'} simulated runs reach R² ≥ 0.88; {fmt(hy?.new_hits_acquired_mean, 1)} vs {fmt(rnd?.new_hits_acquired_mean, 1)} new hits than random selection.</div>
          <Callout tone="warn">Every Candidate DOE recipe is <b>not approved for laboratory</b> (approved_for_lab = False). Tolerances (± 0.3 MPa Bending Strength, ± 0.15 % Loss on Ignition (LOI), ± 3 American Foundry Society Grain Fineness Number (AFS GFN)) are assumptions.</Callout>
        </CardShell>
      </div></Detail>
      {ABSTRACT && <Callout tone="warn">Every Candidate DOE recipe is <b>not approved for laboratory</b>. Tolerances (± 0.3 MPa Bending Strength, ± 0.15 % LOI, ± 3 AFS GFN) are assumptions.</Callout>}
    </div>
  );
}

/* ---------- 4.1 ---------- */
function S41({ initial }: { initial: string }) {
  const p = usePalette();
  const { push } = useToasts();
  const [model, setModel] = useState(initial);
  const [d, setD] = useState<any>(null);
  const [t, setT] = useState('bending_strength_MPa');
  useEffect(() => { setD(null); M4.section('4.1', { model }).then(setD).catch(e => push('error', apiErr(e).message)); }, [model]); // eslint-disable-line
  const series = useMemo(() => {
    if (!d) return [];
    const rows: any[] = d.test_predictions.filter((r: any) => r[`${t}_actual`] !== null && r[`${t}_actual`] !== undefined).sort((a: any, b: any) => a[`${t}_pred_mean`] - b[`${t}_pred_mean`]);
    return rows.map((r: any, i: number) => ({ i: i + 1, id: r.formulation_id, low: r[`${t}_pi90_low`], width: r[`${t}_pi90_high`] - r[`${t}_pi90_low`],
      high: r[`${t}_pi90_high`], pred: r[`${t}_pred_mean`], actual: r[`${t}_actual`], inside: r[`${t}_inside_pi90`],
      act_in: r[`${t}_inside_pi90`] ? r[`${t}_actual`] : null, act_out: r[`${t}_inside_pi90`] ? null : r[`${t}_actual`] }));
  }, [d, t]);
  const selector = (
    <CardShell title="4.2.1 Forward Model Selection" info="The uncertainty results are saved for all four Forward models. Choose one to show.">
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-sm">Forward model:</span>
      {MODEL_ORDER.map(m => <button key={m} onClick={() => setModel(m)} className={clsx('btn btn-sm', model === m ? 'bg-brand-600 text-white' : 'btn-ghost')}>{modelName(m)}</button>)}
    </div>
    <Example>click <b>{modelName(initial)}</b> — the model pair used in AI Inverse Design.</Example></CardShell>);
  if (!d) return <div className="space-y-3">{selector}<Loader2 className="animate-spin"/></div>;
  const cov = series.filter(s => s.inside).length / series.length;
  const vals = series.flatMap(s => [s.pred, s.actual]);
  const lo = Math.min(...vals), hi = Math.max(...vals), pad = (hi - lo) * 0.25;
  const clipped = series.filter(s => s.low < lo - pad || s.high > hi + pad).length;
  const pm = d.point_metrics.map((r: any) => ({ 'Model': humanValue(r.model), 'Data split': r.split, 'Property': nameOf(r.target), 'Formulations': r.n,
    'Coefficient of Determination (R²)': r.r2, 'Root Mean Square Error (RMSE)': r.rmse, 'Mean Absolute Error (MAE)': r.mae, 'Status': humanValue(r.status) }));
  const cv = d.coverage.map((r: any) => ({ 'Method': humanValue(r.method), 'Nominal coverage [fraction]': r.nominal_coverage, 'Property': nameOf(r.target),
    'Test coverage [fraction]': r.test_coverage, 'Mean interval width [property unit]': r.mean_width, 'Median interval width [property unit]': r.median_width,
    'Spearman rank correlation (uncertainty vs |error|)': r.spearman_sigma_vs_abs_error }));
  return (
    <div className="space-y-4">
      {selector}
      <div className="auto-grid">
      <CardShell title={`4.2.2 ${modelName(model)}: Test Formulations with the Calibrated 90 % Prediction Interval`} enlargeable
        info="Test formulations sorted by predicted value. Shaded band = calibrated 90 % Prediction Interval (PI); dots = measured value (green inside the interval, orange outside)."
        onExportCSV={() => downloadCSV(`test_intervals_${model}_${t}.csv`, series)}>
        <div className="flex flex-wrap items-center gap-2 mb-2">
          {T3.map(x => <button key={x} onClick={() => setT(x)} className={clsx('btn btn-sm', t === x ? 'bg-brand-600 text-white' : 'btn-ghost')}>{nameOf(x)}</button>)}
          <span className="chip-ok ml-auto">coverage {Math.round(cov * 100)} % of {series.length}</span>
        </div>
        <Legend items={[{ label: 'Shaded band: calibrated 90 % prediction interval', color: p.s1, shape: 'square' }, { label: 'Line: predicted value (ensemble mean)', color: p.s1, shape: 'line' },
          { label: 'Dot: measured value inside the interval', color: p.s3 }, { label: 'Dot: measured value outside the interval', color: p.s2 }]}/>
        <ResponsiveContainer width="100%" height={CHART_H}>
          <ComposedChart data={series} margin={{ top: 10, right: 10, bottom: 26, left: 14 }}>
            <CartesianGrid stroke={p.grid} vertical={false}/>
            <XAxis dataKey="i" {...axisProps(p)} interval={4} label={xTitle('Test formulation number (sorted by predicted value)', p.axis, -16)}/>
            <YAxis {...axisProps(p)} domain={[+(lo - pad).toFixed(2), +(hi + pad).toFixed(2)]} allowDataOverflow tickFormatter={v => fmt(v, 1)} label={yTitle(t === 'afs_fn' ? 'AFS Grain Fineness Number (AFS GFN) [dimensionless]' : label(t), p.axis, -6)}/>
            <RTooltip content={({ active, payload }) => active && payload?.length ? (() => { const q = payload[0].payload; return (
              <div className="px-3 py-2 text-xs mono bg-white dark:bg-ink-900 border border-ink-200 dark:border-ink-700 rounded shadow">
                <b>{q.id}</b><br/>predicted {fmt(q.pred, 3)} [{fmt(q.low, 3)} – {fmt(q.high, 3)}]<br/>measured {fmt(q.actual, 3)} {q.inside ? '✓ inside' : '✗ outside'}</div>); })() : null}/>
            <Area dataKey="low" stackId="b" stroke="none" fill="transparent" isAnimationActive={false}/>
            <Area dataKey="width" stackId="b" stroke="none" fill={p.s1} fillOpacity={0.18} isAnimationActive={false}/>
            <Line dataKey="pred" stroke={p.s1} strokeWidth={2} dot={false} isAnimationActive={false}/>
            <Line dataKey="act_in" stroke="none" isAnimationActive={false} dot={{ r: 4, fill: p.s3, stroke: p.surface, strokeWidth: 1 }} activeDot={false} connectNulls={false}/>
            <Line dataKey="act_out" stroke="none" isAnimationActive={false} dot={{ r: 5, fill: p.s2, stroke: p.surface, strokeWidth: 1 }} activeDot={false} connectNulls={false}/>
          </ComposedChart>
        </ResponsiveContainer>
        <div className="text-xs text-ink-600 dark:text-ink-300 mt-1">How to read: every position on the horizontal axis is one of the {series.length} test formulations, sorted from the lowest to the highest predicted value.
          The line is the prediction of the model, the shaded band is the range in which the measured value is expected 90 % of the time, and the dot is the value measured in the laboratory.
          A green dot inside the band means the interval covered the measurement; an orange dot means it did not.{clipped > 0 && ` ${clipped} very wide interval(s) are cut at the chart edge; hover the formulation to read the full interval.`}</div>
      </CardShell>
      {!ABSTRACT && <div className="space-y-4">
        <CardShell defaultOpen={false} title="4.2.3 Point-Prediction Accuracy of the Ensemble Mean" onExportCSV={() => downloadCSV(`point_prediction_metrics_${model}.csv`, d.point_metrics)}>
          <SimpleTable rows={pm} maxHeight="300px"/>
        </CardShell>
        <CardShell defaultOpen={false} title="4.2.4 Uncertainty Methods Compared" info="Coverage = share of test formulations inside the interval; the selected method is the Deep Neural Network (DNN) ensemble with normalised conformal prediction."
          onExportCSV={() => downloadCSV(`uncertainty_method_comparison_${model}.csv`, d.coverage)}>
          <SimpleTable rows={cv} maxHeight="300px" highlight={r => String(r['Method']).includes('(selected)') ? 'bg-emerald-50/70 dark:bg-emerald-900/20' : undefined}/>
        </CardShell>
      </div>}
      </div>
      <Detail><Gallery paths={d.graphs} prefix="4.2" start={5}/>
      <Summary text={d.summary} title={`4.2.${5 + d.graphs.length} Run Summary Report`}/></Detail>
    </div>
  );
}

/* ---------- 4.3 ---------- */
const DOE_FORM = ['resin_pct', 'hexa_pct_of_resin', 'organic_content_pct', 'additive_pct_of_resin', 'ca_stearate_pct'];
const DOE_PROC = ['coating_temp_C', 'mixing_capacity_kg', 'cooling_water_pct', 'total_liquid_pct', 'stca_mixing_time_s', 'stca_mixing_stages'];
function S43({ scenarios }: { scenarios: any[] }) {
  const p = usePalette();
  const { push } = useToasts();
  const [tag, setTag] = useState('default');
  const [d, setD] = useState<any>(null);
  useEffect(() => { setD(null); M4.section('4.3', { tag }).then(setD).catch(e => push('error', apiErr(e).message)); }, [tag]); // eslint-disable-line
  if (!d) return <Loader2 className="animate-spin"/>;
  const req = d.config.request, tol = d.config.tolerance_ASSUMED;
  const id = (r: any) => r.doe_id;
  const barData = d.batch.map((r: any) => ({ id: id(r).replace('DOE_' + tag + '_', 'DOE '), full: id(r), p_hit: r.p_hit, unc: r.uncertainty_score,
    ...Object.fromEntries(DOE_FORM.concat(DOE_PROC).map(f => [f, r[f]])),
    ...Object.fromEntries(T3.flatMap(t => [[t, r[`${t}_pred_mean`]], [`${t}_lo`, r[`${t}_pi90_low`]], [`${t}_err`, [r[`${t}_pred_mean`] - r[`${t}_pi90_low`], r[`${t}_pi90_high`] - r[`${t}_pred_mean`]]]])) }));
  const cols: SecCol[] = d.table.cols.map(([sec, h]: [Sec, string]) => ({ sec, h, v: (r: any) => r[h], status: h.startsWith('Validation'),
    digits: h === 'Priority' || h.startsWith('ST-CA Mixing Stages') ? 0 : 4 }));
  const fieldChart = (f: string, color: string) => (
    <CardShell key={f} title={nameOf(f)} enlargeable>
      <ResponsiveContainer width="100%" height={CHART_H}>
        <BarChart data={barData} margin={{ top: 6, right: 6, left: 10, bottom: 22 }}>
          <CartesianGrid stroke={p.grid} vertical={false}/>
          <XAxis dataKey="id" {...axisProps(p)} tick={{ fill: p.axis, fontSize: 9 }} interval={0} label={xTitle('Candidate DOE ID', p.axis, -12)}/>
          <YAxis {...axisProps(p)} width={52} tickFormatter={v => fmt(v, 2)} label={yTitle(`Value [${unitOf(f)}]`, p.axis, 0)}/>
          <RTooltip formatter={(v: number) => [`${fmt(v, 4)} ${unitOf(f)}`, nameOf(f)]} labelFormatter={(_l, pl: any) => pl?.[0]?.payload?.full ?? ''}/>
          <Bar dataKey={f} fill={color} radius={[3, 3, 0, 0]}/>
        </BarChart>
      </ResponsiveContainer>
    </CardShell>);
  return (
    <div className="space-y-4">
      <CardShell title={ABSTRACT ? '4.3.1 Requested Properties' : '4.3.1 Scenario and Requested Properties'} info="A scenario is one saved Module 4 run with its own request. The request is the desired property values with an assumed tolerance.">
        <div className="flex flex-wrap items-center gap-3">
          {!ABSTRACT && <label className="label !mb-0">Scenario</label>}
          {!ABSTRACT && <><select className="input !w-auto" value={tag} onChange={e => setTag(e.target.value)}>
            {scenarios.map(s => <option key={s.tag} value={s.tag}>{s.tag}</option>)}
          </select>
          <Example className="w-full order-last">“default” — the saved run with the request of the AI Inverse Design module.</Example></>}
          {req && <span className="text-sm">Request ({modelName(d.model)}): {T3.map(t => <span key={t} className="chip-muted mono mr-1">{label(t)} = {req[t]} ± {tol?.[t]}</span>)}</span>}
        </div>
      </CardShell>
      <CardShell title="4.3.2 Summary of the Candidate DOE Recipes" info="Number of Candidate DOE recipes, Module 3 check, best probability of hitting all targets and the size of the candidate pool.">
        <div className={clsx('grid grid-cols-2 gap-3', ABSTRACT ? 'md:grid-cols-3' : 'md:grid-cols-5')}>
          <StatCard label="Candidate DOE recipes" value={d.batch.length} tone="brand" hint={`${d.config.k_bo} Bayesian Optimization + ${d.config.k_explore} exploration`}/>
          <StatCard label="Passed (Module 3 software check)" value={`${d.validation.filter((v: any) => v.pass).length} / ${d.batch.length}`} tone="warn"/>
          <StatCard label="Best probability of hitting all targets, P(hit)" value={`${Math.round(Math.max(...d.batch.map((r: any) => r.p_hit)) * 100)} %`}/>
          {!ABSTRACT && <StatCard label="Measured formulations meeting the request" value={d.config.n_measured_rows_meeting_request}/>}
          {!ABSTRACT && <StatCard label="Candidate pool (recipes scored)" value={`${d.config.pool_after_filters?.toLocaleString?.() ?? d.config.pool_after_filters}`} hint={`regime: ${d.config.regime}`}/>}
        </div>
      </CardShell>
      <SectionedTable title={`4.3.3 All Candidate DOE Recipes (${d.batch.length}) — Composition, Process and Predicted Properties`}
        info="One table with the three sections side by side. Use the slider or the section buttons to move left / right. The Excel file has the same columns with the same colours."
        cols={cols} rows={d.table.rows} rowKey={r => r['Candidate DOE ID']}
        names={{ ID: 'Candidate DOE', A: 'A · Composition', B: 'B · Process', C: 'C · Predicted Properties' }}
        exportUrl={{ xlsx: M4.doeCandidatesUrl('xlsx', tag), csv: M4.doeCandidatesUrl('csv', tag) }}
        note="Sorted by Priority. Predicted properties are model values with calibrated 90 % prediction interval, not laboratory results. Not approved for laboratory work."/>
      {!ABSTRACT && <CardShell title="4.3.4 Protocol and Standard Mapping Check of the Candidate DOE Recipes (Module 3)" info="Same Module 3 core files and wording as the Validation Protocol Engine.">
        <div className="space-y-3">
          <Callout tone="info" title="Exploration recipes are expected to miss the target">
            The exploration experiments were chosen where the model is least sure, not to hit the target, so “Target missed” is expected for them.
          </Callout>
          <Module3Overview results={d.validation} csvUrl={M4.doeValidationUrl(tag)} idLabel="Candidate DOE ID"
            title="Candidate DOE Recipes"/>
        </div>
      </CardShell>}
      <Detail>
      <CardShell defaultOpen={false} title="4.3.5 Composition Plots of the Candidate DOE Recipes" info="One plot per composition value.">
        <div className="auto-grid keep-width">{DOE_FORM.map((f, i) => fieldChart(f, [p.s1, p.s2, p.s3, p.s4, p.s1][i]))}</div>
      </CardShell>
      <CardShell defaultOpen={false} title="4.3.6 Process Plots of the Candidate DOE Recipes" info="One plot per process setting.">
        <div className="auto-grid keep-width">{DOE_PROC.map((f, i) => fieldChart(f, [p.s1, p.s2, p.s3, p.s4, p.s1, p.s2][i]))}</div>
      </CardShell>
      <CardShell defaultOpen={false} title="4.3.7 Predicted Properties Plots of the Candidate DOE Recipes" info="Predicted mean with calibrated 90 % prediction interval, probability of hitting the targets and uncertainty score.">
        <div className="space-y-4">
        <div className="auto-grid">
          {T3.map((t, i) => (
            <CardShell key={t} title={nameOf(t)} enlargeable info={`Bar = predicted mean; whisker = calibrated 90 % prediction interval; dark line = requested ${fmt(req?.[t], 2)} ${unitOf(t)}.`}>
              <ResponsiveContainer width="100%" height={CHART_H}>
                <BarChart data={barData} margin={{ top: 10, right: 8, left: 12, bottom: 24 }}>
                  <CartesianGrid stroke={p.grid} vertical={false}/>
                  <XAxis dataKey="id" {...axisProps(p)} tick={{ fill: p.axis, fontSize: 9 }} interval={0} label={xTitle('Candidate DOE ID', p.axis, -14)}/>
                  <YAxis {...axisProps(p)} tickFormatter={v => fmt(v, 1)} label={yTitle(`Predicted ${shortOf(t)} [${unitOf(t) || 'dimensionless'}]`, p.axis, -4)}/>
                  {req?.[t] !== undefined && <ReferenceLine y={req[t]} stroke={p.target} strokeWidth={2}/>}
                  <RTooltip formatter={(v: number) => fmt(v, 3)} labelFormatter={(_l, pl: any) => pl?.[0]?.payload?.full ?? ''}/>
                  <Bar dataKey={t} name="Predicted mean" fill={[p.s1, p.s2, p.s3][i]} radius={[3, 3, 0, 0]}>
                    <ErrorBar dataKey={`${t}_err`} width={6} stroke={p.axis} strokeWidth={1.2}/>
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </CardShell>))}
        </div>
        <div className="auto-grid">
          <CardShell title="Probability of Hitting All Targets, P(hit), and Uncertainty Score" enlargeable>
            <Legend items={[{ label: 'Probability of hitting all targets, P(hit)', color: p.s1, shape: 'square' }, { label: 'Uncertainty score', color: p.s2, shape: 'square' }]}/>
            <ResponsiveContainer width="100%" height={CHART_H}>
              <BarChart data={barData} margin={{ top: 10, right: 10, bottom: 24, left: 12 }} barGap={2}>
                <CartesianGrid stroke={p.grid} vertical={false}/>
                <XAxis dataKey="id" {...axisProps(p)} tick={{ fontSize: 12, fill: p.axis }} label={xTitle('Candidate DOE ID', p.axis, -14)}/>
                <YAxis {...axisProps(p)} label={yTitle('Probability or score [dimensionless]', p.axis, -4)}/>
                <RTooltip formatter={(v: number) => fmt(v, 3)}/>
                <Bar dataKey="p_hit" name="P(hit)" fill={p.s1} radius={[4, 4, 0, 0]}/>
                <Bar dataKey="unc" name="Uncertainty score" fill={p.s2} radius={[4, 4, 0, 0]}/>
              </BarChart>
            </ResponsiveContainer>
          </CardShell>
        </div>
        <Gallery paths={d.graphs} prefix="" start={0}/>
        </div>
      </CardShell>
      <CardShell defaultOpen={false} title="4.3.8 Laboratory Feedback Template" info="The CSV file the laboratory fills in with the measured results of the Candidate DOE recipes (used by 4.5)."
        onExportCSV={d.template ? () => downloadUrl(M4.fileUrl(d.template)) : undefined}>
        <div className="space-y-3">
          <div className="text-sm font-semibold">How to fill in the laboratory feedback template</div>
          <ol className="list-decimal ml-5 space-y-1 text-sm">{d.template_rules.map((r: string, i: number) => <li key={i}>{r}</li>)}</ol>
          <div className="text-sm font-semibold">Template preview (one row per Candidate DOE recipe and replicate)</div>
          <SimpleTable rows={humanRows(d.template_rows)} maxHeight="300px"/>
        </div>
      </CardShell>
      <Summary text={d.summary} title="4.3.9 Run Summary Report"/>
      </Detail>
      {ABSTRACT && d.template && <button className="btn-secondary btn-sm" onClick={() => downloadUrl(M4.fileUrl(d.template))}><Download size={14}/> Laboratory feedback template (CSV)</button>}
    </div>
  );
}

/* ---------- 4.4 ---------- */
function S44({ d }: { d: any }) {
  const p = usePalette();
  const reqs: string[] = Array.from(new Set(d.curves.map((r: any) => r.request)));
  const strategies: string[] = Array.from(new Set(d.curves.map((r: any) => r.strategy)));
  const [req, setReq] = useState(reqs[0]);
  const [metric, setMetric] = useState('test_min_r2_mean');
  const colors = [p.s1, p.s2, p.s3, p.s4];
  const data = useMemo(() => {
    const rows = d.curves.filter((r: any) => r.request === req);
    const byN: Record<number, any> = {};
    rows.forEach((r: any) => { byN[r.n_labelled] = { ...(byN[r.n_labelled] ?? { n: r.n_labelled }), [r.strategy]: r[metric] }; });
    return Object.values(byN).sort((a: any, b: any) => a.n - b.n);
  }, [d, req, metric]);
  const metrics: [string, string][] = [['test_min_r2_mean', 'Lowest test Coefficient of Determination (R²) of the 3 properties'], ['hits_acquired_mean', 'New recipes meeting the request [count]'],
    ['best_target_distance_mean', 'Best normalised distance to the request [dimensionless]'], ['test_mean_sigma_norm_mean', 'Mean normalised prediction uncertainty [training SD units]']];
  return (
    <div className="space-y-4">
      <div className="auto-grid">
      {!ABSTRACT && <CardShell title={`4.4.1 Learning Curves of the Selection Strategies (${modelName(d.model)})`} enlargeable info="Mean over 5 simulated runs. Each round adds 6 recipes chosen by the strategy."
        onExportCSV={() => downloadCSV(`learning_curves_${req}.csv`, data as any)}>
        <div className="flex flex-wrap gap-2 mb-2">
          <select className="input !w-auto !py-1 text-xs" value={req} onChange={e => setReq(e.target.value)}>{reqs.map(r => <option key={r} value={r}>{r === 'module2_request' ? 'Request of the AI Inverse Design module (6.5 MPa / 3.0 % / 60)' : r === 'rare_request' ? 'Rare request (few matching recipes)' : r}</option>)}</select>
          <select className="input !w-auto !py-1 text-xs" value={metric} onChange={e => setMetric(e.target.value)}>{metrics.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          <Example className="w-full">request “AI Inverse Design module” with “Lowest test R²” shows how fast each strategy reaches R² 0.88.</Example>
        </div>
        <Legend items={strategies.map((s, i) => ({ label: STRAT[s] ?? s, color: colors[i % 4], shape: 'line' as const }))}/>
        <ResponsiveContainer width="100%" height={CHART_H}>
          <LineChart data={data} margin={{ top: 10, right: 20, bottom: 24, left: 24 }}>
            <CartesianGrid stroke={p.grid} vertical={false}/>
            <XAxis dataKey="n" {...axisProps(p)} label={xTitle('Number of labelled recipes (training-set size)', p.axis, -14)}/>
            <YAxis {...axisProps(p)} domain={metric === 'test_min_r2_mean' ? [-1, 1] : ['auto', 'auto']} tickFormatter={v => fmt(v, 2)} allowDataOverflow label={yTitle(({ test_min_r2_mean: 'Lowest test R² [dimensionless]', hits_acquired_mean: 'New recipes meeting the request [count]', best_target_distance_mean: 'Best normalised distance [dimensionless]', test_mean_sigma_norm_mean: 'Mean uncertainty [training SD units]' } as Record<string, string>)[metric], p.axis, -6)}/>
            {metric === 'test_min_r2_mean' && <ReferenceLine y={0.88} stroke={p.good} strokeDasharray="4 3" label={{ value: 'R² 0.88', fill: p.good, fontSize: 12, position: 'insideBottomRight' }}/>}
            <RTooltip formatter={(v: number) => fmt(v, 3)}/>
            {strategies.map((s, i) => <Line key={s} dataKey={s} name={STRAT[s] ?? s} stroke={colors[i % 4]} strokeWidth={2} dot={{ r: 2.5 }}/>)}
          </LineChart>
        </ResponsiveContainer>
      </CardShell>}
      <CardShell defaultOpen={ABSTRACT} title={ABSTRACT ? '4.4.1 Summary of the Selection Strategies' : '4.4.2 Summary of the Selection Strategies'} info="Hybrid = Bayesian Optimization (BO) + uncertainty sampling; it reaches R² ≥ 0.88 in every run and finds about twice as many hits as random selection."
        onExportCSV={() => downloadCSV('strategy_summary.csv', d.strategy)}>
        <SimpleTable rows={humanRows(d.strategy)} maxHeight="320px" highlight={r => String(r['Selection Strategy']).startsWith('Hybrid') ? 'bg-emerald-50/70 dark:bg-emerald-900/20' : undefined}/>
      </CardShell>
      </div>
      <Detail><Gallery paths={d.graphs} prefix="4.4" start={3}/>
      <Summary text={d.summary} title={`4.4.${3 + d.graphs.length} Run Summary Report`}/></Detail>
    </div>
  );
}

/* ---------- 4.5 ---------- */
function S45({ d }: { d: any }) {
  const ex = d.api_example;
  const rOld = /Test R2 old: ([^\n]+)/.exec(d.summary)?.[1];
  const rNew = /Test R2 new: ([^\n]+)/.exec(d.summary)?.[1];
  return (
    <div className="space-y-4">
      <Callout tone="info" title="Dry run with synthetic data">Step 4.5 has only been tested with synthetic results so far; a dry run never changes the current model. Real laboratory results are entered in the laboratory feedback template (4.3.8) or the Feedback form of the Validation Protocol Engine (3.4). Model: {modelName(d.model)}.</Callout>
      <CardShell title="4.5.1 Summary of the Retraining" info="Current model version, number of synthetic feedback rows, test R² before and after retraining and whether the new model was promoted.">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <StatCard label="Current model version" value={versionName(ex?.output?.model_status?.current_version ?? 'Hybrid_v0')}/>
        <StatCard label="Synthetic feedback rows" value={d.synthetic.length}/>
        <StatCard label="Test R² before → after retraining" value={rOld && rNew ? `${rOld} → ${rNew}` : '—'} hint="Bending Strength, Loss on Ignition (LOI), American Foundry Society Grain Fineness Number (AFS GFN)"/>
        <StatCard label="Promoted to current model" value="No" tone="warn" hint="a dry run never promotes; real runs promote only if R² drops ≤ 0.02"/>
      </div>
      </CardShell>
      {!ABSTRACT && <CardShell title="4.5.2 Prediction Audit: Were the New Results Inside the 90 % Prediction Interval?" onExportCSV={() => downloadCSV('prediction_audit.csv', humanRows(d.audit))}>
        <SimpleTable rows={humanRows(d.audit)} maxHeight="320px"/>
      </CardShell>}
      <Detail><CardShell defaultOpen={false} title="4.5.3 Synthetic Feedback File (laboratory feedback template format)" onExportCSV={() => downloadCSV('synthetic_feedback.csv', humanRows(d.synthetic))}>
        <SimpleTable rows={humanRows(d.synthetic)} maxHeight="260px"/>
      </CardShell>
      <Summary text={d.summary} title="4.5.4 Run Summary Report"/></Detail>
    </div>
  );
}

export default function Autonomous() {
  const { session, setSession } = useSession();
  const { push } = useToasts();
  const { log } = useActivity();
  const [tab, setTabRaw] = useState('overview');
  const [seen, setSeen] = useState<Set<string>>(new Set(['overview']));
  const setTab = (k: string) => { setTabRaw(k); setSeen(v => new Set(v).add(k)); };
  const [o, setO] = useState<any>(null);
  const [sec, setSec] = useState<Record<string, any>>({});
  useEffect(() => { M4.overview().then(setO).catch(e => push('error', apiErr(e).message)); }, []); // eslint-disable-line
  useEffect(() => {
    if (tab !== 'overview' && tab !== '4.3' && tab !== '4.1' && !sec[tab]) M4.section(tab).then(r => setSec(s => ({ ...s, [tab]: r }))).catch(e => push('error', apiErr(e).message));
  }, [tab]); // eslint-disable-line
  const ack = async () => {
    try {
      const r = await M4.ack(session!.id); setSession(r.state);
      log('autonomous', 'Reviewed autonomous experiment results', 'success'); return true;
    } catch (e) { push('error', apiErr(e).message); return false; }
  };
  return (
    <div className="space-y-6">
      <PageBanner step="Module 4 of 5" title={ofMaterial('Autonomous Experiment')} sitemap={SITEMAP_4}
        brief={<>Saved study results: how sure the models are (4.2), the next experiments to run (4.3, with the laboratory template), which selection strategy learns fastest (4.4) and retraining with new results (4.5). Press <b>Dashboard</b> at the bottom when done.</>}
        right={<button className="btn bg-white/15 hover:bg-white/25 text-white btn-sm" onClick={() => downloadUrl(M4.zipUrl())}><FileArchive size={14}/> All results (ZIP)</button>}>
        Plans the next resin-coated sand (RCS) laboratory experiments and learns from their results, so that fewer experiments are needed to reach the requested
        properties. 4.2: each Forward model (Hybrid Ensemble, Large DNN, Wide DNN, Basic DNN) uses five networks trained with different random seeds, and conformal
        calibration turns their disagreement into a calibrated 90 % prediction interval. 4.3: from a pool of generated recipes it selects six
        Candidate DOE recipes (Design of Experiments) — four most likely to hit the request (Bayesian Optimization) and two where the model is
        least sure (exploration) — checks them with Module 3 and gives the laboratory feedback template. 4.4: a simulated closed loop compares
        four selection strategies. 4.5: laboratory results are checked and the model is retrained, and promoted only if it is not worse.
        All results shown are saved study results; nothing here is approved for laboratory work.
      </PageBanner>
      <StepMap steps={STEPS.map(s => ({ label: `${s.n} ${s.t}`, info: s.i, done: seen.has(s.k) && s.k !== tab }))}
        current={STEPS.findIndex(s => s.k === tab)} onJump={i => setTab(STEPS[i].k)}/>
      <div className="flex flex-wrap gap-1 border-b border-ink-200 dark:border-ink-800">
        {STEPS.map(s => (
          <button key={s.k} onClick={() => setTab(s.k)}
            className={clsx('px-4 py-2 text-sm font-medium border-b-2 -mb-px', tab === s.k ? 'border-brand-600 text-brand-700 dark:text-brand-300' : 'border-transparent text-ink-500 hover:text-ink-900 dark:hover:text-ink-100')}>
            {s.n} {s.t}</button>))}
      </div>
      {(() => { const st = STEPS.find(s => s.k === tab)!; return (
        <ModuleSection key={tab} n={st.n} title={st.t} info={st.i}>
          {!o ? <Loader2 className="animate-spin"/> :
            tab === 'overview' ? <Overview o={o}/> :
            tab === '4.3' ? <S43 scenarios={o.scenarios}/> :
            tab === '4.1' ? <S41 initial={session?.reverse?.variant ?? 'Hybrid'}/> :
            !sec[tab] ? <Loader2 className="animate-spin"/> :
            tab === '4.4' ? <S44 d={sec[tab]}/> : <S45 d={sec[tab]}/>}
        </ModuleSection>); })()}
      <PageFooter onBeforeNext={ack} nextLabel="Dashboard"/>
    </div>
  );
}
