import axios from 'axios';
import type {
  CleanResult, JobInfo, MergeReport, PageData, SessionState, TargetCandidate, Validation,
} from '../types';

export const api = axios.create({ baseURL: '/api/v1', timeout: 300000 });

type WithState<T> = T & { state: SessionState };

export const DS = {
  upload: (sid: string, kind: 'factory' | 'literature' | 'quality', f: File) => {
    const fd = new FormData(); fd.append('file', f);
    return api.post<WithState<{ file: any; validation?: Validation; preview?: PageData }>>(`/ds/${sid}/upload/${kind}`, fd)
      .then(r => r.data);
  },
  remove: (sid: string, kind: string) => api.delete<{ state: SessionState }>(`/ds/${sid}/upload/${kind}`).then(r => r.data),
  preview: (sid: string, name: string, page = 1, pageSize = 25) =>
    api.get<PageData>(`/ds/${sid}/preview/${name}`, { params: { page, page_size: pageSize } }).then(r => r.data),
  clean: (sid: string, kind: string) =>
    api.post<WithState<{ result: CleanResult; preview: PageData }>>(`/ds/${sid}/clean/${kind}`).then(r => r.data),
  cleanResult: (sid: string, kind: string) => api.get<{ result: CleanResult }>(`/ds/${sid}/clean/${kind}`).then(r => r.data),
  merge: (sid: string, methodCheck: boolean) =>
    api.post<WithState<{ job: JobInfo }>>(`/ds/${sid}/merge`, { method_check: methodCheck }).then(r => r.data),
  job: (sid: string) => api.get<WithState<{ job: JobInfo | null }>>(`/ds/${sid}/job`).then(r => r.data),
  report: (sid: string) => api.get<MergeReport>(`/ds/${sid}/report`).then(r => r.data),
  targets: (sid: string) =>
    api.get<{ candidates: TargetCandidate[]; selected: string[]; modelled: string[] }>(`/ds/${sid}/targets`).then(r => r.data),
  setTargets: (sid: string, targets: string[]) =>
    api.put<{ state: SessionState }>(`/ds/${sid}/targets`, { targets }).then(r => r.data),
  fileUrl: (sid: string, name: string) => `/api/v1/ds/${sid}/download/${name}`,
  zipUrl: (sid: string) => `/api/v1/ds/${sid}/download-all`,
};

export const Design = {
  setup: (sid: string) => api.get<any>(`/design/${sid}/setup`).then(r => r.data),
  diagnostics: (sid: string, model: string) => api.get<any>(`/design/${sid}/diagnostics/${model}`).then(r => r.data),
  run: (sid: string, body: { model: string; targets: Record<string, number>; n_recipes: number; reverse_seed: number; sand_batch_kg: number }) =>
    api.post<WithState<{ job: JobInfo }>>(`/design/${sid}/run`, body).then(r => r.data),
  job: (sid: string) => api.get<WithState<{ job: any }>>(`/design/${sid}/job`).then(r => r.data),
  result: (sid: string) => api.get<any>(`/design/${sid}/result`).then(r => r.data),
  exportUrl: (sid: string, kind: 'manufacturing' | 'lbfgsb' | 'pareto' | 'all' | 'zip', sandKg = 100) =>
    `/api/v1/design/${sid}/export/${kind}?sand_batch_kg=${encodeURIComponent(sandKg)}`,
  fileUrl: (sid: string, path: string) => `/api/v1/design/${sid}/file?path=${encodeURIComponent(path)}`,
};

export const VPE = {
  candidates: (sid: string) => api.get<any>(`/vpe/${sid}/candidates`).then(r => r.data),
  generate: (sid: string, body: Record<string, unknown>) => api.post<any>(`/vpe/${sid}/generate`, body).then(r => r.data),
  protocol: (sid: string) => api.get<any>(`/vpe/${sid}/protocol`).then(r => r.data),
  feedback: (sid: string, body: Record<string, unknown>) => api.post<any>(`/vpe/${sid}/feedback`, body).then(r => r.data),
  deleteFeedback: (sid: string, id: string) => api.delete<any>(`/vpe/${sid}/feedback/${id}`).then(r => r.data),
  fileUrl: (sid: string, kind: string) => `/api/v1/vpe/${sid}/download/${kind}`,
  m3detail: (sid: string, recipeId: string) => api.get<any>(`/vpe/${sid}/m3detail`, { params: { recipe_id: recipeId } }).then(r => r.data),
  review: (sid: string, body: Record<string, unknown>) => api.post<any>(`/vpe/${sid}/review`, body).then(r => r.data),
  validationCsvUrl: (sid: string) => `/api/v1/vpe/${sid}/validation.csv`,
};

export const M4 = {
  overview: () => api.get<any>('/m4/overview').then(r => r.data),
  section: (step: string, params: { tag?: string; model?: string } = {}) =>
    api.get<any>(`/m4/section/${step}`, { params }).then(r => r.data),
  doeDetail: (doeId: string, tag = 'default') => api.get<any>('/m4/doe-detail', { params: { doe_id: doeId, tag } }).then(r => r.data),
  doeCandidatesUrl: (fmt: 'csv' | 'xlsx', tag = 'default') => `/api/v1/m4/doe-candidates.${fmt}?tag=${encodeURIComponent(tag)}`,
  doeValidationUrl: (tag = 'default') => `/api/v1/m4/doe-validation.csv?tag=${encodeURIComponent(tag)}`,
  fileUrl: (path: string) => `/api/v1/m4/file?path=${encodeURIComponent(path)}`,
  zipUrl: () => '/api/v1/m4/download-all',
  ack: (sid: string) => api.post<{ state: SessionState }>(`/m4/${sid}/ack`).then(r => r.data),
};

export const Dash = {
  get: (sid: string) => api.get<any>(`/dashboard/${sid}`).then(r => r.data),
};

/** Extract a readable message (and optional per-field errors) from an API error. */
export function apiErr(e: unknown, fallback = 'Request failed'): { message: string; fields: Record<string, string> } {
  const err = e as { response?: { data?: { detail?: unknown } }; message?: string };
  const d = err.response?.data?.detail;
  if (d && typeof d === 'object' && !Array.isArray(d)) {
    const o = d as { message?: string; fields?: Record<string, string> };
    return { message: o.message ?? fallback, fields: o.fields ?? {} };
  }
  if (Array.isArray(d)) return { message: d.map((x: any) => x.msg).join('; '), fields: {} };
  if (typeof d === 'string') return { message: d, fields: {} };
  return { message: err.message ?? fallback, fields: {} };
}
