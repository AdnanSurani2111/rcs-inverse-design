import { Fragment, useState, type ReactNode } from 'react';
import clsx from 'clsx';
import { CheckCircle2, ChevronDown, ChevronRight, Download, ExternalLink, XCircle } from 'lucide-react';
import { CardShell, InfoTip } from './common';
import { downloadCSV, downloadUrl } from './exports';
import { fmt } from './charts';
import { label } from '../labels';
import { ABSTRACT } from '../edition';

/* Module 3 validation views. The wording, columns, categories and colours are those of the
   Module 3 Validation GUI (core/batch.py, core/reasons.py), so the AI Inverse Design tab, the
   Validation Protocol Engine tab and the Autonomous Experiment tab all read the same. */

/** Category colours of core/reasons.py. */
const CAT_COLOUR: Record<string, string> = {
  'Resin-family chemistry': 'red', 'Target missed': 'orange', 'Outside data boundary': 'violet',
  'Flag / source profile': 'blue', 'Module 2 model failure': 'gray', 'Recipe structure': 'red', 'Test standard': 'blue',
  Other: 'gray',
};
const COLOUR_CLS: Record<string, string> = {
  red: 'bg-[#fee2e2] text-[#991b1b] dark:bg-rose-900/40 dark:text-rose-200',
  orange: 'bg-[#ffedd5] text-[#9a3412] dark:bg-orange-900/40 dark:text-orange-200',
  violet: 'bg-[#ede9fe] text-[#5b21b6] dark:bg-violet-900/40 dark:text-violet-200',
  blue: 'bg-[#dbeafe] text-[#1e40af] dark:bg-sky-900/40 dark:text-sky-200',
  gray: 'bg-[#f1f5f9] text-[#334155] dark:bg-ink-800 dark:text-ink-200',
  green: 'bg-[#dcfce7] text-[#166534] dark:bg-emerald-900/40 dark:text-emerald-200',
};

/** Cell colour of a status value (core/batch.py status_style). */
export function statusCls(value: string): string {
  const v = String(value ?? '');
  if (v.startsWith('Passed') || v === 'Released' || v === 'Ready' || v === 'Approved') return COLOUR_CLS.green;
  if (v === 'Failed' || v === 'Not ready' || v === 'Reject this revision') return COLOUR_CLS.red;
  if (['Pending', 'Needs revision', 'Not released', 'Missing', 'Cannot verify', 'Request changes'].includes(v)) return COLOUR_CLS.orange;
  return '';
}

export function StatusCell({ value }: { value: string }) {
  const cls = statusCls(value);
  return cls ? <span className={clsx('inline-block px-2 py-0.5 rounded font-semibold whitespace-nowrap', cls)}>{value}</span>
    : <span>{value}</span>;
}

export function PassBadge({ ok, small }: { ok: boolean; small?: boolean }) {
  return (
    <span className={clsx('inline-flex items-center gap-1 rounded-full font-bold', small ? 'px-1.5 py-0 text-[11px]' : 'px-2 py-0.5 text-xs',
      ok ? COLOUR_CLS.green : COLOUR_CLS.red)}>
      {ok ? <CheckCircle2 size={small ? 11 : 13}/> : <XCircle size={small ? 11 : 13}/>}{ok ? 'Passed' : 'Failed'}
    </span>
  );
}

export function CategoryBadge({ c }: { c: string }) {
  return <span className={clsx('inline-flex px-2 py-0.5 rounded-full text-[11px] font-semibold whitespace-nowrap',
    COLOUR_CLS[CAT_COLOUR[c] ?? 'gray'])}>{c}</span>;
}

