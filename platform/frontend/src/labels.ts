/**
 * One dictionary of complete names for every property, recipe field, model and abbreviation.
 * Convention used everywhere in the GUI:
 *   Complete Name (ABBREVIATION) [unit]
 * e.g. "American Foundry Society Grain Fineness Number (AFS GFN) [dimensionless]".
 */

export const TARGETS = ['bending_strength_MPa', 'loi_pct', 'afs_fn'] as const;
export type TargetKey = typeof TARGETS[number];

interface Def { name: string; abbr?: string; unit?: string; help?: string }

export const PROPS: Record<string, Def> = {
  bending_strength_MPa: { name: 'Bending Strength', unit: 'MPa',
    help: 'Transverse (bending) strength of a cured resin-coated sand specimen, in megapascal (MPa). Test: AFS 3306.' },
  loi_pct: { name: 'Loss on Ignition', abbr: 'LOI', unit: '%',
    help: 'Mass lost when the coated sand is fired at 982 °C — a measure of the organic binder content. Test: AFS 5100.' },
  afs_fn: { name: 'American Foundry Society Grain Fineness Number', abbr: 'AFS GFN', unit: 'dimensionless',
    help: 'Weighted average sieve size of the sand grains; a higher number means finer sand. Test: AFS 1105 + AFS 1106.' },
};

export const FIELDS: Record<string, Def> = {
  resin_pct: { name: 'Resin Content', unit: '% of sand', help: 'Resin mass as a percentage of the dry sand mass.' },
  hexa_pct_of_resin: { name: 'Hexamine Curing Agent', abbr: 'Hexa', unit: '% of resin',
    help: 'Hexamethylenetetramine (hexamine), the hardener of novolac resin, as a percentage of the resin mass.' },
  organic_content_pct: { name: 'Organic Content', unit: '% of sand',
    help: 'Resin + hexamine as a percentage of sand: Resin × (1 + Hexa / 100).' },
  additive_pct_of_resin: { name: 'Additive', unit: '% of resin', help: 'Additional additive as a percentage of the resin mass.' },
  ca_stearate_pct: { name: 'Calcium Stearate', abbr: 'Ca-stearate', unit: '%', help: 'Lubricant / release agent added at the end of coating.' },
  ca_stearate_missing: { name: 'Calcium Stearate Not Recorded', unit: 'flag 0/1',
    help: '1 = the source did not record calcium stearate; the stored value 0.1 % is a filled-in encoding, not a measurement.' },
  has_additive: { name: 'Additive Used', unit: '0/1' },
  resin_family_novolac: { name: 'Resin Family: Novolac Phenolic Resin', unit: '0/1' },
  resin_family_resole: { name: 'Resin Family: Resole Phenolic Resin', unit: '0/1' },
  resin_family_novolac_resole_blend: { name: 'Resin Family: Novolac–Resole Blend', unit: '0/1' },
  resin_family_phenolic_furan: { name: 'Resin Family: Phenolic–Furan Resin', unit: '0/1' },
  sand_family_silica: { name: 'Sand Family: Silica Sand', unit: '0/1' },
  sand_family_silica_slag_ceramic_blend: { name: 'Sand Family: Silica–Slag–Ceramic Blend', unit: '0/1' },
  sand_family_synthetic_spherical: { name: 'Sand Family: Synthetic Spherical Sand', unit: '0/1' },
  sand_family_reclaimed: { name: 'Sand Family: Reclaimed Sand', unit: '0/1' },
  coating_temp_C: { name: 'Coating Temperature', unit: '°C', help: 'Temperature of the hot sand during resin coating.' },
  coating_temp_missing: { name: 'Coating Temperature Not Recorded', unit: 'flag 0/1',
    help: '1 = the source did not record the coating temperature; 135 °C is a filled-in encoding.' },
  mixing_capacity_kg: { name: 'Mixer Capacity', unit: 'kg', help: 'Batch capacity of the factory mixer.' },
  cooling_water_pct: { name: 'Cooling Water', unit: '%', help: 'Water added to cool and stop the coating reaction.' },
  total_liquid_pct: { name: 'Total Liquid', unit: '%', help: 'All liquid added during coating (cooling water included).' },
  stca_mixing_time_s: { name: 'ST-CA Mixing Time', unit: 's',
    help: 'Mixing time of the ST-CA coating step (abbreviation used in the factory records; the full form is not recorded in the source files).' },
  stca_mixing_stages: { name: 'ST-CA Mixing Stages', unit: '1 or 2', help: 'Number of ST-CA coating-mixing stages.' },
  raw_sand_gfn: { name: 'Grain Fineness Number of the Raw Sand', abbr: 'Raw Sand GFN', unit: 'dimensionless',
    help: 'Fineness of the sand before coating. It tells which sand grade to buy for the recipe.' },
  raw_sand_gfn_missing: { name: 'Raw Sand Grain Fineness Number Not Recorded', unit: 'flag 0/1', help: '1 = the source did not state the fineness of the raw sand; 58 is a filled-in encoding.' },
  sand_sphericity: { name: 'Sand Sphericity', unit: '0 to 1', help: 'Shape of the sand grains; 1 = perfect sphere, natural silica sand about 0.84.' },
  novolac_share: { name: 'Novolac Share of the Resin', unit: '0 to 1', help: 'Mass share of novolac in the resin; 1 = pure novolac, 0 = none.' },
  bisphenol_share: { name: 'Bisphenol Share of the Resin', unit: '0 to 1', help: 'Share of bisphenol in the phenolic part of the resin.' },
  lubricant_in_resin: { name: 'Lubricant Inside the Resin', unit: '0/1', help: '1 = the resin was modified with a lubricant during its preparation.' },
  add_bisphenol_bromide: { name: 'Additive: Brominated Bisphenol', unit: '0/1' },
  add_other_bromide: { name: 'Additive: Other Bromine Compound', unit: '0/1' },
  add_silicate_silane: { name: 'Additive: Silicate or Silane', unit: '0/1' },
  add_blowing_agent: { name: 'Additive: Blowing Agent', unit: '0/1' },
  test_VDG: { name: 'Strength Measured by VDG P 74', unit: '0/1', help: '1 = strength measured by the German VDG method instead of the AFS or JIS method.' },
  factory_process_missing: { name: 'Factory Process Not Recorded', unit: 'flag 0/1',
    help: '1 = the source did not record the factory process; mixer capacity, liquids and ST-CA settings are filled-in encodings.' },
};

