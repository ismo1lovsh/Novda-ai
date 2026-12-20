import * as Location from 'expo-location';

/** Qurilma joylashuvi natijasi. Koordinata hech qayerga yozilmaydi — faqat shu qidiruv uchun. */
export type GeoResult =
  | { ok: true; lat: number; lon: number; accuracy: number | null }
  | { ok: false; reason: 'denied' | 'unavailable' | 'insecure' };

const TIMEOUT = 15_000;

/** Telefon: expo-location orqali bir marta (fonda kuzatilmaydi). */
export async function getDeviceLocation(): Promise<GeoResult> {
  try {
    const perm = await Location.requestForegroundPermissionsAsync();
    if (!perm.granted) return { ok: false, reason: 'denied' };
    const pos = await Promise.race([
      Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced }),
      new Promise<null>((resolve) => setTimeout(() => resolve(null), TIMEOUT)),
    ]);
    const p = pos ?? (await Location.getLastKnownPositionAsync({ maxAge: 5 * 60_000 }));
    if (!p) return { ok: false, reason: 'unavailable' };
    return { ok: true, lat: p.coords.latitude, lon: p.coords.longitude, accuracy: p.coords.accuracy ?? null };
  } catch {
    return { ok: false, reason: 'unavailable' };
  }
}
