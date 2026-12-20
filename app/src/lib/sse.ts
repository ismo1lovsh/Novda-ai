/**
 * /api/chat — SSE oqimini o'qish (web va telefon uchun bitta kod).
 * Telefonda `expo/fetch` oqimli javob tanasini beradi; web'da brauzer fetch'i.
 */
import { fetch as expoFetch } from 'expo/fetch';

import { apiBase, type ChatEvent, type ChatRequest } from './api';

type Decoder = { decode: (b: Uint8Array, o?: { stream?: boolean }) => string };

function makeDecoder(): Decoder {
  if (typeof TextDecoder !== 'undefined') return new TextDecoder('utf-8');
  // Zaxira: oddiy UTF-8 dekoder (oqim bo'laklari orasida qolgan baytlarni saqlaydi)
  let rest: number[] = [];
  return {
    decode(b: Uint8Array) {
      const bytes = rest.concat(Array.from(b));
      rest = [];
      let out = '';
      let i = 0;
      while (i < bytes.length) {
        const c = bytes[i];
        const n = c < 0x80 ? 1 : c >= 0xf0 ? 4 : c >= 0xe0 ? 3 : c >= 0xc0 ? 2 : 1;
        if (i + n > bytes.length) {
          rest = bytes.slice(i);
          break;
        }
        let cp = n === 1 ? c : c & (0xff >> (n + 1));
        for (let k = 1; k < n; k++) cp = (cp << 6) | (bytes[i + k] & 0x3f);
        out += String.fromCodePoint(cp);
        i += n;
      }
      return out;
    },
  };
}

export async function streamChat(
  req: ChatRequest,
  onEvent: (e: ChatEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const resp = await expoFetch(apiBase() + '/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify(req),
    signal,
  });
  if (!resp.ok) {
    throw new Error(`HTTP ${resp.status}`);
  }
  const body = resp.body;
  if (!body) {
    // oqim bo'lmasa — butun matnni bir yo'la o'qiymiz
    parseChunk(await resp.text(), onEvent);
    return;
  }
  const reader = body.getReader();
  const dec = makeDecoder();
  let buf = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let idx: number;
    while ((idx = buf.indexOf('\n\n')) >= 0) {
      const block = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      parseChunk(block, onEvent);
    }
  }
  if (buf.trim()) parseChunk(buf, onEvent);
}

function parseChunk(block: string, onEvent: (e: ChatEvent) => void) {
  for (const raw of block.split('\n\n')) {
    const data = raw
      .split('\n')
      .filter((l) => l.startsWith('data:'))
      .map((l) => l.slice(5).trimStart())
      .join('\n');
    if (!data) continue;
    try {
      onEvent(JSON.parse(data) as ChatEvent);
    } catch {
      // yarim blok — e'tiborsiz
    }
  }
}