export const RESIN_NAMES: Record<string, string> = {
  novolac: 'Novolac Phenolic Resin', resole: 'Resole Phenolic Resin',
  novolac_resole_blend: 'Novolac–Resole Blend', phenolic_furan: 'Phenolic–Furan Resin',
};
export const SAND_NAMES: Record<string, string> = {
  silica: 'Silica Sand', silica_slag_ceramic_blend: 'Silica–Slag–Ceramic Blend',
  synthetic_spherical: 'Synthetic Spherical Sand', reclaimed: 'Reclaimed Sand',
};
export const PROFILE_NAMES: Record<string, string> = {
  Factory: 'Factory', Literature_A: 'Literature A', Literature_B: 'Literature B', Literature_C: 'Literature C',
};
export const PROFILE_HELP: Record<string, string> = {
  Factory: 'Factory records: process recorded; calcium stearate and coating temperature not recorded (filled-in).',
  Literature_A: 'Literature recipes with calcium stearate and coating temperature recorded; factory process not recorded.',
  Literature_B: 'Literature recipes with coating temperature recorded; calcium stearate and factory process not recorded.',
  Literature_C: 'Literature recipes with calcium stearate recorded; coating temperature and factory process not recorded.',
};

export const MODEL_NAMES: Record<string, string> = { Hybrid: 'Hybrid Ensemble', Large: 'Large DNN', Wide: 'Wide DNN', Basic: 'Basic DNN' };
/** Fixed display order of the Forward models. */
export const MODEL_ORDER = ['Hybrid', 'Large', 'Wide', 'Basic'];
export const MODEL_HELP: Record<string, string> = {
  Hybrid: 'Average of five Large networks trained with different random seeds; for Bending Strength also averaged with a ridge regression.',
  Basic: 'Basic Deep Neural Network (DNN): 1 hidden layer of 32 neurons.',
  Large: 'Large Deep Neural Network (DNN): 2 hidden layers of 64 neurons.',
  Wide: 'Wide Deep Neural Network (DNN): 1 hidden layer of 128 neurons.',
};

