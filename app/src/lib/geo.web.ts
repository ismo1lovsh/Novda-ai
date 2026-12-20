import type { GeoResult } from './geo';

export type { GeoResult } from './geo';

/** Web: navigator.geolocation (faqat xavfsiz sahifada — https yoki localhost). Bir marta, kuzatilmaydi. */
export function getDeviceLocation(): Promise<GeoResult> {
  if (typeof navigator === 'undefined' || !navigator.geolocation) return Promise.resolve({ ok: false, reason: 'unavailable' });
  if (typeof window !== 'undefined' && window.isSecureContext === false) return Promise.resolve({ ok: false, reason: 'insecure' });
  return new Promise((resolve) => {
    navigator.geolocation.getCurrentPosition(
      (p) => resolve({ ok: true, lat: p.coords.latitude, lon: p.coords.longitude, accuracy: p.coords.accuracy ?? null }),
      (e) => resolve({ ok: false, reason: e.code === 1 ? 'denied' : 'unavailable' }),
      { enableHighAccuracy: true, timeout: 15_000, maximumAge: 60_000 },
    );
  });
}
