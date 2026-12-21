import { SITEMAP_1 } from '../components/sitemaps';
import { useCallback, useEffect, useRef, useState } from 'react';
import clsx from 'clsx';
import {
  Bar, BarChart, CartesianGrid, ErrorBar, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis,
} from 'recharts';
import {
  Download, FileArchive, Loader2, Play, RefreshCw, Sparkles, Trash2, Upload, Wand2, X, Check, Factory, BookOpen, Merge,
  Target as TargetIcon, AlertTriangle,
} from 'lucide-react';
import Dropzone from '../components/Dropzone';
import DataTable from '../components/DataTable';
import { Callout, CardShell, PageFooter, StatCard, StepCard, Tooltip, PageBanner, StepMap, type MapStep, ModuleSection } from '../components/common';
import { BoxPlot, Heatmap, Legend, SimpleTable, axisProps, fmt, usePalette, CHART_H } from '../components/charts';
import { downloadCSV, downloadUrl } from '../components/exports';
import { DS, apiErr } from '../api/client';
import { label as fullLabel, nameOf, xTitle, yTitle } from '../labels';
import { useActivity, useSession, useToasts } from '../store/app';
import type { CleanResult, MergeReport, PageData, SessionState, TargetCandidate, Validation } from '../types';
import RawCleanCompare, { GROUPS } from '../components/RawCleanCompare';
import { ABSTRACT, Detail, Example, ofMaterial } from '../edition';

type Kind = 'factory' | 'literature';

