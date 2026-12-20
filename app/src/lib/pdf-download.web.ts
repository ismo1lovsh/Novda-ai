/** Web: PDF'ni brauzer orqali yuklab oladi. */
import { ApiError, apiBase } from './api';

async function downloadPdf(path: string, body: unknown, filename: string): Promise<void> {
  const r = await fetch(`${apiBase()}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new ApiError(r.status, await r.json().catch(() => null));
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export const downloadCostPdf = (body: unknown) => downloadPdf('/api/cost/pdf', body, 'novda-xarajat-hisobi.pdf');
export const downloadPassportPdf = (body: unknown) => downloadPdf('/api/passport/pdf', body, 'novda-dorixona-pasporti.pdf');
