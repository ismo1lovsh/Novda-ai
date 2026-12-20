/** Telefon: ovozni serverga yuborish va TTS faylini saqlash (expo-file-system). */
import { fetch as expoFetch } from 'expo/fetch';
import { File, Paths } from 'expo-file-system';

import { apiBase } from './api';

export async function uploadRecording(uri: string, lang: string): Promise<string> {
  const f = new File(uri);
  const res = await f.upload(`${apiBase()}/api/voice/stt?lang=${encodeURIComponent(lang)}`, {
    httpMethod: 'POST',
    headers: { 'Content-Type': 'audio/m4a' },
    mimeType: 'audio/m4a',
  });
  const body = JSON.parse(res.body || '{}');
  if (res.status !== 200 || !body.text) throw new Error(body.reason || body.error || `HTTP ${res.status}`);
  return body.text as string;
}

/** TTS: serverdan audio olib, keshga yozadi va lokal URI qaytaradi. */
export async function fetchSpeech(text: string, lang: string): Promise<string> {
  const r = await expoFetch(`${apiBase()}/api/voice/tts`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text: text.slice(0, 1500), lang }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  const mime = r.headers.get('content-type') ?? 'audio/mpeg';
  const ext = mime.includes('wav') ? 'wav' : mime.includes('ogg') ? 'ogg' : 'mp3';
  const out = new File(Paths.cache, `novda-tts-${Date.now()}.${ext}`);
  out.write(await r.bytes());
  return out.uri;
}
