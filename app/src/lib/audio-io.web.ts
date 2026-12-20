/** Web: yozilgan ovoz blob URL ko'rinishida bo'ladi. */
import { apiBase } from './api';

export async function uploadRecording(uri: string, lang: string): Promise<string> {
  const blob = await (await fetch(uri)).blob();
  const r = await fetch(`${apiBase()}/api/voice/stt?lang=${encodeURIComponent(lang)}`, {
    method: 'POST',
    headers: { 'Content-Type': blob.type || 'audio/webm' },
    body: blob,
  });
  const body = await r.json().catch(() => ({}));
  if (!r.ok || !body.text) throw new Error(body.reason || body.error || `HTTP ${r.status}`);
  return body.text as string;
}

export async function fetchSpeech(text: string, lang: string): Promise<string> {
  const r = await fetch(`${apiBase()}/api/voice/tts`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text: text.slice(0, 1500), lang }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return URL.createObjectURL(await r.blob());
}
