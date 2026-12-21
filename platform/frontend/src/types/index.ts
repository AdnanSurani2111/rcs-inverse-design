export interface FileMeta { name: string; rows: number; cols: number; uploaded_at?: string }

export interface Capabilities {
  data_done: boolean; reverse_done: boolean; protocol_done: boolean; autonomous_done: boolean;
}

export interface JobInfo {
  id: string; kind: string; status: 'running' | 'done' | 'error'; progress: string;
  steps: { t: number; msg: string }[]; error?: string; elapsed?: number; seconds?: number; method_check?: boolean;
}

export interface SessionState {
  id: string;
  data: {
    factory: { uploaded: boolean; file: FileMeta | null; valid: boolean; cleaned: boolean; clean_rows: number | null };
    literature: { uploaded: boolean; file: FileMeta | null; valid: boolean; quality_file: FileMeta | null;
                  cleaned: boolean; clean_rows: number | null };
    merged: boolean; merge_stale: boolean; merged_rows: number | null; targets: string[];
  };
  reverse: { runs: number; n_recipes: number; variant: string | null; pareto_best: string | null };
  protocol: { generated: boolean; recipe_id: string | null; protocol_id: string | null; feedback: number };
  autonomous: { reviewed: boolean };
  capabilities: Capabilities;
  job: JobInfo | null;
  log_tail: string[];
}

export interface PageData {
  total: number; page: number; page_size: number; columns: string[]; rows: Record<string, unknown>[];
}

export interface Validation {
  kind: string; rows: number; cols: number; expected_cols: number;
  missing_columns: string[]; extra_columns: string[]; errors: string[]; warnings: string[]; ok: boolean;
  missing_cells: { column: string; missing: number; missing_pct: number }[]; total_missing: number;
  physical_limit_violations: { column: string; outside: number; limits: string }[];
  organic_identity_mismatch: number; onehot_violations: Record<string, number>;
}

export interface CleanResult {
  rows_before: number; rows: number; cols: number; missing_before: number; missing_after: number;
  log: { step: string; count: number; note: string }[];
  removed: { formulation_id: string; column: string; value: number; reason: string }[];
  missing_by_column: { column: string; before: number; after: number | null }[];
  seconds: number;
}

export interface BoxStats {
  group: string; n?: number; min?: number; max?: number; q1?: number; median?: number; q3?: number;
  whisker_low?: number; whisker_high?: number; outliers?: number[]; n_outliers?: number;
}

export interface MergeReport {
  summary: Record<string, number | boolean>;
  charts: {
    missing_pct: { column: string; raw_pct: number; cleaned_pct: number; after_pct: number; raw_cells: number; cleaned_cells: number }[];
    known_vs_imputed: { column: string; n_known: number; n_imputed: number;
                        bins: { x: number; label: string; known: number; imputed: number }[] }[];
    targets_before_after: { target: string; label: string;
      panels: { stage: string; n_factory: number; n_literature: number; bins: { x: number; factory: number; literature: number }[] }[] }[];
    mean_sd: { column: string; before_mean: number; before_sd: number; after_mean: number; after_sd: number;
               before_mean_raw: number; after_mean_raw: number; before_sd_raw: number; after_sd_raw: number }[];
    correlation: { columns: string[]; before: (number | null)[][]; after: (number | null)[][] };
    boxplots: { column: string; groups: BoxStats[] }[];
    method_check: { column: string; MissForest: number; KNN: number; median: number; best: string }[];
    cells_filled: { column: string; cells: number }[];
  };
  outliers: Record<string, unknown>[]; stats: Record<string, unknown>[]; best_method: Record<string, unknown>[];
  cells_filled: Record<string, unknown>[]; comparison: Record<string, unknown>[];
  factory_log: { step: string; count: number; note: string }[];
  literature_log: { step: string; count: number; note: string }[];
  removed: Record<string, unknown>[];
}

export interface TargetCandidate {
  column: string; label: string; unit: string; n: number; min: number; max: number; mean: number; has_model: boolean;
}

export interface LeaderRow {
  variant: string; architecture: string; parameters: number;
  per_target: Record<string, { r2: number; rmse: number; mae: number; val_r2: number | null; n_test: number; pass: boolean }>;
  avg_r2: number | null; qualifies: boolean; covers_all: boolean; best: boolean;
}
export interface Leaderboard { rows: LeaderRow[]; best: string | null; r2_min: number; selected: string[]; all_targets: string[] }

export interface TargetInfo {
  target: string; label: string; unit: string; min: number; max: number; mean: number; median: number; default_tolerance: number;
}

export interface Recipe {
  recipe_id: string; family_id: string; family: string; sand: string; resin_family: string;
  inputs: Record<string, number>; organic_content_pct: number; mixing_capacity_kg: number; stca_mixing_stages: number;
  features: Record<string, number>;
  predicted: Record<string, number>; model_predictions: Record<string, Record<string, number>>;
  model_spread: Record<string, number>; error: Record<string, number>; abs_error_over_tol: Record<string, number>;
  within_tolerance: Record<string, boolean>; n_within: number; all_within: boolean; loss: number;
  novelty_sd: number; novelty: 'low' | 'medium' | 'high'; domain_checks: Record<string, boolean>; in_domain: boolean;
  nearest_existing: Record<string, number | string>;
  pareto_rank: number; pareto_optimal: boolean; pareto_best: boolean;
  objectives: Record<string, number>; score: number;
}

export interface DesignResult {
  variant: string; targets: Record<string, number>; tolerances: Record<string, number>; selected: string[];
  n_requested: number; n_returned: number; n_starts: number;
  families: { id: string; label: string; n: number; bounds: Record<string, [number, number]> }[];
  novelty_gate_sd: number; recipes: Recipe[]; pareto_axes: string[]; pareto_best: string | null; n_all_within: number;
  existing_meeting_request: Record<string, number | string>[];
  property_space: Record<string, number | string>[]; parallel: Record<string, number | string>[];
  decision_labels: Record<string, string>; notes: string[]; leaderboard: Leaderboard; auto_selected: boolean;
  created_at: string;
}
