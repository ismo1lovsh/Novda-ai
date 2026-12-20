/** Telefon: PDF'ni keshga yozib, "Ulashish" oynasini ochadi. */
import { fetch as expoFetch } from 'expo/fetch';
import { File, Paths } from 'expo-file-system';
import * as Sharing from 'expo-sharing';

import { ApiError, apiBase } from './api';

async function downloadPdf(path: string, body: unknown, name: string): Promise<void> {
  const r = await expoFetch(`${apiBase()}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new ApiError(r.status, await r.json().catch(() => null));
  const file = new File(Paths.cache, `${name}-${Date.now()}.pdf`);
  file.write(await r.bytes());
  if (await Sharing.isAvailableAsync()) {
    await Sharing.shareAsync(file.uri, { mimeType: 'application/pdf', dialogTitle: 'Novda AI — PDF' });
  }
}

export const downloadCostPdf = (body: unknown) => downloadPdf('/api/cost/pdf', body, 'novda-xarajat');
export const downloadPassportPdf = (body: unknown) => downloadPdf('/api/passport/pdf', body, 'novda-dorixona-pasporti');