/* ------------------------------------------------------------------------- */
/* Validation report                                                          */
/* ------------------------------------------------------------------------- */
function ValidationReport({ v }: { v: Validation }) {
  return (
    <div className="space-y-2 mt-4">
      {v.ok
        ? <Callout tone="ok" title="File structure looks correct">
            {v.rows} rows × {v.cols} columns; all {v.expected_cols} required columns present
            {v.total_missing ? `; ${v.total_missing.toLocaleString()} empty cells (handled in cleaning / imputation).` : '; no empty cells.'}
          </Callout>
        : <Callout tone="bad" title="This file cannot be cleaned yet">
            <ul className="list-disc ml-4 space-y-0.5">{v.errors.map((e, i) => <li key={i}>{e}</li>)}</ul>
            <div className="mt-1 text-xs">Fix the file and upload it again.</div>
          </Callout>}
      {v.warnings.length > 0 && (
        <Callout tone="warn" title="Notes">
          <ul className="list-disc ml-4 space-y-0.5">{v.warnings.map((e, i) => <li key={i}>{e}</li>)}</ul>
        </Callout>
      )}
      {!ABSTRACT && v.missing_cells.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-brand-700 dark:text-brand-300">Empty cells per column ({v.missing_cells.length} columns)</summary>
          <div className="mt-2"><SimpleTable rows={v.missing_cells} maxHeight="220px" digits={2}/></div>
        </details>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------------- */
/* First 5 uploaded rows split into Composition / Process / Properties         */
/* ------------------------------------------------------------------------- */
function RawSections({ sid, name, version }: { sid: string; name: string; version: number }) {
  const [data, setData] = useState<PageData | null>(null);
  const [g, setG] = useState('composition');
  useEffect(() => { DS.preview(sid, name, 1, 5).then(setData).catch(() => setData(null)); }, [sid, name, version]);
  if (!data) return null;
  const grp = GROUPS.find(x => x.key === g)!;
  const id = data.columns.find(c => c === 'formulation_id') ?? data.columns[0];
  const cols = data.columns.filter(c => grp.test(c));
  const rows = data.rows.slice(0, 5).map(r => Object.fromEntries([[ 'Formulation ID', r[id] ], ...cols.map(c => [fullLabel(c), r[c] ?? null])]));
  return (
    <CardShell title={`First ${Math.min(5, data.rows.length)} Uploaded Rows by Group: Composition, Process and Properties (before cleaning)`}
      info="A quick look at the raw file, split into composition, process and measured properties. Empty cells are shown as —.">
      <div className="inline-flex rounded-lg border border-ink-200 dark:border-ink-700 p-0.5 mb-2">
        {GROUPS.map(x => (
          <button key={x.key} onClick={() => setG(x.key)} className={clsx('px-3 py-1 text-xs rounded-md', g === x.key ? 'bg-brand-600 text-white' : 'text-ink-500')}>
            {x.title} ({data.columns.filter(x.test).length})</button>))}
      </div>
      {cols.length ? <SimpleTable rows={rows as any} digits={4}/> : <div className="text-sm text-ink-500">No {grp.title.toLowerCase()} columns in this file.</div>}
    </CardShell>
  );
}

/* ------------------------------------------------------------------------- */
/* Paged preview with hide / show columns                                     */
/* ------------------------------------------------------------------------- */
function Preview({ sid, names, version }: { sid: string; names: { key: string; label: string }[]; version: number }) {
  const [which, setWhich] = useState(names[names.length - 1].key);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<PageData | null>(null);
  const [loading, setLoading] = useState(false);
  const { push } = useToasts();
  useEffect(() => { setWhich(names[names.length - 1].key); setPage(1); }, [names.length]); // eslint-disable-line
  const load = useCallback(async (p = page) => {
    setLoading(true);
    try { setData(await DS.preview(sid, which, p, 25)); }
    catch (e) { push('error', apiErr(e, 'Could not load preview').message); }
    finally { setLoading(false); }
  }, [sid, which, page, push]);
  useEffect(() => { load(page); }, [which, page, version]); // eslint-disable-line
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {names.length > 1 && (
          <div className="inline-flex rounded-lg border border-ink-200 dark:border-ink-700 p-0.5 bg-ink-50 dark:bg-ink-800">
            {names.map(n => (
              <button key={n.key} onClick={() => { setWhich(n.key); setPage(1); }}
                className={clsx('px-3 py-1 text-xs rounded-md font-medium',
                  which === n.key ? 'bg-white dark:bg-ink-900 shadow text-brand-700 dark:text-brand-300' : 'text-ink-500')}>
                {n.label}
              </button>))}
          </div>
        )}
        <button onClick={() => { load(page); push('info', 'Preview refreshed.', 1500); }} className="btn-ghost btn-sm ml-auto">
          {loading ? <Loader2 size={14} className="animate-spin"/> : <RefreshCw size={14}/>} Refresh
        </button>
      </div>
      {data && <DataTable columns={data.columns} rows={data.rows} total={data.total} page={data.page}
                          pageSize={data.page_size} onPage={setPage}/>}
    </div>
  );
}

/* ------------------------------------------------------------------------- */
/* Cleaning result                                                            */
/* ------------------------------------------------------------------------- */
function CleanSummary({ r, kind, sid }: { r: CleanResult; kind: Kind; sid: string }) {
  const p = usePalette();
  return (
    <div className="space-y-4 mt-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <StatCard label="Rows before" value={r.rows_before}/>
        <StatCard label="Rows after" value={r.rows} tone={r.rows < r.rows_before ? 'warn' : 'ok'}/>
        <StatCard label="Empty cells before" value={r.missing_before.toLocaleString()}/>
        <StatCard label="Empty cells after" value={r.missing_after.toLocaleString()} hint={kind === 'literature' ? 'filled at the merge step' : undefined}/>
      </div>
      {!ABSTRACT && <CardShell defaultOpen={false} title="Data Cleaning Results" info="Every rule applied, how many rows / values it affected and why."
        onExportCSV={() => downloadCSV(`${kind}_data_cleaning_results.csv`, r.log)}>
        <SimpleTable rows={r.log} labels={{ step: 'Rule', count: 'Count', note: 'Note' }}
          highlight={row => String(row.note).startsWith('SKIPPED') ? 'bg-amber-50/70 dark:bg-amber-900/10' : undefined}/>
      </CardShell>}
      <Detail><div className="auto-grid">
        <CardShell defaultOpen={false} title="Values Set Empty by Cleaning" info="Values removed because they were outside physical limits or extreme outliers. They are re-estimated by MissForest at the merge step."
          onExportCSV={r.removed.length ? () => downloadCSV(`${kind}_values_set_empty.csv`, r.removed) : undefined}>
          {r.removed.length ? <SimpleTable rows={r.removed} maxHeight="240px"/> : <div className="text-sm text-ink-500">None.</div>}
        </CardShell>
        <CardShell defaultOpen={false} title="Empty Cells per Column Before and After Cleaning" enlargeable
          onExportCSV={r.missing_by_column.length ? () => downloadCSV(`${kind}_missing_before_after.csv`, r.missing_by_column) : undefined}>
          {r.missing_by_column.length === 0 ? <div className="text-sm text-ink-500">No empty cells.</div> : (
            <>
              <Legend items={[{ label: 'before cleaning', color: p.s1, shape: 'square' }, { label: 'after cleaning', color: p.s2, shape: 'square' }]}/>
              <ResponsiveContainer width="100%" height={CHART_H} className="compact-ticks">
            <BarChart data={r.missing_by_column} layout="vertical" margin={{ top: 6, right: 16, bottom: 22, left: 12 }} barGap={2}>
              <CartesianGrid stroke={p.grid} horizontal={false}/>
              <XAxis type="number" {...axisProps(p)}  label={xTitle('Empty cells [count]', p.axis, -14)}/>
              <YAxis type="category" dataKey="column" width={210} interval={0} {...axisProps(p)} tick={{ fontSize: 11, fill: p.axis }} tickFormatter={nameOf} label={yTitle('Data column', p.axis, -8)}/>
                  <RTooltip/>
                  <Bar dataKey="before" name="before cleaning" fill={p.s1} radius={[0, 4, 4, 0]}/>
                  <Bar dataKey="after" name="after cleaning" fill={p.s2} radius={[0, 4, 4, 0]}/>
                </BarChart>
              </ResponsiveContainer>
            </>
          )}
        </CardShell>
      </div></Detail>
      <button className="btn-secondary btn-sm" onClick={() => downloadUrl(DS.fileUrl(sid, `${kind}_clean.csv`))}>
        <Download size={14}/> Download cleaned {kind} data (CSV)
      </button>
    </div>
  );
}

/* ------------------------------------------------------------------------- */
/* One data source block: upload -> preview -> clean                         */
/* ------------------------------------------------------------------------- */
function SourceBlock({ kind, sec }: { kind: Kind; sec: string }) {
  const { session, setSession } = useSession();
  const { push } = useToasts();
  const { log } = useActivity();
  const [busy, setBusy] = useState<string | null>(null);
  const [validation, setValidation] = useState<Validation | null>(null);
  const [clean, setClean] = useState<CleanResult | null>(null);
  const [version, setVersion] = useState(0);
  const sid = session!.id;
  const st = session!.data[kind] as SessionState['data']['literature'];
  const factoryCleaned = session!.data.factory.cleaned;
  const locked = kind === 'literature' && !factoryCleaned;
  const jobRunning = session!.job?.status === 'running';

  useEffect(() => {
    if (st.cleaned && !clean) DS.cleanResult(sid, kind).then(r => setClean(r.result)).catch(() => {});
    if (!st.cleaned) setClean(null);
    if (!st.uploaded) setValidation(null);
  }, [st.cleaned, st.uploaded]); // eslint-disable-line

  const upload = async (f: File, slot: 'factory' | 'literature' | 'quality' = kind) => {
    setBusy(slot);
    try {
      const r = await DS.upload(sid, slot, f);
      setSession(r.state);
      if (r.validation) setValidation(r.validation);
      setClean(null); setVersion(v => v + 1);
      if (ABSTRACT && slot !== 'quality' && r.validation?.ok) {      // Abstract Edition: clean straight away
        push('success', `${f.name}: ${r.validation.rows} rows × ${r.validation.cols} columns uploaded — cleaning it now…`);
        log('data', `Uploaded ${slot} file ${f.name}`, 'success');
        setBusy('clean'); await cleanNow(); return;
      }
      if (slot === 'quality') { push('success', `Extraction-quality file "${f.name}" attached; clean the literature data again.`); }
      else if (r.validation?.ok) push('success', `${f.name}: ${r.validation.rows} rows × ${r.validation.cols} columns uploaded.`);
      else push('error', `${f.name} has validation errors — see the report below.`);
      log('data', `Uploaded ${slot} file ${f.name}`, r.validation?.ok === false ? 'error' : 'success');
    } catch (e) { push('error', apiErr(e, 'Upload failed').message); }
    finally { setBusy(null); }
  };
  const remove = async (slot: string) => {
    if (!window.confirm(slot === 'factory'
      ? 'Remove the factory data? Everything after it (literature, merge, targets and later tabs) will be cleared.'
      : 'Remove this file? The merge and later steps will be cleared.')) return;
    try {
      const r = await DS.remove(sid, slot);
      setSession(r.state); setValidation(null); setClean(null);
      push('info', 'File removed.');
    } catch (e) { push('error', apiErr(e).message); }
  };
  const runClean = async () => { setBusy('clean'); await cleanNow(); };
  const cleanNow = async () => {
    try {
      const r = await DS.clean(sid, kind);
      setSession(r.state); setClean(r.result); setVersion(v => v + 1);
      push('success', `${kind === 'factory' ? 'Factory' : 'Literature'} data cleaned: ${r.result.rows_before} → ${r.result.rows} rows.`);
      log('data', `Cleaned ${kind} data`, 'success');
    } catch (e) { push('error', apiErr(e, 'Cleaning failed').message); }
    finally { setBusy(null); }
  };

  const title = kind === 'factory' ? 'Factory Data' : 'Literature Data';
  const valid = st.uploaded && (validation ? validation.ok : st.valid);

  return (
    <ModuleSection n={sec} title={kind === 'factory' ? 'Factory Data (required)' : 'Literature Data (optional)'} done={st.cleaned}
      info={kind === 'factory'
        ? 'Plant measurements, one row per formulation. This dataset is mandatory: upload it, check it and clean it.'
        : 'Values from patents and papers. Optional: you can continue with factory data only. Its empty cells are filled with help from the cleaned factory data at the merge step (1.3).'}>
      {/* Upload */}
      <StepCard n={`${sec}.1`} title={`${title} Upload`}
        status={locked ? 'locked' : st.uploaded && valid ? 'done' : kind === 'literature' ? 'optional' : 'active'}
        info={kind === 'factory'
          ? 'CSV or Excel file with the 33 standard columns (formulation_id, source flags, 15 component, 8 process and 3 property columns).'
          : 'Same 33 columns as the factory file, source_provenance = literature.'}
        right={st.uploaded ? (
          <button onClick={() => remove(kind)} className="btn-ghost btn-sm text-rose-600" disabled={jobRunning}>
            <Trash2 size={14}/> Remove
          </button>) : undefined}>
        {locked ? (
          <Callout tone="info">Clean the factory data first (step 1.1.3 Factory Data Cleaning). Literature cleaning uses the cleaned factory data.</Callout>
        ) : !st.uploaded ? (
          <div>
          <Dropzone onFile={f => upload(f)} busy={busy === kind} invalid={kind === 'factory' && !st.uploaded && false}
                    hint={`CSV or XLSX · ${kind} data with the 33 standard columns`}/>
          <Example>{kind === 'factory'
            ? <>drag <span className="mono">factory_rcs_data.csv</span> here (or click to browse). One row per formulation with the 33 standard columns, e.g. <span className="mono">formulation_id = F-001, resin_pct = 2.5, hexa_pct_of_resin = 15, bending_strength_MPa = 6.4, loi_pct = 2.9, afs_fn = 58</span>.</>
            : <>drag <span className="mono">literature_rcs_data.xlsx</span> here. Same 33 columns, with <span className="mono">source_provenance = literature</span>; empty cells are allowed (they are filled at step 1.3).</>}</Example>
          </div>
        ) : (
          <div>
            <div className="flex flex-wrap items-center gap-3 p-3 rounded-lg bg-ink-50 dark:bg-ink-800/60">
              <span className={clsx('w-2 h-2 rounded-full', valid ? 'bg-emerald-500' : 'bg-rose-500')}/>
              <span className="font-medium text-sm text-ink-900 dark:text-ink-100">{st.file?.name}</span>
              <span className="chip-muted mono">{st.file?.rows} rows × {st.file?.cols} cols</span>
              <label className={clsx('btn-ghost btn-sm ml-auto cursor-pointer', jobRunning && 'pointer-events-none opacity-50')}>
                <Upload size={14}/> Replace file
                <input type="file" accept=".csv,.xlsx" className="hidden"
                       onChange={e => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = ''; }}/>
              </label>
            </div>
            {validation && <ValidationReport v={validation}/>}
            {kind === 'literature' && !ABSTRACT && (
              <div className="mt-4 p-3 rounded-lg border border-dashed border-ink-300 dark:border-ink-700">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="font-medium text-ink-900 dark:text-ink-100">Extraction-quality file</span>
                  <span className="chip-muted">optional</span>
                  <Tooltip text="The raw patent-extraction table (literature_rcs_dataset.csv with lit_id, source_id, quality_status, tensile and flow values). With it, cleaning rule A1 keeps only High / Medium quality rows and rule A4 removes duplicates from the same patent. Without it both rules are skipped and identical recipes are averaged at the merge step.">
                    <span className="text-xs text-brand-700 dark:text-brand-300 underline decoration-dotted cursor-help">what is this?</span>
                  </Tooltip>
                  <Example className="w-full order-last">attach <span className="mono">literature_rcs_dataset.csv</span> (columns lit_id, source_id, quality_status = High / Medium / Low, tensile and flow values) to enable rules A1 and A4.</Example>
                  {st.quality_file ? (
                    <>
                      <span className="chip-ok">{st.quality_file.name}</span>
                      <button className="btn-ghost btn-sm text-rose-600" onClick={() => remove('quality')}><X size={12}/> Remove</button>
                    </>
                  ) : (
                    <label className="btn-secondary btn-sm cursor-pointer ml-auto">
                      {busy === 'quality' ? <Loader2 size={14} className="animate-spin"/> : <Upload size={14}/>} Attach
                      <input type="file" accept=".csv,.xlsx" className="hidden"
                             onChange={e => { const f = e.target.files?.[0]; if (f) upload(f, 'quality'); e.target.value = ''; }}/>
                    </label>
                  )}
                </div>
              </div>
            )}
          </div>
        )}
      </StepCard>

      {/* Preview */}
      {st.uploaded && !ABSTRACT && (
        <StepCard n={`${sec}.2`} title={`${title} Preview`} status="done"
          info="Inspect every column. Click a column chip to hide / show it. Switch between the uploaded and the cleaned version after cleaning.">
          <div className="space-y-3">
          <RawSections sid={sid} name={`${kind}_raw`} version={version}/>
          <Detail><CardShell defaultOpen={false} title={`All Columns of the ${title} (${st.cleaned ? 'uploaded and cleaned' : 'uploaded'})`}>
          <Preview sid={sid} version={version}
            names={st.cleaned ? [{ key: `${kind}_raw`, label: 'Uploaded' }, { key: `${kind}_clean`, label: 'Cleaned' }]
                              : [{ key: `${kind}_raw`, label: 'Uploaded' }]}/>
          </CardShell></Detail>
          </div>
        </StepCard>
      )}

      {/* Clean */}
      {st.uploaded && (
        <StepCard n={ABSTRACT ? `${sec}.2` : `${sec}.3`} title={ABSTRACT ? `${title} Cleaning (runs automatically after the upload)` : `${title} Cleaning`} status={st.cleaned ? 'done' : valid ? 'active' : 'locked'}
          info={kind === 'factory'
            ? 'Factory rows are already formulation-level: duplicates, physical-limit violations, organic-content identity and rows without any property are checked and reported.'
            : 'D3 cleaning rules: A1 keep High / Medium quality, A2 drop rows without resin or hexa %, A3 values outside physical limits → empty, A4 duplicate samples, A5 extreme outliers (IQR×3) → empty, A6 rows with no property left. Process columns are set to the factory median.'}
          right={ABSTRACT && (st.cleaned || busy === 'clean') ? undefined :
            <button onClick={runClean} disabled={!valid || busy === 'clean' || jobRunning}
                    className={clsx(st.cleaned ? 'btn-secondary' : 'btn-primary')}>
              {busy === 'clean' ? <Loader2 size={16} className="animate-spin"/> : <Wand2 size={16}/>}
              {st.cleaned ? 'Clean again' : 'Run data cleaning'}
            </button>}>
          {!valid && <Callout tone="bad">Upload a file without validation errors to enable cleaning.</Callout>}
          {busy === 'clean' && <div className="flex items-center gap-2 text-sm text-ink-600"><Loader2 size={16} className="animate-spin"/> Cleaning the data…</div>}
          {valid && !st.cleaned && !clean && busy !== 'clean' && (
            <p className="text-sm text-ink-500">Press <b>Run data cleaning</b>. The result, a log of every rule and the values that were set empty will appear here.</p>
          )}
          {clean && <CleanSummary r={clean} kind={kind} sid={sid}/>}
        </StepCard>
      )}

      {/* Raw vs cleaned, side by side */}
      {st.uploaded && st.cleaned && !ABSTRACT && (
        <StepCard n={`${sec}.4`} title={`Comparison of Raw and Cleaned ${title} (side by side)`} status="done"
          info={`The uploaded (raw) ${title.toLowerCase()} on the left and the cleaned ${title.toLowerCase()} on the right: key numbers, ${ABSTRACT ? 'column statistics and the distribution of one column' : 'data tables with the changed cells highlighted, column statistics and plots'}. Every table and plot has View / Collapse.`}>
          <RawCleanCompare sid={sid} rawNames={[`${kind}_raw`]} cleanName={`${kind}_clean`} what={title} version={version}
            rawLabel={`Raw ${title} (uploaded)`} cleanLabel={`Cleaned ${title}`}/>
        </StepCard>
      )}
    </ModuleSection>
  );
}

/* ------------------------------------------------------------------------- */
/* Merge report charts                                                        */
/* ------------------------------------------------------------------------- */
function MergeCharts({ rep }: { rep: MergeReport }) {
  const p = usePalette();
  const c = rep.charts;
  const [kvCol, setKvCol] = useState(c.known_vs_imputed[0]?.column ?? '');
  const [tgt, setTgt] = useState(c.targets_before_after[0]?.target ?? '');
  const [boxCol, setBoxCol] = useState(c.boxplots[0]?.column ?? '');
  const [corr, setCorr] = useState<'before' | 'after'>('after');
  const kv = c.known_vs_imputed.find(k => k.column === kvCol);
  const tb = c.targets_before_after.find(t => t.target === tgt);
  const bx = c.boxplots.find(b => b.column === boxCol);
  const sel = (v: string, set: (s: string) => void, opts: string[]) => (
    <select className="input !w-auto max-w-full min-w-0 !py-1 text-xs" value={v} onChange={e => set(e.target.value)}>
      {opts.map(o => <option key={o} value={o}>{fullLabel(o)}</option>)}
    </select>
  );
  const msd = c.mean_sd.map(r => ({ ...r, before_err: r.before_sd, after_err: r.after_sd }));

  return (
    <div className="space-y-4">
    <div className="auto-grid">
      {!ABSTRACT && <CardShell defaultOpen title="Missing Values per Column" enlargeable
        info="Share of empty cells in the raw combined file and after cleaning. After MissForest every column is 0 %."
        onExportCSV={() => downloadCSV('missing_percent.csv', c.missing_pct)}>
        <Legend items={[{ label: 'raw combined', color: p.s1, shape: 'square' }, { label: 'after cleaning', color: p.s2, shape: 'square' }]}/>
        <ResponsiveContainer width="100%" height={CHART_H} className="compact-ticks">
            <BarChart data={c.missing_pct} layout="vertical" margin={{ top: 6, right: 16, bottom: 22, left: 12 }} barGap={2}>
              <CartesianGrid stroke={p.grid} horizontal={false}/>
              <XAxis type="number" {...axisProps(p)} unit="%" label={xTitle('Missing cells [% of rows]', p.axis, -14)}/>
              <YAxis type="category" dataKey="column" width={210} interval={0} {...axisProps(p)} tick={{ fontSize: 11, fill: p.axis }} tickFormatter={nameOf} label={yTitle('Data column', p.axis, -8)}/>
            <RTooltip formatter={(v: number) => `${fmt(v, 1)} %`}/>
            <Bar dataKey="raw_pct" name="raw combined" fill={p.s1} radius={[0, 4, 4, 0]}/>
            <Bar dataKey="cleaned_pct" name="after cleaning" fill={p.s2} radius={[0, 4, 4, 0]}/>
          </BarChart>
        </ResponsiveContainer>
        <div className="text-xs text-emerald-700 dark:text-emerald-300 flex items-center gap-1"><Check size={12}/> After MissForest: 0 % missing in every column.</div>
      </CardShell>}

      <Detail><CardShell defaultOpen title="Cells Filled by MissForest per Column" info="Number of empty cells estimated per column."
        onExportCSV={() => downloadCSV('cells_filled.csv', c.cells_filled)}>
        {c.cells_filled.length === 0 ? <div className="text-sm text-ink-500">Nothing to fill — the data had no gaps.</div> : (
          <ResponsiveContainer width="100%" height={CHART_H}>
            <BarChart data={c.cells_filled} layout="vertical" margin={{ top: 4, right: 30, bottom: 18, left: 10 }}>
              <CartesianGrid stroke={p.grid} horizontal={false}/>
              <XAxis type="number" {...axisProps(p)} label={xTitle('Cells filled [count]', p.axis, -2)}/>
              <YAxis type="category" dataKey="column" width={200} {...axisProps(p)} tick={{ fontSize: 9, fill: p.axis }} tickFormatter={nameOf} label={yTitle('Data column', p.axis, -8)}/>
              <RTooltip/>
              <Bar dataKey="cells" name="cells filled" fill={p.s1} radius={[0, 4, 4, 0]} label={{ position: 'right', fontSize: 12, fill: p.axis }}/>
            </BarChart>
          </ResponsiveContainer>
        )}
      </CardShell></Detail>

      {tb && (
        <CardShell defaultOpen title="Target Properties Before and After Imputation" enlargeable
          info="Histogram of each property for factory and literature rows, before and after the gaps were filled."
          onExportCSV={() => downloadCSV(`target_${tgt}_before_after.csv`, tb.panels.flatMap(pn => pn.bins.map(b => ({ stage: pn.stage, ...b }))))}>
          <div className="flex flex-wrap items-center gap-3 mb-2"><div>{sel(tgt, setTgt, c.targets_before_after.map(t => t.target))}<Example>pick “{fullLabel(c.targets_before_after[0]?.target ?? '')}”.</Example></div>
            <Legend items={[{ label: 'factory', color: p.s1, shape: 'square' }, { label: 'literature', color: p.s2, shape: 'square' }]}/></div>
          <div className="grid grid-cols-2 gap-2">
            {tb.panels.map(pn => (
              <div key={pn.stage}>
                <div className="text-[11px] text-ink-500 text-center">{pn.stage} · factory {pn.n_factory} · literature {pn.n_literature}</div>
                <ResponsiveContainer width="100%" height={CHART_H}>
                  <BarChart data={pn.bins} margin={{ top: 4, right: 4, bottom: 22, left: 4 }} barGap={0}>
                    <CartesianGrid stroke={p.grid} vertical={false}/>
                    <XAxis dataKey="x" {...axisProps(p)} tickFormatter={v => fmt(v, 1)} tick={{ fontSize: 9, fill: p.axis }} label={{ ...xTitle(fullLabel(tgt), p.axis, -12), fontSize: 9 }}/>
                    <YAxis {...axisProps(p)} allowDecimals={false} tick={{ fontSize: 9, fill: p.axis }} label={{ ...yTitle('Formulations', p.axis, 8), fontSize: 9 }}/>
                    <RTooltip/>
                    <Bar dataKey="factory" stackId="a" fill={p.s1}/>
                    <Bar dataKey="literature" stackId="a" fill={p.s2} radius={[3, 3, 0, 0]}/>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ))}
          </div>
        </CardShell>
      )}

      {bx && !ABSTRACT && (
        <CardShell defaultOpen title="Outlier Check (1.5 × Interquartile Range, IQR)" enlargeable
          info="Box plots per source, before and after imputation. Circles are values outside 1.5 × IQR — reported only, not removed."
          onExportCSV={() => downloadCSV('outliers.csv', rep.outliers)}>
          <div className="flex flex-wrap items-center gap-3 mb-1">{sel(boxCol, setBoxCol, c.boxplots.map(b => b.column))}
            <Legend items={[{ label: 'factory', color: p.s1, shape: 'square' }, { label: 'literature', color: p.s2, shape: 'square' }]}/></div>
          <BoxPlot boxes={bx.groups} colors={[p.s1, p.s2, p.s1, p.s2]} height={CHART_H} width={560} xLabel="Data source and stage (before / after imputation)" yLabel={fullLabel(boxCol)}/>
        </CardShell>
      )}

    </div>
    <Detail><div className="auto-grid">
      {kv && (
        <CardShell defaultOpen={false} title="Known vs Imputed Values per Column" enlargeable
          info="Distribution of measured values compared with the values MissForest filled in. Imputed values should fall inside the known range."
          onExportCSV={() => downloadCSV(`known_vs_imputed_${kvCol}.csv`, kv.bins)}>
          <div className="flex flex-wrap items-center gap-3 mb-2">{sel(kvCol, setKvCol, c.known_vs_imputed.map(k => k.column))}
            <Legend items={[{ label: `known (${kv.n_known})`, color: p.s1, shape: 'square' }, { label: `MissForest (${kv.n_imputed})`, color: p.s2, shape: 'square' }]}/></div>
          <ResponsiveContainer width="100%" height={CHART_H}>
            <BarChart data={kv.bins} margin={{ top: 8, right: 8, bottom: 26, left: 12 }} barGap={1}>
              <CartesianGrid stroke={p.grid} vertical={false}/>
              <XAxis dataKey="x" {...axisProps(p)} tickFormatter={v => fmt(v, 2)} label={xTitle(fullLabel(kvCol), p.axis, -16)}/>
              <YAxis {...axisProps(p)} allowDecimals={false} label={yTitle('Number of formulations', p.axis, -4)}/>
              <RTooltip labelFormatter={(_, pl) => pl?.[0]?.payload?.label ?? ''}/>
              <Bar dataKey="known" name="known" fill={p.s1} radius={[3, 3, 0, 0]}/>
              <Bar dataKey="imputed" name="MissForest" fill={p.s2} radius={[3, 3, 0, 0]}/>
            </BarChart>
          </ResponsiveContainer>
        </CardShell>
      )}

      {c.mean_sd.length > 0 && (
        <CardShell defaultOpen={false} title="Mean ± Standard Deviation (SD) Before vs After Imputation" enlargeable
          info="Each column scaled to 0–1 so they share an axis. A good imputation keeps the mean and spread close to the known values."
          onExportCSV={() => downloadCSV('mean_sd_before_after.csv', c.mean_sd)}>
          <Legend items={[{ label: 'before (known only)', color: p.s1, shape: 'square' }, { label: 'after', color: p.s3, shape: 'square' }]}/>
          <ResponsiveContainer width="100%" height={CHART_H} className="compact-ticks">
            <BarChart data={msd} layout="vertical" margin={{ top: 6, right: 16, bottom: 22, left: 12 }} barGap={2}>
              <CartesianGrid stroke={p.grid} horizontal={false}/>
              <XAxis type="number" {...axisProps(p)} domain={[0, 1.2]} ticks={[0, 0.25, 0.5, 0.75, 1]} tickFormatter={v => v.toFixed(2)} label={xTitle('Scaled mean ± Standard Deviation (SD) [0–1]', p.axis, -14)}/>
              <YAxis type="category" dataKey="column" width={210} interval={0} {...axisProps(p)} tick={{ fontSize: 11, fill: p.axis }} tickFormatter={nameOf} label={yTitle('Data column', p.axis, -8)}/>
              <RTooltip content={({ active, payload }) => active && payload?.length ? (
                <div className="recharts-default-tooltip px-3 py-2 text-xs mono bg-white dark:bg-ink-900 border rounded">
                  <div className="font-semibold">{fullLabel(payload[0].payload.column)}</div>
                  <div>before {fmt(payload[0].payload.before_mean_raw)} ± {fmt(payload[0].payload.before_sd_raw)}</div>
                  <div>after {fmt(payload[0].payload.after_mean_raw)} ± {fmt(payload[0].payload.after_sd_raw)}</div>
                </div>) : null}/>
              <Bar dataKey="before_mean" fill={p.s1} radius={[0, 4, 4, 0]}><ErrorBar direction="x" dataKey="before_err" stroke={p.axis} width={3}/></Bar>
              <Bar dataKey="after_mean" fill={p.s3} radius={[0, 4, 4, 0]}><ErrorBar direction="x" dataKey="after_err" stroke={p.axis} width={3}/></Bar>
            </BarChart>
          </ResponsiveContainer>
        </CardShell>
      )}

      {c.method_check.length > 0 && (
        <CardShell defaultOpen={false} title="Imputation Method Check (MissForest vs KNN vs Median)" enlargeable
          info="20 % of the known values were hidden (3 repeats) and re-estimated by MissForest, KNN and the median. Mean absolute error as % of the column mean — lower is better."
          onExportCSV={() => downloadCSV('imputation_method_check.csv', c.method_check)}>
          <Legend items={[{ label: 'MissForest (random-forest imputation)', color: p.s1, shape: 'square' }, { label: 'k-Nearest Neighbours (KNN)', color: p.s2, shape: 'square' }, { label: 'Median', color: p.s3, shape: 'square' }]}/>
          <ResponsiveContainer width="100%" height={CHART_H} className="compact-ticks">
            <BarChart data={c.method_check} layout="vertical" margin={{ top: 6, right: 16, bottom: 22, left: 12 }} barGap={1}>
              <CartesianGrid stroke={p.grid} horizontal={false}/>
              <XAxis type="number" {...axisProps(p)} unit="%" label={xTitle('Mean Absolute Error (MAE) [% of column mean]', p.axis, -14)}/>
              <YAxis type="category" dataKey="column" width={210} interval={0} {...axisProps(p)} tick={{ fontSize: 11, fill: p.axis }} tickFormatter={nameOf} label={yTitle('Data column', p.axis, -8)}/>
              <RTooltip formatter={(v: number) => `${fmt(v, 2)} %`}/>
              <Bar dataKey="MissForest" fill={p.s1} radius={[0, 3, 3, 0]}/>
              <Bar dataKey="KNN" fill={p.s2} radius={[0, 3, 3, 0]}/>
              <Bar dataKey="median" fill={p.s3} radius={[0, 3, 3, 0]}/>
            </BarChart>
          </ResponsiveContainer>
          <div className="flex flex-wrap gap-1.5 mt-1">
            {c.method_check.map(m => <span key={m.column} className="chip-muted">{nameOf(m.column)}: best {m.best}</span>)}
          </div>
        </CardShell>
      )}

      <CardShell defaultOpen={false} title="Correlation between Columns (Pearson)" enlargeable
        info="Pearson correlation of all numeric columns before (pairwise known values) and after imputation. Imputation should not change the pattern much."
        onExportCSV={() => downloadCSV(`correlation_${corr}.csv`, c.correlation[corr].map((row, i) => ({ column: c.correlation.columns[i], ...Object.fromEntries(row.map((v, j) => [c.correlation.columns[j], v])) })))}>
        <div className="inline-flex rounded-lg border border-ink-200 dark:border-ink-700 p-0.5 mb-2">
          {(['before', 'after'] as const).map(k => (
            <button key={k} onClick={() => setCorr(k)} className={clsx('px-3 py-1 text-xs rounded-md', corr === k ? 'bg-brand-600 text-white' : 'text-ink-500')}>
              {k} imputation</button>))}
        </div>
        <Heatmap columns={c.correlation.columns.map(nameOf)} matrix={c.correlation[corr]}/>
      </CardShell>
    </div></Detail>
    </div>
  );
}

/* ------------------------------------------------------------------------- */
/* Merge step                                                                 */
/* ------------------------------------------------------------------------- */
function MergeBlock() {
  const { session, setSession } = useSession();
  const { push } = useToasts();
  const { log } = useActivity();
  const [methodCheck, setMethodCheck] = useState(!ABSTRACT);
  const [rep, setRep] = useState<MergeReport | null>(null);
  const [version, setVersion] = useState(0);
  const timer = useRef<number | null>(null);
  const sid = session!.id;
  const d = session!.data;
  const job = session!.job;
  const running = job?.status === 'running';
  const litPending = d.literature.uploaded && !d.literature.cleaned;
  const ready = d.factory.cleaned && !litPending;

  const poll = useCallback(() => {
    if (timer.current) window.clearInterval(timer.current);
    timer.current = window.setInterval(async () => {
      try {
        const r = await DS.job(sid);
        setSession(r.state);
        if (!r.job || r.job.status !== 'running') {
          if (timer.current) window.clearInterval(timer.current);
          timer.current = null;
          if (r.job?.status === 'done') {
            push('success', `Merged dataset ready: ${r.state.data.merged_rows} formulations.`);
            log('data', 'Merged and imputed dataset', 'success');
            setVersion(v => v + 1);
          } else if (r.job?.status === 'error') push('error', `Merge failed: ${r.job.error}`, 10000);
        }
      } catch { /* keep polling */ }
    }, 1500);
  }, [sid, setSession, push, log]);

  useEffect(() => { if (running) poll(); return () => { if (timer.current) window.clearInterval(timer.current); }; }, []); // eslint-disable-line
  useEffect(() => {
    if (d.merged) DS.report(sid).then(setRep).catch(() => setRep(null));
    else setRep(null);
  }, [d.merged, version, sid]);

  const start = async () => {
    try {
      const r = await DS.merge(sid, methodCheck);
      setSession(r.state); setRep(null); poll();
      push('info', 'Merge started. This takes about ' + (methodCheck ? '30–60' : '10–20') + ' seconds.');
    } catch (e) { push('error', apiErr(e, 'Could not start the merge').message); }
  };

  const s = rep?.summary;
  return (
    <ModuleSection n="1.3" title="Merging and Gap-Filling (MissForest)" done={d.merged}
      info="Joins the cleaned datasets (factory first), fills empty cells with MissForest using the factory rows as support, then averages identical literature recipes into formulations.">
      <StepCard n="1.3.1" title={d.literature.uploaded ? 'Merging of Factory and Literature Data' : 'Finalization of the Dataset (factory data only)'}
        status={d.merged ? 'done' : ready ? 'active' : 'locked'}
        info="MissForest = iterative imputation with extra-trees (200 trees, 10 iterations). The optional method check hides 20 % of known values and compares MissForest, K-Nearest Neighbours (KNN) and median filling.">
        {!d.factory.cleaned && <Callout tone="info">Clean the factory data first.</Callout>}
        {litPending && <Callout tone="warn">The literature data is uploaded but not cleaned. Clean it (step 1.2.3 Literature Data Cleaning) or remove it to continue with factory data only.</Callout>}
        {ready && (
          <div className="flex flex-wrap items-center gap-4">
            {!ABSTRACT && <><label className="flex items-center gap-2 text-sm text-ink-700 dark:text-ink-200 cursor-pointer">
              <input type="checkbox" className="w-4 h-4 accent-brand-600" checked={methodCheck} onChange={e => setMethodCheck(e.target.checked)} disabled={running}/>
              Run the imputation method check (adds ~30 s)
            </label>
            <Example className="w-full order-last">tick the box for the first merge to see which filling method is most accurate; untick it to merge faster when you re-run.</Example></>}
            <button className={d.merged ? 'btn-secondary' : 'btn-primary'} onClick={start} disabled={running}>
              {running ? <Loader2 size={16} className="animate-spin"/> : <Play size={16}/>}
              {running ? 'Merging…' : d.merged ? 'Merge again' : d.literature.uploaded ? 'Merge cleaned datasets' : 'Finalize factory dataset'}
            </button>
            {!d.literature.uploaded && <span className="text-xs text-ink-500">No literature data uploaded — the final dataset will contain factory formulations only.</span>}
          </div>
        )}
        {running && job && (
          <div className="mt-4 rounded-lg border border-brand-200 dark:border-brand-800 bg-brand-50/60 dark:bg-brand-900/20 p-4">
            <div className="flex items-center gap-2 text-sm font-medium text-brand-900 dark:text-brand-100">
              <Loader2 size={16} className="animate-spin"/> {job.progress} <span className="ml-auto mono text-xs">{fmt(job.elapsed ?? 0, 0)} s</span>
            </div>
            {!ABSTRACT && <ol className="mt-2 space-y-0.5 text-xs text-ink-600 dark:text-ink-300 mono">
              {job.steps.map((st, i) => <li key={i}>{fmt(st.t, 1)} s · {st.msg}</li>)}
            </ol>}
          </div>
        )}
        {job?.status === 'error' && !running && <div className="mt-3"><Callout tone="bad" title="Merge failed">{job.error}</Callout></div>}
      </StepCard>

      {d.merged && rep && s && (
        <>
          <StepCard n="1.3.2" title={ABSTRACT ? 'Merging and Gap-Filling Results (key numbers and target properties)' : 'Merging and Gap-Filling Results'} status="done"
            info="Numbers of the merged dataset, the four key charts (open by default) and further checks (collapsed).">
          <div className="space-y-4">
          <div className={clsx('grid grid-cols-2 md:grid-cols-3 gap-3', ABSTRACT ? 'xl:grid-cols-5' : 'xl:grid-cols-6')}>
            <StatCard label="Final formulations" value={String(s.formulations_final)} tone="brand"/>
            <StatCard label="Factory formulations" value={String(s.factory_formulations)}/>
            <StatCard label="Literature formulations" value={String(s.literature_formulations)}
                      hint={s.literature_included ? `${s.literature_rows_before_averaging} rows averaged` : 'not included'}/>
            <StatCard label="Cells filled (MissForest)" value={String(s.cells_filled)} tone="warn"/>
            <StatCard label="Empty cells: raw → final" value={`${s.empty_cells_raw} → ${s.empty_cells_final}`} tone="ok"/>
            {!ABSTRACT && <StatCard label="Run time" value={`${s.seconds} s`}/>}
          </div>

          <MergeCharts rep={rep}/>

          <Detail><div className="auto-grid">
            <CardShell defaultOpen={false} title="Data Cleaning Results (Factory and Literature Data)" onExportCSV={() => downloadCSV('data_cleaning_results.csv',
              [...rep.factory_log.map(r => ({ dataset: 'factory', ...r })), ...rep.literature_log.map(r => ({ dataset: 'literature', ...r }))])}>
              <SimpleTable maxHeight="300px" rows={[...rep.factory_log.map(r => ({ dataset: 'factory', ...r })), ...rep.literature_log.map(r => ({ dataset: 'literature', ...r }))]}/>
            </CardShell>
            <CardShell defaultOpen={false} title="Statistics Before and After Gap-Filling" info="Known values before vs all values after filling, per column and source."
              onExportCSV={() => downloadCSV('before_after_statistics.csv', rep.stats)}>
              <SimpleTable rows={rep.stats} maxHeight="300px"/>
            </CardShell>
            {rep.comparison.length > 0 && (
              <CardShell defaultOpen={false} title="Comparison with the Project Reference Dataset (D3)"
                info="Formulations matched one-to-one on components that are never filled. Factory values should be identical; literature values differ where the imputation differs."
                onExportCSV={() => downloadCSV('comparison_with_reference.csv', rep.comparison)}>
                <SimpleTable rows={rep.comparison} maxHeight="300px"/>
              </CardShell>
            )}
            <CardShell defaultOpen={false} title="Outlier Counts per Column" onExportCSV={() => downloadCSV('outliers.csv', rep.outliers)}>
              <SimpleTable rows={rep.outliers} maxHeight="300px"/>
            </CardShell>
          </div></Detail>
          </div>
          </StepCard>

          <StepCard n="1.3.3" title="Comparison of Raw and Cleaned Combined Data (side by side)" status="done"
            info="The raw combined data (uploaded factory rows + uploaded literature rows) on the left and the final cleaned, gap-filled dataset on the right. Identical literature recipes are averaged at the merge, so rows are compared through statistics and plots.">
            <RawCleanCompare sid={sid} rawNames={d.literature.uploaded ? ['factory_raw', 'literature_raw'] : ['factory_raw']} cleanName="final"
              what="Combined Data" matchRows={false} version={version}
              rawLabel="Raw combined data (uploaded)" cleanLabel="Cleaned and gap-filled combined dataset"/>
          </StepCard>

          <StepCard n="1.3.4" title="Combined Cleaned Dataset" status="done"
            info="Final dataset: factory and literature formulations, no empty cells. This is the data used by the next tabs."
            right={
              <div className="flex flex-wrap gap-2">
                <button className="btn-primary btn-sm" onClick={() => downloadUrl(DS.fileUrl(sid, 'combined_clean_imputed.csv'))}>
                  <Download size={14}/> Combined CSV
                </button>
                <button className="btn-secondary btn-sm" onClick={() => downloadUrl(DS.zipUrl(sid))}>
                  <FileArchive size={14}/> All outputs (ZIP)
                </button>
              </div>}>
            {ABSTRACT ? <p className="text-sm text-ink-600 dark:text-ink-300">{s.formulations_final} formulations, no empty cells. Download it with the buttons on the right; the next modules use it automatically.</p> :
            <CardShell defaultOpen={false} title="Combined Cleaned Dataset Preview"><Preview sid={sid} version={version} names={[{ key: 'final', label: 'Combined cleaned and gap-filled data' }]}/></CardShell>}
            <Detail><details className="mt-4 text-sm">
              <summary className="cursor-pointer text-brand-700 dark:text-brand-300">Download individual output files</summary>
              <div className="mt-2 grid grid-cols-1 md:grid-cols-2 gap-2">
                {[
                  ['combined_clean_imputed.csv', 'Final dataset (formulations, no empty cells)'],
                  ['imputation_flags.csv', 'Which cells were filled (1 = imputed)'],
                  ['combined_rows_imputed.csv', 'Row-level data after imputation (before averaging)'],
                  ['combined_clean_before_imputation.csv', 'Cleaned rows before imputation'],
                  ['combined_factory_literature.csv', 'Raw factory + literature join'],
                  ['factory_clean.csv', 'Cleaned factory data'],
                  ...(d.literature.cleaned ? [['literature_clean.csv', 'Cleaned literature data']] : []),
                  ['cleaning_imputation_report.xlsx', 'Report workbook (log, outliers, statistics, method check)'],
                ].map(([f, label]) => (
                  <button key={f} onClick={() => downloadUrl(DS.fileUrl(sid, f))}
                          className="flex items-center gap-2 px-3 py-2 rounded-lg border border-ink-200 dark:border-ink-700 hover:border-brand-400 text-left">
                    <Download size={14} className="text-brand-600 shrink-0"/>
                    <span><span className="mono text-xs text-ink-900 dark:text-ink-100">{f}</span><br/><span className="text-[11px] text-ink-500">{label}</span></span>
                  </button>))}
              </div>
            </details></Detail>
          </StepCard>
        </>
      )}
    </ModuleSection>
  );
}

/* ------------------------------------------------------------------------- */
/* Target selection                                                           */
/* ------------------------------------------------------------------------- */
function TargetsBlock() {
  const { session, setSession } = useSession();
  const { push } = useToasts();
  const { log } = useActivity();
  const [cands, setCands] = useState<TargetCandidate[]>([]);
  const [sel, setSel] = useState<string[]>([]);
  const [touched, setTouched] = useState(false);
  const [saving, setSaving] = useState(false);
  const sid = session!.id;
  const d = session!.data;

  useEffect(() => {
    if (!d.merged) { setCands([]); return; }
    DS.targets(sid).then(async r => {
      setCands(r.candidates);
      setSel(r.selected.length ? r.selected : []);
      // Abstract Edition: all properties with a trained model are selected and saved automatically
      // (one click less); the selection can still be changed and saved again.
      if (ABSTRACT && !r.selected.length) {
        const all = r.candidates.filter((c: TargetCandidate) => c.has_model).map((c: TargetCandidate) => c.column);
        if (all.length) {
          setSel(all);
          try {
            const x = await DS.setTargets(sid, all); setSession(x.state);
            push('success', `All ${all.length} target properties selected and saved automatically. AI Inverse Design is unlocked.`);
            log('data', `Selected targets ${all.join(', ')} (automatic)`, 'success');
          } catch (e) { push('error', apiErr(e).message); }
        }
      }
    }).catch(() => {});
  }, [d.merged, d.merged_rows, sid]);

  const saved = JSON.stringify(d.targets) === JSON.stringify(sel) && sel.length > 0;
  const invalid = touched && sel.length === 0;
  const toggle = (c: TargetCandidate) => {
    if (!c.has_model) { push('warn', `No trained forward model exists for ${c.column}.`); return; }
    setTouched(true);
    setSel(s => s.includes(c.column) ? s.filter(x => x !== c.column) : [...cands.filter(x => s.includes(x.column) || x.column === c.column).map(x => x.column)]);
  };
  const save = async () => {
    setTouched(true);
    if (sel.length === 0) { push('error', 'Select at least one target property.'); return; }
    setSaving(true);
    try {
      const r = await DS.setTargets(sid, sel);
      setSession(r.state);
      push('success', `Target properties saved: ${sel.map(t => nameOf(t)).join(', ')}. AI Inverse Design is now unlocked.`);
      log('data', `Selected targets ${sel.join(', ')}`, 'success');
    } catch (e) { push('error', apiErr(e).message); }
    finally { setSaving(false); }
  };

  return (
    <ModuleSection n="1.4" title="Target Property Selection" done={saved}
      info="Choose the properties the Forward models predict and AI Inverse Design recommends candidate recipes for.">
    <StepCard n="1.4.1" title="Selection of the Target Properties" status={!d.merged ? 'locked' : saved ? 'done' : 'active'}
      info="Choose the properties you want recipe recommendations for. The list comes from the property columns of the merged dataset. At least one is required.">
      {!d.merged ? <Callout tone="info">Available after the merge.</Callout> : (
        <div className="space-y-3">
          <div className={clsx('grid grid-cols-1 md:grid-cols-3 gap-3 rounded-xl p-1', invalid && 'ring-2 ring-rose-400')}>
            {cands.map(c => {
              const on = sel.includes(c.column);
              return (
                <button key={c.column} onClick={() => toggle(c)} disabled={!c.has_model}
                  className={clsx('text-left rounded-xl border p-4 transition-all',
                    on ? 'border-brand-600 ring-2 ring-brand-500 bg-brand-50 dark:bg-brand-900/20'
                       : 'border-ink-200 dark:border-ink-700 hover:border-brand-300',
                    !c.has_model && 'opacity-50 cursor-not-allowed')}>
                  <div className="flex items-center gap-2">
                    <span className={clsx('w-5 h-5 rounded border flex items-center justify-center',
                      on ? 'bg-brand-600 border-brand-600 text-white' : 'border-ink-300 dark:border-ink-600')}>{on && <Check size={13}/>}</span>
                    <span className="font-semibold text-ink-900 dark:text-ink-50">{fullLabel(c.column) !== c.column ? fullLabel(c.column) : c.label}</span>
                  </div>
                  <div className="mono text-[11px] text-ink-500 mt-1">{c.column}</div>
                  <div className="grid grid-cols-3 gap-2 mt-3 text-xs">
                    <div><div className="text-ink-500">min</div><div className="mono font-medium">{fmt(c.min)}</div></div>
                    <div><div className="text-ink-500">mean</div><div className="mono font-medium">{fmt(c.mean)}</div></div>
                    <div><div className="text-ink-500">max</div><div className="mono font-medium">{fmt(c.max)}</div></div>
                  </div>
                  <div className="mt-2 text-[11px]">{c.has_model ? <span className="chip-ok">pre-trained model available</span>
                                                                : <span className="chip-fail">no trained model</span>}</div>
                </button>
              );
            })}
          </div>
          {ABSTRACT && saved && <p className="text-sm text-ink-600 dark:text-ink-300">All properties are selected and saved automatically. Click a card to remove a property, then press <b>Save target selection</b>.</p>}
          <Example>click all three cards — Bending Strength, Loss on Ignition (LOI) and American Foundry Society Grain Fineness Number (AFS GFN) — then press <b>Save target selection</b>. Selecting only one (e.g. Bending Strength) is also allowed.</Example>
          {invalid && <div className="text-sm text-rose-600 dark:text-rose-400 font-medium">Select at least one target property.</div>}
          <div className="flex items-center gap-3">
            <button className="btn-primary" onClick={save} disabled={saving || saved}>
              {saving ? <Loader2 size={16} className="animate-spin"/> : <TargetIcon size={16}/>}
              {saved ? 'Targets saved' : 'Save target selection'}
            </button>
            <span className="text-xs text-ink-500">{sel.length} of {cands.length} selected</span>
            {saved && <span className="chip-ok"><Check size={12}/> ready for AI Inverse Design</span>}
            {!saved && d.targets.length > 0 && sel.length > 0 && <span className="chip-warn"><AlertTriangle size={12}/> unsaved change</span>}
          </div>
        </div>
      )}
    </StepCard>
    </ModuleSection>
  );
}

/* ------------------------------------------------------------------------- */
export default function DataStandardization() {
  const { session } = useSession();
  if (!session) return null;
  const d = session.data;
  const lit = d.literature.uploaded;
  const steps: MapStep[] = ABSTRACT ? [
    { label: '1.1 Factory Data', done: d.factory.cleaned, info: 'Upload the factory data file; it is checked and cleaned automatically. Required.' },
    { label: '1.2 Literature Data', done: d.literature.cleaned, optional: !lit, info: 'Upload the literature data; it is cleaned automatically. Optional.' },
    { label: '1.3 Merging and Gap-Filling', done: d.merged, info: 'Press Merge to join the cleaned data and fill the empty cells.' },
    { label: '1.4 Target Properties', done: d.targets.length > 0, info: 'Selected and saved automatically after the merge.' },
  ] : [
    { label: '1.1 Factory Data', done: d.factory.cleaned, info: '1.1.1 Upload the factory data file (CSV or Excel), 1.1.2 check the preview, 1.1.3 clean it, 1.1.4 compare the raw and the cleaned data side by side. Required.' },
    { label: '1.2 Literature Data', done: d.literature.cleaned, optional: !lit, info: '1.2.1 Upload the literature data, 1.2.2 check the preview, 1.2.3 clean it, 1.2.4 compare the raw and the cleaned data side by side. Optional: skip it to use factory data only.' },
    { label: '1.3 Merging and Gap-Filling', done: d.merged, info: '1.3.1 Merge the cleaned datasets and fill empty cells with MissForest, 1.3.2 review the results, 1.3.3 compare the raw and the cleaned combined data side by side, 1.3.4 download the combined cleaned dataset.' },
    { label: '1.4 Target Property Selection', done: d.targets.length > 0, info: '1.4.1 Choose the target properties the models predict. Saving them unlocks AI Inverse Design.' },
  ];
  return (
    <div className="space-y-8">
      <PageBanner step="Module 1 of 5" title={ofMaterial('Data Standardization')} sitemap={SITEMAP_1}
        brief={<>Three steps: <b>1</b> upload the factory data (cleaned automatically), <b>2</b> optionally upload the literature data, <b>3</b> press <b>Merge</b>. The target properties are then saved automatically.</>}>
        Turns the raw factory data (required) and literature data (optional) of resin-coated sand (RCS) into one clean dataset with no empty cells.
        Each file is checked against the 33 standard columns (formulation identifier, source flags, 15 composition, 8 process and
        3 property columns) and cleaned with documented rules (duplicates, physical limits, outliers). The cleaned files are merged
        and every remaining empty cell is estimated with MissForest (random-forest imputation). Output: the combined cleaned dataset
        and the selected target properties — Bending Strength, Loss on Ignition (LOI) and American Foundry Society Grain Fineness
        Number (AFS GFN) — used by the AI Inverse Design module.
      </PageBanner>
      <StepMap steps={steps}/>

      <SourceBlock kind="factory" sec="1.1"/>
      <SourceBlock kind="literature" sec="1.2"/>
      <MergeBlock/>
      <TargetsBlock/>
      <PageFooter/>
    </div>
  );
}
