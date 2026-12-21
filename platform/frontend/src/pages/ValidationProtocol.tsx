import { SITEMAP_3 } from '../components/sitemaps';
import { useEffect, useMemo, useState } from 'react';
import clsx from 'clsx';
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis } from 'recharts';
import {
  AlertTriangle, ClipboardCheck, Download, ExternalLink, FileArchive, FileText, FlaskConical, Loader2, Lock, Save,
  ShieldAlert, Sparkles, Trash2,
} from 'lucide-react';
import { Callout, CardShell, InfoTip, PageBanner, PageFooter, StatCard, StepCard, StepMap, ModuleSection } from '../components/common';
import { Legend, axisProps, fmt, usePalette, CHART_H } from '../components/charts';
import { downloadCSV, downloadUrl } from '../components/exports';
import { VPE, apiErr } from '../api/client';
import { useActivity, useSession, useToasts } from '../store/app';
import Module3Overview, { PassBadge, ProtocolView, Reason, StandardsView, StatusCell } from '../components/RecipeValidation';
import { RecommendedRecipeCard } from '../components/CandidateTable';
import { label, modelName, nameOf, profileName, resinName, sandName, unitOf, xTitle, yTitle } from '../labels';
import ThreeProtocols from '../components/ThreeProtocols';
import { ABSTRACT, Detail, Example, ofMaterial } from '../edition';

const SHORT: Record<string, string> = { bending_strength_MPa: nameOf('bending_strength_MPa'), loi_pct: nameOf('loi_pct'), afs_fn: nameOf('afs_fn') };
const STATUS_TONE: Record<string, string> = {
  REVIEW_REQUIRED: 'chip-warn', ASSUMED_NOT_LAB_APPROVED: 'chip-warn', SOP_REQUIRED: 'chip-fail',
  'TASK_3.2_PENDING': 'chip-brand', NO_LAB_DATA_YET: 'chip-muted', NOT_APPROVED: 'chip-fail',
};

// Measured values: physically possible limits (hard check, same as Module 1 cleaning and the
// server) and the range seen in the training data (soft notice only).
const MEAS_LIMIT: Record<string, [number, number]> = { bending_strength_MPa: [0.3, 25], loi_pct: [0.2, 10], afs_fn: [20, 200] };
const MEAS_SEEN: Record<string, [number, number]> = { bending_strength_MPa: [1.42, 10.17], loi_pct: [1.13, 4.2], afs_fn: [40.69, 107] };
const NUM_RE = /^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/;
function checkMeasured(k: string, raw: string | undefined, unit: string): { err?: string; warn?: string } {
  const txt = (raw ?? '').trim();
  if (!txt) return {};
  if (!NUM_RE.test(txt)) return { err: 'Enter a number only, e.g. 6.5 (use a dot for decimals).' };
  const v = Number(txt), lim = MEAS_LIMIT[k];
  if (!Number.isFinite(v)) return { err: 'Enter a finite number.' };
  if (lim && (v < lim[0] || v > lim[1])) return { err: `Out of range: allowed ${lim[0]} – ${lim[1]} ${unit}. Check the value.` };
  const seen = MEAS_SEEN[k];
  if (seen && (v < seen[0] || v > seen[1])) return { warn: `Accepted, but outside the range in the training data (${seen[0]} – ${seen[1]} ${unit}). Please double-check it.` };
  return {};
}

/** Abstract Edition: the laboratory settings are folded away (defaults are used). */
function SettingsWrap({ children }: { children: React.ReactNode }) {
  if (!ABSTRACT) return <>{children}</>;
  return (
    <details className="rounded-lg border border-ink-200 dark:border-ink-700 p-3 self-start">
      <summary className="cursor-pointer text-sm font-semibold text-brand-700 dark:text-brand-300">Laboratory settings (defaults: 1000 g sand, 3 replicates, 5 min mixing, 24 h at 25 °C) — change</summary>
      <div className="mt-3">{children}</div>
    </details>
  );
}

function Field({ label, req, err, children, hint, ex }: { label: string; req?: boolean; err?: string; children: React.ReactNode; hint?: string; ex?: React.ReactNode }) {
  return (
    <div>
      <label className="block text-sm font-semibold text-ink-900 dark:text-ink-100 mb-1">{label}{req && ' *'}</label>
      {children}
      {err ? <div className="text-xs text-rose-600 dark:text-rose-400 mt-1 font-medium">{err}</div>
        : hint ? <div className="text-xs text-ink-500 mt-1">{hint}</div> : null}
      {ex && <Example>{ex}</Example>}
    </div>
  );
}