/** Reason text with the key values in bold (core/reasons.py _bold / format_reason). */
export function ReasonText({ text }: { text: string }) {
  const t = String(text).trim().replace(/^[A-Z0-9_]+(?:_[A-Za-z0-9]+)*: /, '').replace(/^Target check: /, '');
  const re = /([a-z][a-z_]*_(?:pct|C|kg|s|of_resin|missing|stages)?[a-z_]*\s*=\s*[-+]?[\d.]+(?:e-?\d+)?)|(\[[-\d.]+, [-\d.]+\])|(predicted [\d.]+ vs requested [\d.]+)|(= [\d.]+ ?%? off)|(uses [\d.]+(?: – [\d.]+)? %)|(allowed ±[\d.]+ ?%?)|(Flag combination Ca-Temperature-Process = [\d-]+)/g;
  const out: ReactNode[] = [];
  let last = 0, m: RegExpExecArray | null, k = 0;
  while ((m = re.exec(t))) {
    if (m.index > last) out.push(t.slice(last, m.index));
    out.push(m[4] ? <b key={k++} className="text-rose-700 dark:text-rose-300">{m[0]}</b> : <b key={k++}>{m[0]}</b>);
    last = m.index + m[0].length;
  }
  out.push(t.slice(last));
  return <span>{out}</span>;
}

export function Reason({ r }: { r: { text: string; category: string } }) {
  return <div className="flex gap-2 items-start"><CategoryBadge c={r.category}/><span className="leading-snug"><ReasonText text={r.text}/></span></div>;
}

const COLS = ['Candidate Recipe ID', 'Overall software', 'Main reason', '3.1 Protocol', '3.2 Standard mapping',
  'Expert review', 'Lab release', 'Reason / next action'];
const COL_HELP: Record<string, string> = {
  'Overall software': 'Passed only when 3.1 Protocol AND 3.2 Standard mapping both pass. A software decision, not a laboratory approval.',
  'Main reason': 'Category of the reasons that made the candidate recipe fail.',
  '3.1 Protocol': 'The recipe values are checked against the common protocol: recipe structure, resin-family chemistry, original-data boundary, source-profile flags and the requested targets.',
  '3.2 Standard mapping': 'Each property is mapped to a direct test method (American Foundry Society, AFS) and the predicted value is checked against the requested target.',
  'Expert review': 'Decision of the materials expert in the Expert Review Form (3.3).',
  'Lab release': 'Released only when the software check passed and the expert approved the candidate recipe.',
  'Reason / next action': 'Why the candidate recipe failed, or what remains to be done.',
};