/** Abbreviations used anywhere in the GUI, with complete names. */
export const ABBR: Record<string, string> = {
  'AFS': 'American Foundry Society',
  'AFS GFN': 'American Foundry Society Grain Fineness Number',
  'LOI': 'Loss on Ignition',
  'MPa': 'megapascal (unit of strength)',
  'DNN': 'Deep Neural Network',
  'L-BFGS-B': 'Limited-memory Broyden–Fletcher–Goldfarb–Shanno optimizer with Bounds',
  'DOE': 'Design of Experiments',
  'BO': 'Bayesian Optimization',
  'EI': 'Expected Improvement',
  'P(hit)': 'Probability that the recipe hits every target within tolerance',
  'R²': 'Coefficient of Determination (1 = perfect prediction)',
  'RMSE': 'Root Mean Square Error',
  'MAE': 'Mean Absolute Error',
  'MBE': 'Mean Bias Error',
  'SD': 'Standard Deviation',
  'PI': 'Prediction Interval',
  'NLL': 'Negative Log-Likelihood',
  'NN': 'Nearest Neighbour',
  'KNN': 'k-Nearest Neighbours',
  'KS': 'Korean Industrial Standards',
  'ISO': 'International Organization for Standardization',
  'ASTM': 'ASTM International (formerly American Society for Testing and Materials)',
  'SOP': 'Standard Operating Procedure',
  'Hexa': 'Hexamine (hexamethylenetetramine), the novolac curing agent',
  'ST-CA': 'Coating-mixing step code used in the factory records (full form not recorded in the source files)',
  'GFN': 'Grain Fineness Number',
};

const anyDef = (k: string): Def | undefined => PROPS[k] ?? FIELDS[k];

/** "Complete Name (ABBR)" — no unit. */
export function nameOf(k: string): string {
  const d = anyDef(k);
  if (!d) return k;
  return d.abbr ? `${d.name} (${d.abbr})` : d.name;
}
/** "Complete Name (ABBR) [unit]" — for axes, table headers and inputs. */
export function label(k: string): string {
  const d = anyDef(k);
  if (!d) return k;
  return d.unit ? `${nameOf(k)} [${d.unit}]` : nameOf(k);
}
/** Unit only ("MPa", "%", ...). */
export function unitOf(k: string): string {
  const d = anyDef(k);
  return d?.unit === 'dimensionless' ? '' : d?.unit ?? '';
}
/** Short form for very tight places (legend chips), still recognisable: "LOI", "AFS GFN", "Bending Strength". */
export function shortOf(k: string): string {
  const d = anyDef(k);
  return d?.abbr ?? d?.name ?? k;
}
export function helpOf(k: string): string | undefined {
  return anyDef(k)?.help;
}
export const modelName = (m?: string | null) => (m ? MODEL_NAMES[m] ?? m : '—');
export const resinName = (r?: string | null) => (r ? RESIN_NAMES[r] ?? r : '—');
export const sandName = (s?: string | null) => (s ? SAND_NAMES[s] ?? s : '—');
export const profileName = (p?: string | null) => (p ? PROFILE_NAMES[p] ?? p.replace('_', ' ') : '—');

/** Recharts axis-title props. */
export const xTitle = (value: string, fill: string, offset = -14) =>
  ({ value, position: 'insideBottom' as const, offset, fill, fontSize: 11 });
export const yTitle = (value: string, fill: string, dx = 0) =>
  ({ value, angle: -90, position: 'insideLeft' as const, style: { textAnchor: 'middle' as const }, fill, fontSize: 11, dx });
