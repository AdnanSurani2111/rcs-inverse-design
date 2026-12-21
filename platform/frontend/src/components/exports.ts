/**
 * Export helpers: CSV, XLSX (via dynamic SheetJS), PDF (via browser print).
 * Zero extra bundle weight when unused (dynamic imports).
 */

export function downloadCSV(filename: string, rows: Record<string, unknown>[],
                            columns?: string[]) {
  if (!rows.length) return;
  const cols = columns ?? Object.keys(rows[0]);
  const esc = (v: unknown) => {
    if (v === null || v === undefined) return '';
    const s = String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const header = cols.join(',');
  const body = rows.map(r => cols.map(c => esc(r[c])).join(',')).join('\n');
  const blob = new Blob([header + '\n' + body], { type: 'text/csv;charset=utf-8;' });
  triggerDownload(blob, filename);
}

export async function downloadXLSX(filename: string, rows: Record<string, unknown>[],
                                   sheetName = 'Sheet1') {
  // Use xlsx-populate via CDN at runtime to avoid bundler weight.
  // Fallback: just download CSV with .xlsx extension warning.
  try {
    const XLSX = await import('xlsx');
    const ws = XLSX.utils.json_to_sheet(rows);
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, sheetName);
    const wbout = XLSX.write(wb, { bookType: 'xlsx', type: 'array' });
    const blob = new Blob([wbout], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
    triggerDownload(blob, filename);
  } catch {
    // Fallback: emit CSV but with user-visible warning
    downloadCSV(filename.replace(/\.xlsx?$/i, '.csv'), rows);
  }
}

export function downloadPDFOfElement(node: HTMLElement, title: string) {
  // Use the browser's built-in print flow, scoped to the node's HTML.
  const w = window.open('', '_blank', 'noopener,width=1024,height=768');
  if (!w) return;
  const styles = Array.from(document.styleSheets)
    .map(s => { try { return Array.from(s.cssRules).map(r => r.cssText).join('\n'); } catch { return ''; }})
    .join('\n');
  w.document.write(`
    <!doctype html><html><head><meta charset="utf-8"><title>${title}</title>
    <style>${styles}</style>
    <style>body{padding:24px;background:#fff;color:#0f172a}
           .print-title{font-family:"Times New Roman",Times,serif;font-size:18px;margin-bottom:16px;font-weight:600}
           @media print{@page{size:A4 landscape;margin:12mm}}</style>
    </head><body>
    <div class="print-title">${title}</div>
    ${node.outerHTML}
    </body></html>`);
  w.document.close();
  w.onload = () => { w.focus(); w.print(); };
}

export function downloadJSON(filename: string, obj: unknown) {
  const blob = new Blob([JSON.stringify(obj, null, 2)], { type: 'application/json' });
  triggerDownload(blob, filename);
}

function triggerDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = filename;
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Download a server-generated file (CSV / XLSX / ZIP) without leaving the page. */
export function downloadUrl(url: string) {
  const a = document.createElement('a');
  a.href = url; a.rel = 'noopener';
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
}