/** Module 3 overview table + "Reasons in detail". */
export default function Module3Overview({ results, title = 'Overview — all candidate recipes', fileName = 'Candidate_Recipe_Validation_Passed_Failed.csv',
  csvUrl, selected, onSelect, rank, defaultOpen = true, idLabel = 'Candidate Recipe ID' }: {
  results: any[]; title?: string; fileName?: string; csvUrl?: string; selected?: string; onSelect?: (id: string) => void;
  rank?: Record<string, number>; defaultOpen?: boolean; idLabel?: string;
}) {
  const [showDetail, setShowDetail] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const nPass = results.filter(r => r.pass).length;
  const failed = results.filter(r => !r.pass);
  const csv = () => csvUrl ? downloadUrl(csvUrl) : downloadCSV(fileName, results.map(r => ({
    ...(rank ? { Rank: rank[r.id] } : {}), ...r.row,
    'Reasons in detail': r.reasons.map((x: any) => `[${x.category}] ${x.text}`).join(' | ') })));
  return (
    <CardShell title={`${title} · ${nPass} of ${results.length} Passed`} onExportCSV={csv} defaultOpen={defaultOpen}
      info="Module 3 software check of every candidate recipe: 3.1 Protocol and 3.2 Standard mapping. Expert review and laboratory release stay separate steps.">
      <div className="flex flex-wrap gap-2 mb-3 text-sm">
        <span className={clsx('px-2.5 py-1 rounded-lg font-semibold', COLOUR_CLS.green)}>Passed: {nPass}</span>
        <span className={clsx('px-2.5 py-1 rounded-lg font-semibold', COLOUR_CLS.red)}>Failed: {failed.length}</span>
        <span className={clsx('px-2.5 py-1 rounded-lg font-semibold', COLOUR_CLS.orange)}>Expert review pending: {results.filter(r => r.row['Expert review'] === 'Pending').length}</span>
      </div>
      <div className="overflow-x-auto border border-ink-200 dark:border-ink-800 rounded-lg max-h-[560px] overflow-y-auto scroll-thin">
        <table className="min-w-full text-sm">
          <thead className="bg-ink-50 dark:bg-ink-800 sticky top-0 z-10"><tr className="text-ink-700 dark:text-ink-200">
            {rank && <th className="text-left px-3 py-2 whitespace-nowrap">Rank</th>}
            {[idLabel, ...COLS.slice(1)].map(c => <th key={c} className="text-left px-3 py-2 whitespace-nowrap">
              <span className="inline-flex items-center gap-1">{c}{COL_HELP[c] && <InfoTip text={COL_HELP[c]}/>}</span></th>)}
          </tr></thead>
          <tbody>{results.map(r => {
            const isSel = selected === r.id;
            return (
              <tr key={r.id} onClick={() => onSelect?.(r.id)}
                  className={clsx('border-t border-ink-100 dark:border-ink-800 align-top', onSelect && 'cursor-pointer hover:bg-brand-50/50 dark:hover:bg-brand-900/20',
                    isSel && 'ring-2 ring-inset ring-brand-500')}>
                {rank && <td className="px-3 py-2 mono font-bold">{rank[r.id]}</td>}
                <td className="px-3 py-2 mono font-semibold whitespace-nowrap">{r.row[idLabel] ?? r.id}</td>
                <td className="px-3 py-2"><StatusCell value={r.row['Overall software']}/></td>
                <td className="px-3 py-2"><div className="flex flex-wrap gap-1">{r.pass
                  ? <span className="text-ink-500">None — passed</span>
                  : String(r.row['Main reason']).split(', ').map((c: string) => <CategoryBadge key={c} c={c}/>)}</div></td>
                <td className="px-3 py-2"><StatusCell value={r.row['3.1 Protocol']}/></td>
                <td className="px-3 py-2"><StatusCell value={r.row['3.2 Standard mapping']}/></td>
                <td className="px-3 py-2"><StatusCell value={r.row['Expert review']}/></td>
                <td className="px-3 py-2"><StatusCell value={r.row['Lab release']}/></td>
                <td className="px-3 py-2 min-w-[380px] max-w-[640px] text-ink-700 dark:text-ink-200">
                  <div className={clsx(open !== r.id && 'line-clamp-2')}>{r.row['Reason / next action']}</div>
                  {String(r.row['Reason / next action']).length > 140 && (
                    <button className="text-xs text-brand-700 dark:text-brand-300" onClick={e => { e.stopPropagation(); setOpen(open === r.id ? null : r.id); }}>
                      {open === r.id ? 'Show less' : 'Show all'}</button>)}
                </td>
              </tr>);
          })}</tbody>
        </table>
      </div>
      {failed.length > 0 && (
        <div className="mt-4 rounded-lg border border-ink-200 dark:border-ink-700">
          <button className="w-full flex items-center gap-2 px-3 py-2 font-semibold text-left" onClick={() => setShowDetail(v => !v)}>
            {showDetail ? <ChevronDown size={16}/> : <ChevronRight size={16}/>} Detailed Reasons of Failed Recipe(s) · {failed.length}
            <span className={clsx('ml-auto btn-sm !px-2', showDetail ? 'btn-ghost' : 'btn-secondary')}>{showDetail ? 'Collapse' : 'View'}</span>
          </button>
          {showDetail && <div className="px-4 pb-4 space-y-4">
            {failed.map(r => (
              <Fragment key={r.id}>
                <div>
                  <div className="font-semibold mono mb-1">{r.id}</div>
                  <div className="space-y-1.5 text-sm">{r.reasons.map((x: any, i: number) => <Reason key={i} r={x}/>)}</div>
                </div>
              </Fragment>))}
            <div className="text-xs text-ink-500 flex flex-wrap gap-2 items-center pt-2 border-t border-ink-100 dark:border-ink-800">Categories:
              {Object.keys(CAT_COLOUR).filter(c => c !== 'Other').map(c => <CategoryBadge key={c} c={c}/>)}</div>
          </div>}
        </div>)}
      <div className="text-xs text-ink-500 mt-3">Software check only. A Passed candidate recipe still needs the Expert Review Form, procedure review, measurements and laboratory release.</div>
    </CardShell>
  );
}

