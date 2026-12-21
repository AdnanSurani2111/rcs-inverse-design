import { FIELDS, PROPS, label, modelName } from '../labels';

/* Readable column names and values for the result tables of Module 4. */

const T3 = ['bending_strength_MPa', 'loi_pct', 'afs_fn'];
const KEYS: Record<string, string> = {
  candidate_id: 'Candidate DOE ID', doe_id: 'Candidate DOE ID', protocol_id: 'Protocol ID', replicate_id: 'Replicate Number',
  replicate_count: 'Number of Replicates', test_date: 'Test Date', lab_operator: 'Laboratory Operator', notes: 'Notes',
  model_version_at_prediction: 'Model Version at Prediction', source_file: 'Source File',
  recipe_as_made_matches_request: 'Recipe as Made Matches the Candidate DOE Recipe', test_methods_used: 'Test Methods Used',
  request: 'Request', strategy: 'Selection Strategy',
  'n_labelled_to_reach_all_R2>=0.88_mean': 'Labelled Recipes Needed to Reach R² ≥ 0.88 for All Properties (mean)',
  reps_reaching_R2_target: 'Simulated Runs Reaching R² ≥ 0.88', final_min_R2_mean: 'Final Lowest Test R² of the Three Properties (mean)',
  R2_gain_min_target: 'Gain of the Lowest Test R²', uncertainty_reduction_pct: 'Reduction of the Prediction Uncertainty [%]',
  new_hits_acquired_mean: 'New Recipes Meeting the Request (mean)', doe_hit_rate_pct: 'Hit Rate of the Selected Experiments [%]',
  final_cov90_mean: 'Final Coverage of the 90 % Prediction Interval (mean)', rounds_to_first_new_hit_mean: 'Rounds to the First New Hit (mean)',
};
const VALUES: Record<string, string> = {
  module2_request: 'Request of the AI Inverse Design module', rare_request: 'Rare request (few matching recipes)',
  bo: 'Bayesian Optimization (BO)', hybrid: 'Hybrid (BO + uncertainty sampling)', random: 'Random selection', uncertainty: 'Uncertainty sampling',
  'Ensemble + normalised conformal (SELECTED)': 'Deep Neural Network (DNN) ensemble + normalised conformal prediction (selected)',
  'Ensemble raw Gaussian (uncalibrated)': 'DNN ensemble, raw Gaussian interval (not calibrated)',
  'Module 2 single model + constant conformal': 'Single DNN (AI Inverse Design model) + constant-width conformal prediction',
  PASS: 'Passed', FAIL: 'Failed', True: 'Yes', False: 'No',
};

export function humanKey(k: string): string {
  if (KEYS[k]) return KEYS[k];
  for (const t of T3) {
    if (k === t) return `Measured ${label(t)}`;
    if (k === `${t}_predicted`) return `Predicted ${label(t)}`;
    if (k === `${t}_inside_pi90`) return `${PROPS[t].abbr ?? PROPS[t].name} Inside the 90 % Prediction Interval`;
    if (k === `final_R2_${t}`) return `Final Test R², ${PROPS[t].abbr ? `${PROPS[t].name} (${PROPS[t].abbr})` : PROPS[t].name}`;
  }
  if (FIELDS[k]) return label(k);
  return k.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
}

export function humanValue(v: any): any {
  if (typeof v === 'boolean') return v ? 'Yes' : 'No';
  if (typeof v !== 'string') return v;
  if (VALUES[v]) return VALUES[v];
  const ver = /^(Hybrid|Basic|Large|Wide)_v(\d+)$/.exec(v);
  if (ver) return `${modelName(ver[1])}, version ${ver[2]}`;
  const m = /^(Hybrid|Basic|Large|Wide)( (?!Ensemble).*)?$/.exec(v);
  if (m) return modelName(m[1]) + (m[2] ?? '');
  return v;
}

export const humanRows = (rows: any[]) => rows.map(r => Object.fromEntries(Object.entries(r).map(([k, v]) => [humanKey(k), humanValue(v)])));