export default function ValidationProtocol() {
  const { session, setSession } = useSession();
  const { push } = useToasts();
  const { log } = useActivity();
  const p = usePalette();
  const sid = session!.id;
  const [cands, setCands] = useState<any>(null);
  const [recipeId, setRecipeId] = useState('');
  const [settings, setSettings] = useState({ sand_batch_mass_g: '1000', replicate_count: '3', mix_minutes: '5', conditioning_C: '25', conditioning_hours: '24' });
  const [prot, setProt] = useState<any>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [showTxt, setShowTxt] = useState<'31' | '32' | null>(null);
  const today = new Date().toISOString().slice(0, 10);
  const blank = { sample_id: '', operator: '', test_date: today, replicate_no: '1', equipment_id: '', mode: 'DEMO_ASSUMED',
                  method_notes: '', comments: '', m: {} as Record<string, string> };
  const [form, setForm] = useState(blank);
  const [ferr, setFerr] = useState<Record<string, string>>({});
  const [m3, setM3] = useState<any>(null);
  const [rv, setRv] = useState({ reviewer: '', decision: 'REVISION_REQUIRED', reason: '', safe: false, equip: false, methods: false, upstream: false });
  const [rvErr, setRvErr] = useState('');
  useEffect(() => {
    if (!recipeId) return;
    setM3(null);
    VPE.m3detail(sid, recipeId).then(setM3).catch(e => push('error', apiErr(e).message));
  }, [recipeId, sid]); // eslint-disable-line

  const submitReview = async () => {
    setRvErr('');
    if (!rv.reviewer.trim()) { setRvErr('Reviewer name is required.'); return; }
    if (rv.decision !== 'APPROVED' && !rv.reason.trim()) { setRvErr('Reason / recommendations are mandatory for rejection or revision.'); return; }
    setBusy('review');
    try {
      const r = await VPE.review(sid, { recipe_id: recipeId, ...rv });
      setCands((c: any) => ({ ...c, candidates: c.candidates.map((x: any) => x.recipe_id === recipeId ? { ...x, validation: r.validation, reviews: r.reviews } : x) }));
      push('success', `Expert decision saved for ${recipeId}: ${cands.decisions[rv.decision]}.`);
      log('protocol', `Expert review ${recipeId}: ${cands.decisions[rv.decision]}`, 'success');
    } catch (e) { const x = apiErr(e); setRvErr(x.message); push('error', x.message, 9000); }
    finally { setBusy(null); }
  };

  useEffect(() => {
    VPE.candidates(sid).then(c => {
      setCands(c);
      setRecipeId(c.protocol?.recipe_id ?? c.default);
      if (c.protocol) VPE.protocol(sid).then(setProt).catch(() => {});
      else if (ABSTRACT && c.default) setAutoGen(c.default);   // Abstract Edition: write the protocol of the best recipe straight away
    }).catch(e => push('error', apiErr(e).message));
  }, [sid]); // eslint-disable-line
  const [autoGen, setAutoGen] = useState('');
  useEffect(() => { if (autoGen) { generate(autoGen, true); setAutoGen(''); } }, [autoGen]); // eslint-disable-line

  const settingErr = useMemo(() => {
    const e: Record<string, string> = {};
    const num = (k: keyof typeof settings, lo: number, hi: number, msg: string) => {
      const v = Number(settings[k]); if (settings[k].trim() === '' || Number.isNaN(v) || v < lo || v > hi) e[k] = msg;
    };
    num('sand_batch_mass_g', 1, 1000000, 'Enter a batch mass between 1 and 1,000,000 g.');
    num('replicate_count', 1, 20, 'Whole number between 1 and 20.');
    if (!Number.isInteger(Number(settings.replicate_count))) e.replicate_count = 'Whole number between 1 and 20.';
    num('mix_minutes', 0.1, 1000, 'Positive number of minutes.');
    num('conditioning_C', -50, 500, 'Enter a temperature in °C.');
    num('conditioning_hours', 0.1, 1000, 'Positive number of hours.');
    return e;
  }, [settings]);

  const generate = async (id: string = recipeId, quiet = false) => {
    if (!id) { push('error', 'Select a candidate recipe first.'); return; }
    if (Object.keys(settingErr).length) { push('error', 'Please correct the highlighted settings.'); return; }
    if (prot && prot.protocol.recipe_id !== id && prot.protocol.feedback.length &&
        !window.confirm('Generating a protocol for a different candidate recipe starts a new feedback list. Continue?')) return;
    setBusy('gen');
    try {
      const r = await VPE.generate(sid, { recipe_id: id, ...Object.fromEntries(Object.entries(settings).map(([k, v]) => [k, Number(v)])) });
      setProt(r); setSession(r.state); setRecipeId(id);
      if (!quiet) push('success', `Protocol ${r.protocol.p31.protocol_id} generated (3.1 draft + 3.2 standards mapping).`);
      log('protocol', `Generated ${r.protocol.p31.protocol_id}`, 'success');
    } catch (e) { push('error', apiErr(e).message); }
    finally { setBusy(null); }
  };

  const p31 = prot?.protocol?.p31, p32 = prot?.protocol?.p32;
  const feedback: any[] = prot?.protocol?.feedback ?? [];

  const measCheck = useMemo(() => Object.fromEntries((p31?.requested_tests ?? []).map((t: any) =>
    [t.property_key, checkMeasured(t.property_key, form.m[t.property_key], t.unit)])) as Record<string, { err?: string; warn?: string }>, [p31, form.m]);
  const measBad = Object.values(measCheck).some(c => c.err);

  const save = async () => {
    const e: Record<string, string> = {};
    if (!form.sample_id.trim()) e.sample_id = 'Required.';
    if (!form.operator.trim()) e.operator = 'Required.';
    if (!form.test_date) e.test_date = 'Required.';
    if (!form.replicate_no.trim()) e.replicate_no = 'Required.';
    p31.requested_tests.forEach((t: any) => {
      if (!(form.m[t.property_key] ?? '').trim()) e[`m_${t.property_key}`] = 'Required: enter the measured value.';
      else if (measCheck[t.property_key]?.err) e[`m_${t.property_key}`] = measCheck[t.property_key].err!;
    });
    if (Object.keys(e).length) { setFerr(e); push('error', measBad ? 'Some measured values are out of range. Correct the red fields before saving.' : 'Please fill in the highlighted fields.'); return; }
    setBusy('save');
    try {
      const r = await VPE.feedback(sid, {
        protocol_id: p31.protocol_id, sample_id: form.sample_id, operator: form.operator, test_date: form.test_date,
        replicate_no: form.replicate_no, equipment_id: form.equipment_id, mode: form.mode,
        method_notes: form.method_notes, comments: form.comments,
        measurements: Object.fromEntries(p31.requested_tests.map((t: any) => [t.property_key, form.m[t.property_key]])),
      });
      setProt((x: any) => ({ ...x, protocol: { ...x.protocol, feedback: r.feedback } }));
      setSession(r.state); setFerr({});
      setForm(f => ({ ...f, replicate_no: String(Number(f.replicate_no) + 1), m: {} }));
      push('success', `Feedback ${r.record.feedback_id} saved. MAPE ${fmt(r.record.mean_absolute_percentage_error_pct, 2)} % (comparison only, not a Passed / Failed decision).`, 7000);
      log('protocol', `Saved feedback ${r.record.feedback_id}`, 'success');
    } catch (err) {
      const x = apiErr(err, 'Could not save'); setFerr(x.fields); push('error', x.message, 8000);
    } finally { setBusy(null); }
  };
  const del = async (id: string) => {
    if (!window.confirm(`Delete feedback record ${id}?`)) return;
    try {
      const r = await VPE.deleteFeedback(sid, id);
      setProt((x: any) => ({ ...x, protocol: { ...x.protocol, feedback: r.feedback } })); setSession(r.state);
      push('info', 'Record deleted.');
    } catch (e) { push('error', apiErr(e).message); }
  };

  if (!cands) return <div className="flex items-center gap-2 text-ink-500"><Loader2 className="animate-spin" size={16}/> Loading…</div>;
  const selCand = cands.candidates.find((c: any) => c.recipe_id === recipeId);
  const inp = (k: string) => clsx('input', ferr[k] && 'input-invalid');
  const last = feedback[feedback.length - 1];

  return (
    <div className="space-y-8">
      <PageBanner step="Module 3 of 5" title={ofMaterial('Validation Protocol Engine')} sitemap={SITEMAP_3}
        brief={<>The protocols of the three best recipes are compared side by side; the protocol of the best one is already written. Pick another with <b>Use as Selected Candidate Recipe</b> if you prefer, then enter the measured values in 3.3 and save.</>}>
        Checks the resin-coated sand (RCS) candidate recipes from AI Inverse Design before any laboratory work and records what the laboratory measures.
        Three validation protocols (Protocol 1, 2 and 3) of three material recipes are shown side by side so the best one can be chosen for the laboratory.
        Every candidate recipe is checked by software against the common protocol (resin-family chemistry, recipe structure, original-data
        boundary, requested targets) and against the test-standard mapping (one direct test method per property: American Foundry Society,
        AFS 3306, AFS 5100, AFS 1105 + 1106; Korean Industrial Standards, KS, International Organization for Standardization, ISO, and
        ASTM International, ASTM, documents are supporting only). For the chosen Candidate Recipe it writes the laboratory protocol (weighing
        table, preparation steps, requested tests), stores the measured property values in the Expert Feedback Form (compared with the predicted values), and lets the materials expert
        approve or reject the candidate recipe in the Expert Review & Analysis Form. Software checks never replace expert approval.
      </PageBanner>

      <StepMap steps={ABSTRACT ? [
        { label: 'Three Validation Protocols', done: true, info: 'Compare the protocols of the three best recipes and pick one (its protocol is written at once).' },
        { label: '3.1 Protocol', done: !!p31, info: 'Resin-family protocol and weighing table of the selected recipe.' },
        { label: '3.2 Test Standards', done: !!p31, info: 'AFS test method of each property.' },
        { label: '3.3 Feedback', done: feedback.length > 0, info: 'Enter the measured values and save. One saved record unlocks Module 4.' },
        { label: '3.4 Expert Review', done: (selCand?.reviews ?? []).length > 0, info: 'Expert decision and laboratory release.' },
      ] : [
        { label: 'Overview of All Candidate Recipes', done: true, info: 'Module 3 software check of every candidate recipe: Overall software, Main reason, 3.1 Protocol, 3.2 Standard mapping, Expert review, Lab release.' },
        { label: 'Three Validation Protocols', done: true, info: 'Validation protocols of three material recipes (Protocol 1, 2 and 3) side by side: software check, predicted properties, weighing and test methods.' },
        { label: 'Selected Candidate Recipe', done: !!p31, info: 'Choose the candidate recipe and the laboratory settings, then press Generate Protocol.' },
        { label: '3.1 Protocols for Selected Property', done: !!p31, info: 'Laboratory protocol, protocol document and supporting documents of the selected candidate recipe.' },
        { label: '3.2 Test Standards for Selected Property', done: !!p31, info: 'Primary American Foundry Society (AFS) test method of each property.' },
        { label: '3.3 Expert Feedback Form', done: feedback.length > 0, info: 'Measured property values of the selected candidate recipe, compared with the predicted values. One saved record unlocks the Autonomous Experiment module.' },
        { label: '3.4 Expert Review & Analysis Form', done: (selCand?.reviews ?? []).length > 0, info: 'Automatic check (software), expert decision and laboratory release of the selected candidate recipe.' },
        { label: '3.5 Output Files', done: feedback.length > 0, info: 'All protocol, standards and feedback files as one ZIP file.' },
      ]}/>

      {!ABSTRACT && <ModuleSection n="" title="Overview of All Candidate Recipes"
        info="Module 3 software check (3.1 Protocol and 3.2 Standard mapping) of every candidate recipe from AI Inverse Design. Click a row to select it.">
          <Module3Overview results={cands.candidates.map((c: any) => c.validation)} csvUrl={VPE.validationCsvUrl(sid)}
            rank={Object.fromEntries(cands.candidates.map((c: any) => [c.recipe_id, c.rank]))}
            selected={recipeId} onSelect={id => setRecipeId(id)} title={`Candidate Recipes of the ${modelName(cands.variant)}`}/>
      </ModuleSection>}

      <ModuleSection n="" title="Three Validation Protocols of the Material Recipes (Protocol 1, 2 and 3)"
        info="The Module 3 validation protocol (3.1 protocol and 3.2 test-standard mapping) of three candidate material recipes, side by side. Choose the recipes, compare them, then press Use as Selected Candidate Recipe to continue with one of them.">
        <ThreeProtocols sid={sid} cands={cands} selected={recipeId}
          onUse={id => { if (ABSTRACT) { generate(id); document.getElementById('sec-selected')?.scrollIntoView({ behavior: 'smooth', block: 'start' }); return; }
            setRecipeId(id); push('info', `${id} is now the Selected Candidate Recipe. Press Generate Protocol below.`); document.getElementById('sec-selected')?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }}/>
      </ModuleSection>

      <ModuleSection n="" title={`Selected Candidate Recipe — ${recipeId}`} done={!!p31}
        info="The best-ranked candidate recipe that Passed is pre-selected. Generate Protocol writes the protocol document (3.1) and the supporting standards documents for this candidate recipe and these laboratory settings; press it again (Update Protocol) after changing the candidate recipe or a setting. It does not change the Module 2 results; saving feedback for a different candidate recipe starts a new feedback list, and Module 4 opens after the first saved feedback record.">
        <span id="sec-selected"/>
        <StepCard n="" title="Candidate Recipe and Laboratory Settings" status={p31 ? 'done' : 'active'}
          info="The laboratory settings are used for the weighing table and the protocol document; the laboratory confirms them.">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div>
            <label className="label">Candidate Recipe ID</label>
            <select className="input" value={recipeId} onChange={e => setRecipeId(e.target.value)}>
              {cands.candidates.map((c: any) => (
                <option key={c.recipe_id} value={c.recipe_id}>
                  Rank {c.rank} · {c.recipe_id} · {c.validation?.decision ?? '—'}{c.pareto_optimal ? ' · Pareto Front Rank 1' : ''} · {profileName(c.source_profile)} · {resinName(c.resin_family)}
                </option>))}
            </select>
            <Example>the pre-selected best-ranked recipe that Passed, e.g. “Rank 1 · {cands.default} · Passed”.</Example>
            {selCand && (
              <table className="w-full text-sm mt-3">
                <thead><tr className="text-xs text-ink-500"><th className="text-left py-1">Property</th><th className="text-right">Desired</th><th className="text-right">Predicted ({modelName(cands.variant)})</th><th className="text-right">Difference</th></tr></thead>
                <tbody>{Object.entries(cands.targets).map(([t, v]: any) => (
                  <tr key={t} className="border-t border-ink-100 dark:border-ink-800">
                    <td className="py-1.5">{label(t)}</td><td className="text-right mono">{Number(v).toFixed(3)}</td>
                    <td className="text-right mono">{Number(selCand.predicted[t]).toFixed(3)}</td>
                    <td className="text-right mono">{Math.abs(Number(selCand.predicted[t]) - Number(v)).toFixed(3)}</td></tr>))}</tbody>
              </table>)}
            {selCand && <div className="text-sm text-ink-500 mt-2 flex items-center gap-2 flex-wrap">Overall software: <PassBadge ok={!!selCand.validation?.pass}/>
              {profileName(selCand.source_profile)} · {resinName(selCand.resin_family)} · {sandName(selCand.sand)}
              {!selCand.validation?.pass && <span className="text-rose-600">— this candidate recipe Failed; a candidate recipe that Passed is recommended.</span>}</div>}
          </div>
          <SettingsWrap>
          <div className="grid grid-cols-2 gap-3">
            {([['sand_batch_mass_g', 'Sand Batch Mass [g]', '1000', '1000 g = a 1 kg laboratory batch'], ['replicate_count', 'Number of Replicates', '3', '3 specimens per test'],
               ['mix_minutes', 'Mixing Time [min]', '5', '5 minutes'], ['conditioning_C', 'Conditioning Temperature [°C]', '25', '25 °C (room temperature)'],
               ['conditioning_hours', 'Conditioning Time [h]', '24', '24 hours before testing']] as const).map(([k, l, ph, ex]) => (
              <div key={k}>
                <label className="label">{l}</label>
                <input className={clsx('input mono', settingErr[k] && 'input-invalid')} value={settings[k]} placeholder={`e.g. ${ph}`}
                       onChange={e => setSettings(s => ({ ...s, [k]: e.target.value }))}/>
                {settingErr[k] ? <div className="text-xs text-rose-600 mt-1">{settingErr[k]}</div> : <Example>{ex}</Example>}
              </div>))}
            <div className="flex items-end">
              <button className="btn-primary w-full justify-center" onClick={() => generate()} disabled={busy === 'gen'}
                title="Writes the protocol document (3.1) and the supporting standards documents of the selected candidate recipe with these laboratory settings. Press it again after changing the candidate recipe or a setting. It does not change Module 2 results.">
                {busy === 'gen' ? <Loader2 size={16} className="animate-spin"/> : <ClipboardCheck size={16}/>}
                {p31 ? 'Update Protocol' : 'Generate Protocol'}
              </button>
            </div>
          </div>
          </SettingsWrap>
        </div>
        </StepCard>
        {selCand && !ABSTRACT && <CardShell defaultOpen={false} title={`Selected Candidate Recipe ${selCand.recipe_id}: Composition and Process`}>
          <RecommendedRecipeCard r={selCand} sandKg={Number(settings.sand_batch_mass_g) / 1000 || 1} title="Selected Candidate Recipe"/></CardShell>}
      </ModuleSection>

      <ModuleSection n="3.1" title={`Protocols for Selected Property — ${recipeId}`} done={!!p31}
        info="Laboratory protocol of the selected candidate recipe (Module 3 core), the protocol document and the supporting standards documents.">
        <StepCard n="3.1.1" title="Laboratory Protocol of the Selected Candidate Recipe" status={p31 ? 'done' : 'active'}
          info="Resin-family protocol, weighing table, preparation steps, requested tests, quality-control plan, proposed process and screening notes (Module 3 core).">
          {m3 ? <ProtocolView d={m3}/> : <div className="flex items-center gap-2 text-ink-500"><Loader2 size={16} className="animate-spin"/> Loading protocol…</div>}
        </StepCard>
        {!p31 ? <Callout tone="info">Generate the protocol first: choose the candidate recipe in Selected Candidate Recipe and press Generate Protocol.</Callout> : (<>
          <StepCard n="3.1.2" title="Protocol Document" status="done"
            info="The protocol document of the selected candidate recipe with the laboratory settings: candidate recipe information, weighing, preparation steps, requested tests and the approval gate. Not an approved laboratory Standard Operating Procedure (SOP)."
            right={<div className="flex flex-wrap gap-1">
              <button className="btn-ghost btn-sm" onClick={() => setShowTxt(showTxt === '31' ? null : '31')}><FileText size={14}/> {showTxt === '31' ? 'Hide' : 'View'} text</button>
              <button className="btn-ghost btn-sm" onClick={() => downloadUrl(VPE.fileUrl(sid, 'p31_json'))}><Download size={14}/> JSON</button>
              <button className="btn-ghost btn-sm" onClick={() => downloadUrl(VPE.fileUrl(sid, 'p31_txt'))}><Download size={14}/> TXT</button>
              <button className="btn-ghost btn-sm" onClick={() => downloadUrl(VPE.fileUrl(sid, 'weighing_csv'))}><Download size={14}/> Weighing CSV</button>
            </div>}>
            {!ABSTRACT && <div className="rounded-xl bg-amber-50 border-l-4 border-amber-500 dark:bg-amber-900/20 p-4 mb-5">
              <span className="chip bg-amber-200 text-amber-900 dark:bg-amber-800 dark:text-amber-100 font-bold">NOT APPROVED FOR LABORATORY USE</span>
              <div className="text-sm mt-2 text-amber-900 dark:text-amber-100">
                Protocol <b className="mono">{p31.protocol_id}</b> · candidate <b className="mono">{p31.candidate_id}</b> · status <span className="mono">{p31.status}</span>
                <div className="text-xs mt-1">{p31.source_model}</div>
              </div>
            </div>}
            <div className="mb-5 rounded-xl border-2 border-rose-400 bg-rose-50 dark:bg-rose-900/20 p-4">
              <div className="flex items-center gap-2 font-bold text-rose-800 dark:text-rose-200"><Lock size={16}/> Release gate: BLOCKED FOR LAB EXECUTION</div>
              <p className="text-sm text-rose-900 dark:text-rose-100 mt-1">No physical preparation or testing should begin from this draft. A materials expert must confirm the recipe basis, material details, equipment, safety procedures, mixing / specimen / conditioning parameters and test methods (3.4 Expert Review & Analysis Form).</p>
            </div>
            {showTxt === '31' && <pre className="mb-5 p-4 rounded-lg bg-ink-900 text-ink-100 text-xs overflow-auto max-h-96 scroll-thin">{prot.txt31}</pre>}
            <Detail><div className="auto-grid">
              <CardShell title="A · Candidate Recipe Information" defaultOpen={false}>
                <table className="w-full text-sm"><tbody>
                  {Object.entries(p31.recipe).filter(([k]) => k !== 'process').map(([k, v]: any) => (
                    <tr key={k} className="border-b border-ink-100 dark:border-ink-800"><td className="py-1.5 text-ink-600 dark:text-ink-300 text-xs">{label(k)}</td>
                      <td className="py-1.5 text-right mono text-xs font-semibold">{fmt(v, 4)}</td></tr>))}
                  {Object.entries(p31.recipe.process).map(([k, v]: any) => (
                    <tr key={k} className="border-b border-ink-100 dark:border-ink-800"><td className="py-1.5 text-ink-600 dark:text-ink-300 text-xs">{label(k)}</td>
                      <td className="py-1.5 text-right mono text-xs font-semibold">{fmt(v, 4)}</td></tr>))}
                </tbody></table>
              </CardShell>
              <CardShell defaultOpen={false} title={`B · Illustrative Weighing (${fmt(p31.assumed_lab_settings.sand_batch_mass_g, 0)} g sand)`}
                info="Masses follow these bases: resin % of sand, hexa and additive % of resin. Calcium stearate is never weighed while its missing-data flag is 1."
                onExportCSV={() => downloadCSV('weighing.csv', p31.illustrative_weighing_table)}>
                <table className="w-full text-sm"><thead><tr className="text-xs text-ink-500"><th className="text-left py-1">Material</th><th className="text-right">Amount</th><th className="text-left pl-3">Status</th></tr></thead>
                  <tbody>{p31.illustrative_weighing_table.map((w: any) => (
                    <tr key={w.material} className="border-t border-ink-100 dark:border-ink-800">
                      <td className="py-1.5">{w.material}<div className="text-[10px] text-ink-500">{w.basis}</div></td>
                      <td className="py-1.5 text-right mono font-semibold whitespace-nowrap">{w.amount_g === null ? <span className="text-rose-600">not calculated</span> : `${Number(w.amount_g).toFixed(3)} g`}</td>
                      <td className="py-1.5 pl-3 whitespace-nowrap"><span className={w.status === 'DEMO_ONLY' ? 'chip-muted' : 'chip-fail'}>{w.status === 'DEMO_ONLY' ? 'demo only' : 'expert to confirm'}</span></td>
                    </tr>))}</tbody></table>
                <ResponsiveContainer width="100%" height={CHART_H}>
                  <BarChart layout="vertical" data={p31.illustrative_weighing_table.filter((w: any) => w.amount_g && w.material !== 'Sand')} margin={{ top: 8, right: 30, left: 18, bottom: 22 }}>
                    <XAxis type="number" {...axisProps(p)} label={xTitle('Mass to weigh [g]', p.axis, -14)}/><YAxis type="category" dataKey="material" width={110} {...axisProps(p)} label={yTitle('Material', p.axis, -10)}/>
                    <RTooltip formatter={(v: number) => `${fmt(v, 3)} g`}/><Bar dataKey="amount_g" fill={p.s1} radius={[0, 4, 4, 0]}/>
                  </BarChart>
                </ResponsiveContainer>
              </CardShell>
              <CardShell title="C · Preparation Steps" defaultOpen={false}>
                <ol className="relative border-l-2 border-ink-200 dark:border-ink-700 ml-3 space-y-4">
                  {p31.preparation_steps.map((s: any) => (
                    <li key={s.number} className="ml-5">
                      <span className="absolute -left-[13px] w-6 h-6 rounded-full bg-brand-600 text-white text-xs font-bold flex items-center justify-center">{s.number}</span>
                      <div className="flex flex-wrap items-center gap-2"><span className="font-semibold text-ink-900 dark:text-ink-50">{s.stage}</span>
                        <span className={STATUS_TONE[s.status] ?? 'chip-muted'}>{s.status}</span></div>
                      <p className="text-sm text-ink-700 dark:text-ink-300 mt-0.5">{s.instruction}</p>
                    </li>))}
                </ol>
              </CardShell>
              <CardShell title="D · Requested Tests" defaultOpen={false} info="Predictions are model values, not laboratory results; measured values are entered in 3.3 Expert Feedback Form.">
                <table className="w-full text-sm"><thead><tr className="text-xs text-ink-500"><th className="text-left py-1">Property</th><th className="text-right">Target</th><th className="text-right">Predicted</th><th className="text-right">Lab</th></tr></thead>
                  <tbody>{p31.requested_tests.map((t: any) => (
                    <tr key={t.property_key} className="border-t border-ink-100 dark:border-ink-800">
                      <td className="py-1.5">{t.name}<div className="text-[10px] text-ink-500">{t.unit}</div></td>
                      <td className="text-right mono">{t.target_assumed_or_requested === null ? <span className="text-ink-400">—</span> : Number(t.target_assumed_or_requested).toFixed(3)}</td>
                      <td className="text-right mono">{Number(t.model_predicted).toFixed(3)}</td>
                      <td className="text-right"><span className="chip-muted">pending</span></td></tr>))}</tbody></table>
              </CardShell>
              <CardShell title="E · Candidate Recipe Review Warnings" defaultOpen={false}>
                {p31.recipe_review_issues.length ? <ul className="space-y-2">{p31.recipe_review_issues.map((i: string, k: number) => (
                  <li key={k} className="flex gap-2 text-sm text-amber-900 dark:text-amber-100"><AlertTriangle size={15} className="shrink-0 mt-0.5 text-amber-600"/>{i}</li>))}</ul>
                  : <div className="text-sm text-ink-500">None.</div>}
              </CardShell>
              <CardShell title="F · Missing Real Laboratory Information" defaultOpen={false}>
                <ul className="list-disc ml-5 text-sm space-y-1 text-ink-700 dark:text-ink-300">{p31.missing_real_lab_details.map((m: string) => <li key={m}>{m}</li>)}</ul>
              </CardShell>
            </div></Detail>

          </StepCard>
          {!ABSTRACT && <StepCard n="3.1.3" title="Supporting Documents — Korean Industrial Standards (KS), International Organization for Standardization (ISO), ASTM International (ASTM)" status="done"
            info="KS, ISO and ASTM documents related to each requested property. They are supporting only: the primary methods are the AFS methods in 3.2."
            right={<div className="flex flex-wrap gap-1">
              <button className="btn-ghost btn-sm" onClick={() => setShowTxt(showTxt === '32' ? null : '32')}><FileText size={14}/> {showTxt === '32' ? 'Hide' : 'View'} text</button>
              <button className="btn-ghost btn-sm" onClick={() => downloadUrl(VPE.fileUrl(sid, 'p32_json'))}><Download size={14}/> JSON</button>
              <button className="btn-ghost btn-sm" onClick={() => downloadUrl(VPE.fileUrl(sid, 'p32_csv'))}><Download size={14}/> CSV</button>
              <button className="btn-ghost btn-sm" onClick={() => downloadUrl(VPE.fileUrl(sid, 'integrated_json'))}><Download size={14}/> Integrated JSON</button>
            </div>}>
            {showTxt === '32' && <pre className="mb-5 p-4 rounded-lg bg-ink-900 text-ink-100 text-xs overflow-auto max-h-96 scroll-thin">{prot.txt32}</pre>}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
              <StatCard label="Property names recognized" value={p32.property_name_coverage} tone="ok"/>
              <StatCard label="Verified direct test methods" value={p32.direct_method_candidate_coverage} tone="bad"/>
              <StatCard label="Review status" value="Expert review" hint={p32.standards_review_status}/>
              <StatCard label="Laboratory approved" value="No" tone="bad"/>
            </div>
            {!ABSTRACT && <CardShell title="KS / ISO / ASTM Documents per Property" defaultOpen={false}>
            <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
              {p32.standards_mappings.map((m: any) => (
                <div key={m.input} className="rounded-xl border border-ink-200 dark:border-ink-700 p-4 space-y-3">
                  <div><div className="font-semibold text-ink-900 dark:text-ink-50">{m.display_name}</div>
                    <div className="text-xs text-ink-500 mono">{m.input} · {m.unit}</div></div>
                  <div className="flex flex-wrap gap-1">
                    <span className="chip-fail">{m.mapping_status}</span>
                    {['ks', 'iso', 'astm'].map(b => <span key={b} className="chip-muted">{b.toUpperCase()}: {m[`${b}_status`].replace(/_/g, ' ').toLowerCase()}</span>)}
                  </div>
                  {[...m.supporting_standards.map((s: any) => ({ ...s, kind: 'Supporting (equipment spec only)' })),
                    ...m.reference_only.map((s: any) => ({ ...s, kind: 'Related — not selected (scope mismatch)' }))].map((s: any) => (
                    <div key={s.designation} className="text-xs rounded-lg bg-ink-50 dark:bg-ink-800/60 p-2">
                      <div className="flex items-center gap-1 font-semibold"><span className="chip-brand">{s.body}</span>{s.designation}
                        {s.source && <a href={s.source} target="_blank" rel="noreferrer" className="text-brand-600 ml-auto"><ExternalLink size={12}/></a>}</div>
                      <div className="text-ink-600 dark:text-ink-300 mt-0.5">{s.title}</div>
                      <div className="text-[10px] text-ink-500">{s.kind}. {s.notes}</div>
                    </div>))}
                  <div className="text-xs"><div className="font-semibold text-ink-700 dark:text-ink-200">Equipment to confirm</div>
                    <ul className="list-disc ml-4 text-ink-600 dark:text-ink-300">{m.equipment_to_confirm.map((x: string) => <li key={x}>{x}</li>)}</ul></div>
                  <div className="text-xs"><div className="font-semibold text-ink-700 dark:text-ink-200">Expert must provide</div>
                    <ul className="list-disc ml-4 text-ink-600 dark:text-ink-300">{m.required_expert_inputs.map((x: string) => <li key={x}>{x}</li>)}</ul></div>
                  <p className="text-xs text-ink-500 italic">{m.procedure_summary}</p>
                </div>))}
            </div>
            </CardShell>}
            <div className="mt-4"><Callout tone="warn">{p32.next_required_action} Do not substitute concrete / cement test standards for resin-coated foundry sand.</Callout></div>
          </StepCard>}
        </>)}
      </ModuleSection>

      <ModuleSection n="3.2" title={`Test Standards for Selected Property — ${recipeId}`} done={!!p31} defaultOpen={false}
        info="Each requested property is mapped to one direct test method of the American Foundry Society (AFS), with scope, procedure, equipment and software status.">
        <StepCard n="3.2.1" title="Primary Test Methods — American Foundry Society (AFS)" status={p31 ? 'done' : 'active'}
          info="Module 3 standard mapping (core/engine.py provisional_standard).">
          {m3 ? <StandardsView d={m3}/> : <div className="flex items-center gap-2 text-ink-500"><Loader2 size={16} className="animate-spin"/> Loading standards…</div>}
        </StepCard>
      </ModuleSection>

      <ModuleSection n="3.3" title={`Expert Feedback Form — ${recipeId}`} done={feedback.length > 0}
        info="Measured property values of the selected candidate recipe, compared with the predicted values.">
        {!p31 ? <Callout tone="info">Generate the protocol first: choose the candidate recipe in Selected Candidate Recipe and press Generate Protocol.</Callout> : (<>
          {!ABSTRACT && <Callout tone="info" title={`Linked to protocol ${p31.protocol_id} and candidate recipe ${p31.candidate_id}`}>
            This form belongs to the protocol (3.1) and the test standards (3.2) of the selected candidate recipe. Primary methods: AFS 3306 (Bending Strength),
            AFS 5100 (Loss on Ignition, LOI), AFS 1105 + 1106 (American Foundry Society Grain Fineness Number, AFS GFN); KS / ISO / ASTM documents are supporting only. Expert verification is pending.
          </Callout>}
            {ABSTRACT ? <Callout tone="warn">Demo measurements are for software testing only; they are not laboratory results.</Callout> :
            <div className="rounded-xl bg-amber-50 border-l-4 border-amber-500 dark:bg-amber-900/20 p-4">
              <span className="chip bg-amber-200 text-amber-900 dark:bg-amber-800 dark:text-amber-100 font-bold">DEMO MEASUREMENTS ARE NOT REAL LABORATORY RESULTS</span>
              <p className="text-sm mt-2 text-amber-900 dark:text-amber-100">The 3.1 protocol and 3.2 standard mapping are DRAFT, not expert-approved. Values saved in demo mode are for software testing only. A small prediction error is not a laboratory approval.</p>
            </div>}

          <StepCard n="3.3.1" title={ABSTRACT ? `Sample Information (test date ${form.test_date}, replicate ${form.replicate_no})` : 'Sample Information'} status={form.sample_id && form.operator ? 'done' : 'active'} info="Sample identifier, person entering the data, test date, replicate number, equipment and data source.">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <Field label="Sample ID" req err={ferr.sample_id} hint="Letters, digits, '.', '_' or '-'" ex={<span className="mono">RCS-LAB-2026-001</span>}>
                  <input className={inp('sample_id')} placeholder="e.g. DEMO-SAMPLE-001" value={form.sample_id} onChange={e => setForm(f => ({ ...f, sample_id: e.target.value }))}/></Field>
                <Field label="Entered by" req err={ferr.operator} ex="A. Researcher (the person who enters the results)">
                  <input className={inp('operator')} placeholder="e.g. A. Researcher" value={form.operator} onChange={e => setForm(f => ({ ...f, operator: e.target.value }))}/></Field>
                {!ABSTRACT && <><Field label="Test date" req err={ferr.test_date} ex={<>{today} (date of the measurement; not in the future)</>}>
                  <input type="date" max={today} className={inp('test_date')} value={form.test_date} onChange={e => setForm(f => ({ ...f, test_date: e.target.value }))}/></Field>
                <Field label="Replicate number" req err={ferr.replicate_no} ex="1 for the first specimen, 2 for the second …">
                  <input type="number" min={1} max={99} placeholder="e.g. 1" className={inp('replicate_no')} value={form.replicate_no} onChange={e => setForm(f => ({ ...f, replicate_no: e.target.value }))}/></Field>
                <Field label="Equipment ID (optional)" ex={<span className="mono">UTM-01</span>}>
                  <input className="input" placeholder="e.g. UTM-01" value={form.equipment_id} onChange={e => setForm(f => ({ ...f, equipment_id: e.target.value }))}/></Field></>}
                <Field label="Data source" hint={form.mode === 'REAL_LAB' ? 'Real laboratory results are accepted only after expert approval in 3.4 Expert Review & Analysis Form.' : undefined}
                  ex="Demo measurement for a software test; Real laboratory measurement for results from the laboratory">
                  <select className="input" value={form.mode} onChange={e => setForm(f => ({ ...f, mode: e.target.value }))}>
                    <option value="DEMO_ASSUMED">Demo measurement (software test)</option>
                    <option value="REAL_LAB">Real laboratory measurement</option>
                  </select></Field>
              </div>
          </StepCard>
          <StepCard n="3.3.2" title="Measured Property Values" status={!measBad && p31.requested_tests.every((t: any) => (form.m[t.property_key] ?? '').trim()) ? 'done' : 'active'} info="Enter one measured value per property; the predicted value of the protocol is shown next to it.">
              <p className="text-xs text-ink-500 mb-3">Predicted values come directly from the 3.1 protocol.</p>
              <div className="divide-y divide-ink-200 dark:divide-ink-800">
                {p31.requested_tests.map((t: any) => (
                  <div key={t.property_key} className="grid grid-cols-1 md:grid-cols-[1fr_1fr_110px] gap-3 py-3 items-start">
                    <div><div className="font-semibold text-ink-900 dark:text-ink-100">{t.name} [{t.unit}]</div>
                      <div className="text-xs text-ink-500">Predicted: <b className="mono">{fmt(t.model_predicted, 3)} {t.unit}</b></div></div>
                    <Field label={form.mode === 'DEMO_ASSUMED' ? 'Actual / demo' : 'Actual'} req
                      err={measCheck[t.property_key]?.err ?? ferr[`m_${t.property_key}`]}
                      hint={measCheck[t.property_key]?.warn ? undefined : MEAS_LIMIT[t.property_key] ? `Allowed range: ${MEAS_LIMIT[t.property_key][0]} – ${MEAS_LIMIT[t.property_key][1]} ${t.unit}` : undefined}
                      ex={<>{fmt(Number(t.model_predicted) * 1.03, 2)} {t.unit} (the value read from the test)</>}>
                      <input className={clsx('input', (measCheck[t.property_key]?.err || ferr[`m_${t.property_key}`]) && 'input-invalid !border-rose-500 !bg-rose-50 dark:!bg-rose-950/40 !ring-1 !ring-rose-500',
                                             !measCheck[t.property_key]?.err && measCheck[t.property_key]?.warn && '!border-amber-500 !bg-amber-50 dark:!bg-amber-950/30')}
                             aria-invalid={!!measCheck[t.property_key]?.err} inputMode="decimal" placeholder={`e.g. ${fmt(Number(t.model_predicted) * 1.03, 2)}`} value={form.m[t.property_key] ?? ''}
                             onChange={e => { const v = e.target.value; setForm(f => ({ ...f, m: { ...f.m, [t.property_key]: v } }));
                                              setFerr(x => { const { [`m_${t.property_key}`]: _drop, ...rest } = x; return rest; }); }}/>
                      {measCheck[t.property_key]?.warn && <div className="text-xs text-amber-700 dark:text-amber-400 mt-1 font-medium">{measCheck[t.property_key].warn}</div>}
                    </Field>
                    <div className="text-xs text-ink-500 pt-7 min-w-[96px] break-words">Unit<br/><b>{t.unit}</b></div>
                  </div>))}
              </div>
          </StepCard>
          {!ABSTRACT && <StepCard n="3.3.3" title="Testing Notes and Observations" status="optional" info="Testing method, conditions, observations and problems.">
              <div className="space-y-3">
                <Field label="Testing method / conditions note" ex="Bending test per AFS 3306; specimens conditioned 24 h at 25 °C"><textarea rows={2} className="input" placeholder="Demo settings or approved SOP details" value={form.method_notes} onChange={e => setForm(f => ({ ...f, method_notes: e.target.value }))}/></Field>
                <Field label="Observations / problems" ex="One specimen broke at the grip and was discarded."><textarea rows={2} className="input" placeholder="e.g. Simulated example only; no laboratory experiment performed." value={form.comments} onChange={e => setForm(f => ({ ...f, comments: e.target.value }))}/></Field>
              </div>
          </StepCard>}
          <StepCard n={ABSTRACT ? '3.3.3' : '3.3.4'} title="Saving of the Feedback Record and Comparison with the Predicted Values" status={feedback.length ? 'done' : 'active'} info="Saves one record and compares the entered values with the predicted values (comparison only, no acceptance decision).">
              <div className="flex flex-wrap items-center gap-3">
                <button className="btn bg-[#13294b] text-white hover:bg-[#0d1d36] font-semibold" onClick={save} disabled={busy === 'save' || measBad}
                  title={measBad ? 'Correct the out-of-range measured values (red fields in 3.3.2) first.' : undefined}>
                  {busy === 'save' ? <Loader2 size={16} className="animate-spin"/> : <Save size={16}/>}
                  Save {form.mode === 'DEMO_ASSUMED' ? 'demo' : 'laboratory'} feedback</button>
                {measBad && <span className="chip-fail"><ShieldAlert size={12}/> blocked: measured values in 3.3.2 are out of range</span>}
                {form.mode === 'REAL_LAB' && <span className="chip-fail"><ShieldAlert size={12}/> blocked until the protocol is expert-approved</span>}
              </div>
              {!ABSTRACT && <p className="text-xs text-ink-500 mt-2">Creates one JSON record and updates feedback_summary.csv. Final compliance, experimental reproducibility and Passed / Failed are intentionally not decided here.</p>}
          <div className="mt-4">
            {feedback.length > 0 && (
              <div className="auto-grid">
                <CardShell title={`Latest Comparison of Predicted and Entered Values — ${last.feedback_id}`} enlargeable
                  info="Model prediction vs the entered value for the latest record. Comparison only — no acceptance decision."
                  onExportCSV={() => downloadCSV(`${last.feedback_id}_comparison.csv`, last.measurements)}>
                  <div className="flex flex-wrap gap-2 mb-2">
                    <span className="chip-muted">Mean Absolute Percentage Error (MAPE) {fmt(last.mean_absolute_percentage_error_pct, 2)} %</span>
                    <span className="chip-warn">{last.acceptance_decision}</span>
                    <span className="chip-muted">{last.record_status}</span>
                  </div>
                  <Legend items={[{ label: 'model predicted', color: p.s1, shape: 'square' }, { label: last.mode === 'DEMO_ASSUMED' ? 'demo value' : 'measured', color: p.s2, shape: 'square' }]}/>
                  <div className="grid grid-cols-3 gap-2">
                    {last.measurements.map((m: any) => (
                      <div key={m.property_key}>
                        <ResponsiveContainer width="100%" height={CHART_H}>
                          <BarChart data={[{ name: 'Predicted', v: m.model_predicted }, { name: last.mode === 'DEMO_ASSUMED' ? 'Demo value' : 'Measured', v: m.actual_measured }]} margin={{ top: 16, right: 4, left: 8, bottom: 18 }}>
                            <CartesianGrid stroke={p.grid} vertical={false}/>
                            <XAxis dataKey="name" {...axisProps(p)} label={xTitle('Value source', p.axis, -10)}/>
                            <YAxis {...axisProps(p)} domain={[0, (mx: number) => +(mx * 1.15).toPrecision(2)]} tickFormatter={v => fmt(v, 1)} label={yTitle(`Value [${unitOf(m.property_key) || 'dimensionless'}]`, p.axis, 4)}/>
                            <RTooltip formatter={(v: number) => fmt(v, 3)}/>
                            <Bar dataKey="v" radius={[4, 4, 0, 0]} label={{ position: 'top', fontSize: 12, fill: p.axis, formatter: (v: number) => fmt(v, 2) }}>
                              {[p.s1, p.s2].map(c => <Cell key={c} fill={c}/>)}
                            </Bar>
                          </BarChart>
                        </ResponsiveContainer>
                        <div className="text-center text-xs"><b>{label(m.property_key)}</b><br/>|Δ| {fmt(m.absolute_error, 3)} {m.unit} ({fmt(m.absolute_percentage_error_pct, 2)} %)</div>
                      </div>))}
                  </div>
                </CardShell>
                <CardShell title={`Saved Feedback Records (${feedback.length})`}
                  onExportCSV={() => downloadUrl(VPE.fileUrl(sid, 'feedback_csv'))}>
                  <div className="overflow-auto max-h-[330px] scroll-thin">
                    <table className="min-w-full text-xs">
                      <thead className="bg-ink-50 dark:bg-ink-800 sticky top-0"><tr className="text-left">
                        <th className="px-2 py-2">Feedback ID</th><th className="px-2 py-2">Sample ID</th><th className="px-2 py-2">Replicate</th><th className="px-2 py-2">Date</th>
                        <th className="px-2 py-2">Mode</th><th className="px-2 py-2 text-right">Mean Absolute Percentage Error (MAPE) [%]</th><th/></tr></thead>
                      <tbody>{feedback.map(r => (
                        <tr key={r.feedback_id} className="border-t border-ink-100 dark:border-ink-800">
                          <td className="px-2 py-1.5 mono">{r.feedback_id}</td><td className="px-2 py-1.5">{r.sample_id}</td>
                          <td className="px-2 py-1.5">{r.replicate_no}</td><td className="px-2 py-1.5">{r.test_date}</td>
                          <td className="px-2 py-1.5"><span className="chip-muted">{r.mode}</span></td>
                          <td className="px-2 py-1.5 text-right mono">{fmt(r.mean_absolute_percentage_error_pct, 2)}</td>
                          <td className="px-2 py-1.5"><button className="text-rose-600" onClick={() => del(r.feedback_id)} title="Delete"><Trash2 size={13}/></button></td>
                        </tr>))}</tbody>
                    </table>
                  </div>
                </CardShell>
              </div>
            )}
            {feedback.length === 0 && <Callout tone="info">Save at least one feedback record to unlock the Autonomous Experiment tab.</Callout>}
          </div>
          </StepCard>
        </>)}
      </ModuleSection>

      <ModuleSection n="3.4" title={`Expert Review & Analysis Form for Selected Property — ${recipeId}`} done={(selCand?.reviews ?? []).length > 0}
        info="3.4.1 Automatic check (software), 3.4.2 expert decision (request changes, reject, approve for laboratory) and 3.4.3 laboratory release.">
        {!p31 ? <Callout tone="info">Generate the protocol first: choose the candidate recipe in Selected Candidate Recipe and press Generate Protocol.</Callout> : (<>
          <StepCard n="3.4.1" title="Automatic Check (Software)" status={selCand?.validation?.pass ? 'done' : 'active'}
            info="Checks the recipe values, the protocol and the test-standard mapping. It does not approve laboratory work.">
                <div className="flex flex-wrap gap-2 items-center text-sm mb-2">
                  Overall software: <StatusCell value={selCand?.validation?.decision}/> · 3.1 Protocol: <StatusCell value={selCand?.validation?.row?.['3.1 Protocol']}/>
                  · 3.2 Standard mapping: <StatusCell value={selCand?.validation?.row?.['3.2 Standard mapping']}/></div>
                {selCand?.validation?.pass ? <Callout tone="ok">Automatic check Passed. The candidate recipe is ready for expert review.</Callout>
                  : <div className="space-y-1.5 text-sm"><div className="font-semibold text-rose-700 dark:text-rose-300">Automatic check Failed — reasons:</div>
                      {(selCand?.validation?.reasons ?? []).map((x: any, i: number) => <Reason key={i} r={x}/>)}</div>}
          </StepCard>
          <StepCard n="3.4.2" title="Expert Decision" status={(selCand?.reviews ?? []).length ? 'done' : 'active'}
            info="Reviewer name, decision, reason and four confirmations. Approval needs a Passed automatic check and all four confirmations.">
                {(selCand?.reviews ?? []).length > 0 && (
                  <table className="w-full text-sm mb-4"><thead><tr className="text-left text-ink-500"><th className="py-1">Date</th><th>Reviewer</th><th>Decision</th><th>Reason</th></tr></thead>
                    <tbody>{selCand.reviews.map((r: any, i: number) => (
                      <tr key={i} className="border-t border-ink-100 dark:border-ink-800 align-top"><td className="py-1.5 mono text-xs">{r.timestamp}</td><td>{r.reviewer}</td>
                        <td><StatusCell value={r.decision === 'APPROVED' ? 'Approved' : r.decision_label}/></td><td>{r.reason}</td></tr>))}</tbody></table>)}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <Field label="Reviewer name" req ex="Dr. B. Expert (materials expert)"><input className="input" placeholder="e.g. Dr. B. Expert" value={rv.reviewer} onChange={e => setRv(v => ({ ...v, reviewer: e.target.value }))}/></Field>
                  <Field label="Decision" ex="Request changes when a setting must be confirmed; Approve only after a Passed check and all four confirmations">
                    <select className="input" value={rv.decision} onChange={e => setRv(v => ({ ...v, decision: e.target.value }))}>
                      {Object.entries(cands.decisions).map(([k, l]: any) => <option key={k} value={k}>{l}</option>)}
                    </select></Field>
                </div>
                <div className="mt-3"><Field label="Reason / recommendations (mandatory for rejection or revision)" req={rv.decision !== 'APPROVED'}
                  ex="Please confirm the coating temperature and the hexamine supplier before laboratory trials.">
                  <textarea rows={3} className="input" value={rv.reason} placeholder="e.g. Please confirm the factory process settings." onChange={e => setRv(v => ({ ...v, reason: e.target.value }))}/></Field></div>
                <Example>tick each box only after you have checked that item yourself.</Example>
                <div className="mt-3 grid grid-cols-1 md:grid-cols-2 gap-2">
                  {Object.entries(cands.review_checks).map(([k, l]: any) => (
                    <label key={k} className="flex items-start gap-2 text-sm cursor-pointer"><input type="checkbox" className="mt-1" checked={(rv as any)[k]} onChange={e => setRv(v => ({ ...v, [k]: e.target.checked }))}/>{l}</label>))}
                </div>
                {rvErr && <div className="mt-3"><Callout tone="bad">{rvErr}</Callout></div>}
                <button className="btn-primary mt-4" onClick={submitReview} disabled={busy === 'review'}>
                  {busy === 'review' ? <Loader2 size={16} className="animate-spin"/> : <ClipboardCheck size={16}/>} Record expert decision</button>
          </StepCard>
          <StepCard n="3.4.3" title="Laboratory Release" status={selCand?.validation?.row?.['Lab release'] === 'Released' ? 'done' : 'active'}
            info="Released only when the automatic check Passed and the expert approved the Candidate Recipe.">
                {selCand?.validation?.row?.['Lab release'] === 'Released'
                  ? <Callout tone="ok">Released for laboratory work. The software check Passed and the expert approved this candidate recipe.</Callout>
                  : <Callout tone="warn" title="Not released for laboratory work yet.">
                      {!selCand?.validation?.pass && 'The automatic check (software) has not Passed. '}
                      {!(selCand?.reviews ?? []).some((r: any) => r.decision === 'APPROVED') && 'No expert approval is recorded.'}</Callout>}
          </StepCard>
        </>)}
      </ModuleSection>

      <ModuleSection n="3.5" title="Output Files of the Validation Protocol Engine" done={feedback.length > 0}
        info="3.1 protocol JSON / TXT / weighing CSV, 3.2 mapping JSON / CSV / TXT, integrated protocol, 3.4 feedback records and feedback_summary.csv.">
        {!p31 ? <Callout tone="info">Generate the protocol first: choose the candidate recipe in Selected Candidate Recipe and press Generate Protocol.</Callout> : (
          <div className="card flex flex-wrap items-center gap-3">
            <FileArchive size={18} className="text-brand-600"/>
            <div className="text-sm"><b>All Validation Protocol Engine outputs</b><div className="text-xs text-ink-500">3.1 protocol JSON / TXT / weighing CSV, supporting standards JSON / CSV / TXT, integrated protocol, 3.3 feedback records and feedback_summary.csv</div></div>
            <button className="btn-primary btn-sm ml-auto" onClick={() => downloadUrl(VPE.fileUrl(sid, 'all'))}><Download size={14}/> Download ZIP</button>
          </div>
        )}
      </ModuleSection>
      <PageFooter/>
    </div>
  );
}