/* ---------------- Protocol (step 3.1) ---------------- */
const STATUS_NAME = (s: string) => String(s ?? '').replace(/_(\d)_(\d)$/, ' $1.$2').replace(/_/g, ' ').toLowerCase().replace(/^\w/, c => c.toUpperCase());
const QC_NAMES: Record<string, string> = {
  bending_min_replicates: 'Bending strength: minimum number of specimens',
  bending_cv_review_gt_pct: 'Bending strength: review when the coefficient of variation (CV) is above [%]',
  loi_min_subsamples: 'Loss on ignition (LOI): minimum number of subsamples',
  loi_difference_review_gt_percentage_points: 'Loss on ignition (LOI): review when subsamples differ by more than [percentage points]',
  afs_min_checks: 'Grain fineness (AFS GFN): minimum number of checks',
  qc_rules_are_provisional_project_rules: 'These quality-control rules are provisional project rules',
};

export function ProtocolView({ d, sandLabel }: { d: any; sandLabel?: string }) {
  const p = d.protocol;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 text-sm">
        <span className={clsx('px-2.5 py-1 rounded-lg font-semibold', d.protocol_passed ? COLOUR_CLS.green : COLOUR_CLS.red)}>3.1 Protocol: {d.protocol_passed ? 'Passed' : 'Failed'}</span>
        <span className={clsx('px-2.5 py-1 rounded-lg font-semibold', COLOUR_CLS.orange)}>Status: {STATUS_NAME(p.status)}</span>
        <span className={clsx('px-2.5 py-1 rounded-lg font-semibold', COLOUR_CLS.red)}>{STATUS_NAME(p.execution_status)}</span>
        <span className="px-2.5 py-1 rounded-lg bg-ink-100 dark:bg-ink-800">Process: {STATUS_NAME(p.process_approval)}</span>
      </div>
      {(d.protocol_issues.length > 0 || d.input_issues.length > 0) && (
        <div className="rounded-lg border border-rose-200 dark:border-rose-800 p-3 space-y-1.5 text-sm">
          <div className="font-semibold text-rose-800 dark:text-rose-200">Reasons</div>
          {[...d.protocol_issues, ...d.input_issues].map((x: any, i: number) => <Reason key={i} r={x}/>)}
        </div>)}
      <div className="auto-grid">
        <CardShell title={`Resin-Family Protocol — ${p.resin_family_protocol?.name ?? '—'}`}
          info="Chemistry, role of hexamine, coating and curing of this resin family (Module 3 core/families.py).">
          <dl className="text-sm space-y-2">
            {[['Chemistry', 'chemistry'], ['Hexamine (Hexa)', 'hexa_role'], ['Coating', 'coating'], ['Curing', 'curing']].map(([l, k]) => (
              <div key={k}><dt className="font-semibold">{l}</dt><dd className="text-ink-700 dark:text-ink-300">{p.resin_family_protocol?.[k] ?? '—'}</dd></div>))}
          </dl>
        </CardShell>
        <CardShell title={`Weighing Table (${sandLabel ?? `${fmt(p.batch_sand_kg * 1000, 0)} g dry sand`})`}
          onExportCSV={() => downloadCSV('Weighing_table.csv', p.weighing_table)}>
          <table className="w-full text-sm"><thead><tr className="text-ink-500"><th className="text-left py-1">Material</th><th className="text-right">Amount [g]</th><th className="text-left pl-3">Basis</th></tr></thead>
            <tbody>{p.weighing_table.map((w: any) => (
              <tr key={w.material} className="border-t border-ink-100 dark:border-ink-800">
                <td className="py-1.5">{w.material}</td>
                <td className="text-right mono font-semibold">{w.amount_g === null ? <span className="text-rose-600">not calculated</span> : fmt(w.amount_g, 3)}</td>
                <td className={clsx('pl-3', String(w.basis).startsWith('UNRESOLVED') ? 'text-rose-600 font-semibold' : 'text-ink-600 dark:text-ink-300')}>{w.basis}</td></tr>))}</tbody></table>
        </CardShell>
      </div>
      {!ABSTRACT && <>
      <CardShell title="Preparation Steps" defaultOpen={false}>
        <ol className="relative border-l-2 border-ink-200 dark:border-ink-700 ml-3 space-y-4">
          {p.preparation_steps.map((s: any) => (
            <li key={s.step} className="ml-5">
              <span className="absolute -left-[13px] w-6 h-6 rounded-full bg-brand-600 text-white text-xs font-bold flex items-center justify-center">{s.step}</span>
              <div className="font-semibold text-ink-900 dark:text-ink-50">{s.stage}</div>
              <p className="text-sm text-ink-700 dark:text-ink-300 mt-0.5">{s.instruction}</p>
            </li>))}
        </ol>
      </CardShell>
      <div className="auto-grid">
        <CardShell title="Requested Tests" defaultOpen={false}>
          <table className="w-full text-sm"><thead><tr className="text-ink-500"><th className="text-left py-1">Property</th><th className="text-right">Requested target</th><th className="text-right">Measured</th><th className="text-left pl-3">Standard</th></tr></thead>
            <tbody>{p.requested_tests.map((t: any) => (
              <tr key={t.property_key} className="border-t border-ink-100 dark:border-ink-800">
                <td className="py-1.5">{t.name}</td><td className="text-right mono">{fmt(t.target, 3)}</td>
                <td className="text-right"><span className={clsx('px-2 py-0.5 rounded text-xs font-semibold', COLOUR_CLS.orange)}>Missing</span></td>
                <td className="pl-3 text-xs">{STATUS_NAME(t.standard_approval)}</td></tr>))}</tbody></table>
        </CardShell>
        <CardShell title="Quality Control Plan" defaultOpen={false}>
          <table className="w-full text-sm"><tbody>{Object.entries(p.qc_plan ?? {}).map(([k, v]: any) => (
            <tr key={k} className="border-t border-ink-100 dark:border-ink-800"><td className="py-1.5">{QC_NAMES[k] ?? STATUS_NAME(k)}</td>
              <td className="text-right mono">{v === true ? 'Yes' : v === false ? 'No' : String(v)}</td></tr>))}</tbody></table>
        </CardShell>
      </div>
      <div className="auto-grid">
        <CardShell title="Proposed Process" defaultOpen={false}>
          <table className="w-full text-sm"><tbody>{Object.entries(p.proposed_process ?? {}).map(([k, v]: any) => (
            <tr key={k} className="border-t border-ink-100 dark:border-ink-800"><td className="py-1.5">{label(k)}</td><td className="text-right mono">{fmt(v, 3)}</td></tr>))}</tbody></table>
        </CardShell>
        <CardShell title="Screening Notes" defaultOpen={false}>
          <ul className="list-disc ml-5 text-sm space-y-1 text-ink-700 dark:text-ink-300">
            {[...(p.screening?.review_flags ?? []), ...(p.screening?.notes ?? [])].map((n: string, i: number) => <li key={i}>{n}</li>)}</ul>
        </CardShell>
      </div>
      </>}
      <div className="text-xs text-ink-500 italic">{p.disclaimer}</div>
    </div>
  );
}

/* ---------------- Standard mapping (step 3.2) ---------------- */
export function StandardsView({ d }: { d: any }) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 text-sm">
        <span className={clsx('px-2.5 py-1 rounded-lg font-semibold', d.mapping_passed ? COLOUR_CLS.green : COLOUR_CLS.red)}>
          3.2 Standard mapping: {d.mapping_passed ? 'Passed · software check' : 'Failed'}</span>
        <span className={clsx('px-2.5 py-1 rounded-lg font-semibold', COLOUR_CLS.orange)}>Expert verification: Pending</span>
      </div>
      {(d.method_issues.length > 0 || d.property_issues.length > 0) && (
        <div className="rounded-lg border border-rose-200 dark:border-rose-800 p-3 space-y-1.5 text-sm">
          {[...d.method_issues, ...d.property_issues].map((x: any, i: number) => <Reason key={i} r={x}/>)}</div>)}
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm">
          <thead><tr className="text-ink-600 dark:text-ink-300 border-b border-ink-200 dark:border-ink-700 text-left">
            <th className="py-2 pr-3">Property</th><th className="pr-3">Standard</th><th className="pr-3">Title / scope</th>
            {!ABSTRACT && <><th className="pr-3">Procedure</th><th className="pr-3">Equipment</th></>}<th className="pr-3">Software status</th></tr></thead>
          <tbody>{d.standards.map((s: any) => (
            <tr key={s.property_key} className="border-b border-ink-100 dark:border-ink-800 align-top">
              <td className="py-2 pr-3 font-semibold min-w-[160px]">{s.property_name}</td>
              <td className="py-2 pr-3 min-w-[170px]"><div className="mono font-bold text-brand-700 dark:text-brand-300">{s.standard_body} · {s.standard_id}</div>
                <div className="text-xs text-ink-500">{s.edition}</div>
                {s.evidence_url && <a href={s.evidence_url} target="_blank" rel="noreferrer" className="text-xs text-brand-700 dark:text-brand-300 inline-flex items-center gap-1">source <ExternalLink size={11}/></a>}
                {(s.related_methods ?? []).map((m: any) => <div key={m.designation} className="text-xs mt-1"><b>{m.designation}</b> — {m.role}</div>)}</td>
              <td className="py-2 pr-3 min-w-[260px]"><div className="font-semibold">{s.title}</div><div className="text-xs text-ink-600 dark:text-ink-300 mt-1">{s.scope_notes}</div></td>
              {!ABSTRACT && <><td className="py-2 pr-3 min-w-[260px] text-xs">{s.procedure_summary}<div className="text-ink-500 mt-1">{s.review_notes}</div></td>
              <td className="py-2 pr-3 min-w-[180px] text-xs">{s.equipment}</td></>}
              <td className="py-2 pr-3 min-w-[170px] text-xs space-y-1">
                <div><span className={clsx('px-1.5 py-0.5 rounded font-semibold', COLOUR_CLS.blue)}>{STATUS_NAME(s.mapping_role)}</span></div>
                <div>Confidence: <b>{s.software_confidence}</b></div>
                <div className="text-ink-500">{s.software_conclusion}</div>
                <div><span className={clsx('px-1.5 py-0.5 rounded font-semibold', COLOUR_CLS.orange)}>Expert verified: {s.expert_verified ? 'Yes' : 'No'}</span></div>
              </td>
            </tr>))}</tbody>
        </table>
      </div>
      <div className="text-xs text-ink-500">Primary methods: American Foundry Society (AFS). Korean Industrial Standards (KS), International Organization for Standardization (ISO) and ASTM International (ASTM) documents are supporting only. Controlled copies of each method must be verified by the expert before laboratory use.</div>
    </div>
  );
}

export function DownloadButton({ url, children }: { url: string; children: ReactNode }) {
  return <button className="btn-ghost btn-sm" onClick={() => downloadUrl(url)}><Download size={14}/>{children}</button>;
}
