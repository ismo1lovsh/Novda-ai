/**
 * Novda server bilan aloqa. Manzil:
 *  - EXPO_PUBLIC_API_URL (agar berilgan bo'lsa), aks holda
 *  - web: sahifa ochilgan kompyuterning :8000 porti,
 *  - telefon (Expo Go): Metro serveri turgan kompyuter IP'si, :8000 port.
 */
import Constants from 'expo-constants';
import { Platform } from 'react-native';

export function apiBase(): string {
  const env = process.env.EXPO_PUBLIC_API_URL;
  if (env) return env.replace(/\/$/, '');
  if (Platform.OS === 'web' && typeof window !== 'undefined' && window.location?.hostname) {
    return `${window.location.protocol}//${window.location.hostname}:8000`;
  }
  const hostUri = Constants.expoConfig?.hostUri ?? '';
  const host = hostUri.split(':')[0];
  return host ? `http://${host}:8000` : 'http://localhost:8000';
}

// ------------------------------------------------------------------ turlar

export type Source = {
  id: string;
  key: string;
  type: 'excel' | 'lex' | 'siat' | 'osm' | string;
  title: string;
  number?: string | null;
  date?: string | null;
  detail?: string | null;
  url?: string | null;
  updated?: string | null;
  doc_key?: string;
  lang?: string;
};

export type PriceRow = {
  trade_name: string;
  mnn: string;
  manufacturer: string;
  package: string;
  dosage_form?: string;
  reg_number?: string;
  currency?: string;
  ceiling_price?: number | null;
  wholesale_uzs?: number | null;
  retail_uzs?: number | null;
  source_row?: number;
};

export type PriceCard = {
  type: 'price';
  query: string;
  match: { name: string; type: string; score: number };
  total: number;
  rows: PriceRow[];
  analogs?: PriceRow[];
  other_matches?: { name: string; type: string }[];
  source_id: string;
  updated?: string | null;
};

export type LawItem = {
  doc_key: string;
  doc_title: string;
  doc_number?: string | null;
  doc_date?: string | null;
  article: string;
  article_title?: string | null;
  chapter?: string | null;
  text: string;
  full: boolean;
  url: string;
  lang: string;
  lang_note?: string | null;
  source_id: string;
  updated?: string | null;
};

export type LawCard = { type: 'law'; items: LawItem[] };

export type DistrictStats = {
  district_id: string;
  region: string;
  district: string;
  kind: string;
  pharmacies_count: number;
  population?: number | null;
  population_year?: number | null;
  pharmacies_per_10k?: number | null;
  region_pharmacies?: number | null;
  region_per_10k?: number | null;
  hospitals?: number | null;
  hospitals_year?: number | null;
  polyclinics?: number | null;
  doctors?: number | null;
  avg_wage?: number | null;
  avg_wage_year?: number | null;
  area_km2?: number | null;
  center?: [number, number];
  bbox?: [number, number, number, number] | null;
  geo_precision?: Record<string, number>;
  osm_health?: Record<string, number>;
  ratio_to_region?: number | null;
  people_per_pharmacy?: number | null;
};

export type Nearby = {
  point: [number, number];
  radii: number[];
  pharmacies: Record<string, number>;
  pharmacies_mfy?: Record<string, number>;
  osm_pharmacies_unmatched?: Record<string, number>;
  health: Record<string, Record<string, number>>;
  nearest_pharmacies?: { name: string; distance_m: number; precision?: string }[];
  nearest_health?: { name: string; distance_m: number; kind?: string }[];
};

export type MapPayload = {
  type: 'map';
  center: [number, number];
  bbox: [number, number, number, number] | null;
  marker: [number, number] | null;
  circles: number[];
  districts: unknown;
  layers: string[];
  attribution: string;
};

export type Assess = { density_level: 'low' | 'avg' | 'high'; ratio_to_region?: number | null; rural?: boolean };

export type LocationCard = {
  type: 'location';
  stats: DistrictStats;
  neighbors: { district_id: string; district: string; region?: string; pharmacies_count: number; population?: number; pharmacies_per_10k?: number | null }[];
  nearby: Nearby | null;
  assess: Assess;
  ambiguous?: boolean;
  map: MapPayload | null;
  source_ids: string[];
};

export type CostStartCard = { type: 'cost_start'; official: { bhm?: number; fee_app?: number; fee_duty?: number; min_area?: number } };
export type NoticeCard = { type: 'notice'; kind: 'missing' | 'medical' | 'other_biz' | 'no_ai' | string; what?: string };
export type QuickActionsCard = { type: 'quick_actions' };
export type AskLocationCard = { type: 'ask_location' };

/** «Mening yonimda»: 1 km ichidagi dorixonalar. Aniq — faqat «uy»/«ko'cha»; MFY — taxminiy (sanoqqa kirmaydi). */
export type NearPharmacy = { name: string; address: string | null; precision: string; lat: number; lon: number; distance_m: number; row: number };
export type NearResult = {
  radius: number; exact: NearPharmacy[]; approx: NearPharmacy[];
  district: { district_id: string; name: string; region: string } | null; district_unknown: number;
  counts: { exact: number; approx: number }; outside: boolean;
};
/** Faqat qurilmada yaratiladigan kartochka (serverga ham, AI'ga ham bormaydi). */
export type NearCard = {
  type: 'near';
  status: 'locating' | 'denied' | 'unavailable' | 'insecure' | 'searching' | 'done' | 'error';
  point?: [number, number] | null;
  result?: NearResult | null;
  at: number;
};

export type CostRow = {
  key: string; label: string; amount: number | null; tag: 'official' | 'user' | 'mixed' | string; tag_label?: string;
  note?: string | null; source?: any;
};
export type CostResult = {
  initial?: CostRow[]; monthly?: CostRow[]; references?: CostRow[];
  totals?: { initial?: number | null; monthly?: number | null; initial_official?: number | null };
  missing?: string[]; warnings?: { text: string; source?: any }[];
  location?: { stats?: Partial<DistrictStats>; assess?: Assess; nearby?: Nearby | null } | null;
  official?: Record<string, number>;
};
export type CostCard = { type: 'cost'; result: CostResult };

export type RegionCard = {
  type: 'region'; region: string; region_per_10k?: number | null; region_pharmacies?: number | null;
  districts: { district_id: string; district: string; pharmacies_count: number; per_10k: number | null }[];
  source_id?: string;
};

export type Card =
  | PriceCard | LawCard | LocationCard | CostStartCard | NoticeCard | QuickActionsCard | AskLocationCard | CostCard | RegionCard | NearCard;

export type ChatMeta = {
  type: 'meta'; intent: string; lang: string; credit_kind: string; credits_charged: number; flags: string[];
  mode?: 'ai' | 'template'; reason?: string;
};
export type Credits = { tariff: string; balance: number; period?: string; monthly?: number; allows?: string[] };
export type ChatDone = {
  type: 'done'; writer: string; mode?: 'ai' | 'template'; grounded: boolean; credits: Credits | null; tools?: string[];
};

export type ChatEvent =
  | ChatMeta
  | { type: 'card'; card: Card }
  | { type: 'delta'; text: string }
  | { type: 'reset'; reason?: string }
  | { type: 'sources'; sources: Source[] }
  | { type: 'status'; stage: string; tool?: string }
  | { type: 'project'; patch: Record<string, any> }
  | { type: 'mode'; mode: 'template' | 'ai'; reason?: string }
  | ChatDone
  | { type: 'error'; code: string; needed?: number; balance?: number; message?: string };

/** Serverga boradigan profil qismi — faqat biznes ma'lumoti (ism, JShShIR yo'q). */
export type ProfilePart = { region?: string | null; district_id?: string | null; stage?: string | null };

export type HistoryItem = { role: 'user' | 'assistant'; text: string };

export type ChatRequest = {
  message: string;
  lang: string;
  device_id: string;
  profile?: ProfilePart | null;
  history?: HistoryItem[];
  passport?: Record<string, unknown> | null;
  point?: [number, number] | null;
  deep?: boolean;
  voice?: boolean;
};

// ------------------------------------------------------------------ oddiy so'rovlar

export class ApiError extends Error {
  status: number;
  body: any;
  constructor(status: number, body: any) {
    super(typeof body?.detail === 'string' ? body.detail : `HTTP ${status}`);
    this.status = status;
    this.body = body;
  }
}

export async function getJSON<T>(path: string, params?: Record<string, string | number | undefined | null>): Promise<T> {
  const q = params
    ? '?' + Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '')
        .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`).join('&')
    : '';
  const r = await fetch(apiBase() + path + q);
  const body = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(r.status, body);
  return body as T;
}

export async function postJSON<T>(path: string, data: unknown): Promise<T> {
  const r = await fetch(apiBase() + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  const body = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(r.status, body);
  return body as T;
}

// ------------------------------------------------------------------ ma'lumotnoma turlari

export type Health = {
  ok: boolean;
  model: string;
  llm: boolean;
  llm_active?: boolean;
  auth?: 'oneid' | 'demo';
  data_mode: string;
  voice: { provider: string; available: boolean; reason?: string };
  loaded_at: string;
  rows: Record<string, number>;
};

export type RegionList = {
  regions: { region: string; districts: { district_id: string; name: string; pharmacies: number; per_10k: number | null; center: [number, number] }[] }[];
};

export type Tariff = { id: string; name: string; price_uzs: number; monthly_credits: number; features: string[]; popular: boolean };
export type TariffsResp = {
  tariffs: Tariff[];
  costs: Record<string, number>;
  topup: { credits: number; price_uzs: number };
  payment: { available: boolean; providers: string[] };
  demo_mode: boolean;
};

export type MetaResp = {
  tables: { table_name: string; rows: number; source: string; fetched_at: string | null; built_at?: string; note?: string }[];
  laws: { doc_key: string; title: string; number?: string; date?: string; url: string; url_ru?: string; in_force?: boolean; fetched_at?: string; note?: string }[];
  geocode: { precision_counts: Record<string, number>; total: number; status?: any };
  build: string | null;
  siat: { id: number; code: string; name: string; rows: number; districts: number; years: string; ok: boolean }[] | null;
  official: Record<string, number>;
};

export type ChecklistItem = {
  id: string; group: 'docs' | 'req'; article: string; title: string; text: string; critical: boolean; url: string;
};
export type ChecklistResp = {
  items: ChecklistItem[]; doc_title: string | null; doc_number?: string | null; doc_date?: string | null; url: string | null;
  lang_note?: string | null; fetched_at?: string | null;
};

export type AuthStatus = { mode: 'oneid' | 'demo'; configured: boolean; base_url: string; ready: boolean };
export type OneIdUser = {
  user_id?: string; first_name?: string; last_name?: string; middle_name?: string; full_name?: string; birth_date?: string;
  birth_place?: string; gender?: string; citizenship?: string; nationality?: string; address?: string; phone?: string;
  email?: string; tin?: string; user_type?: string; pin?: string | null; pin_masked?: string | null;
  source: 'oneid' | 'demo'; demo: boolean;
};

export type ArticleResp = {
  doc_key: string; doc_title: string; doc_number?: string; doc_date?: string; article: string; lang: string; url: string;
  fetched_at?: string; text: string;
};

export const api = {
  health: () => getJSON<Health>('/api/health'),
  meta: () => getJSON<MetaResp>('/api/meta'),
  tariffs: () => getJSON<TariffsResp>('/api/tariffs'),
  regions: () => getJSON<RegionList>('/api/regions'),
  credits: (device_id: string) => getJSON<Credits>('/api/credits', { device_id }),
  demoActivate: (device_id: string, tariff: string) => postJSON<Credits>('/api/credits/demo-activate', { device_id, tariff }),
  article: (doc_key: string, article: string, lang?: string) => getJSON<ArticleResp>('/api/laws/article', { doc_key, article, lang }),
  district: (p: { district_id?: string; q?: string; lat?: number; lon?: number }) => getJSON<any>('/api/location/district', p),
  mapConfig: () => getJSON<MapConfig>('/api/map/config'),
  /** Koordinata so'rov tanasida (URL'da emas): serverda saqlanmaydi, logga tushmaydi. */
  nearby: (lat: number, lon: number) => postJSON<NearResult>('/api/nearby', { lat, lon, radius: 1000 }),
  voiceStatus: () => getJSON<{ provider: string; available: boolean; reason?: string }>('/api/voice/status'),
  costGroups: (lang: string) => getJSON<any>('/api/cost/groups', { lang }),
  costCalc: (body: any) => postJSON<any>('/api/cost/calc', body),
  checklist: (lang: string) => getJSON<ChecklistResp>('/api/license/checklist', { lang }),
  passportDoc: (doc: string, k: string) =>
    getJSON<{ doc_no: string; created: string; lang: string; passport: Record<string, any> }>(`/api/passport/doc/${encodeURIComponent(doc)}`, { k }),
  authStatus: () => getJSON<AuthStatus>('/api/auth/status'),
  authStart: (app_redirect: string) => getJSON<{ mode: 'oneid' | 'demo'; url?: string; error?: string }>('/api/auth/oneid/start', { app_redirect }),
  authDemo: () => postJSON<{ ticket: string }>('/api/auth/demo', {}),
  authRedeem: (ticket: string) => postJSON<{ user: OneIdUser }>('/api/auth/redeem', { ticket }),
  authLogout: () => postJSON<{ ok: boolean }>('/api/auth/logout', {}),
};

/** Qaysi xarita ishlaydi: Yandex (3D + panorama) yoki zaxira Leaflet. Kalit bu javobda yo'q. */
export type MapConfig = { engine: 'yandex' | 'leaflet'; reason: 'nokey' | 'badkey' | 'offline' | 'load' | null; panorama: boolean; lang: string };

/** Yandex ko'cha panoramasi sahifasi (JS API 2.1). */
export function panoUrl(p: { lat: number; lon: number; lang: string; theme: string; name?: string | null }): string {
  const q = new URLSearchParams({ lat: String(p.lat), lon: String(p.lon), lang: p.lang, theme: p.theme });
  if (p.name) q.set('name', p.name.slice(0, 120));
  return `${apiBase()}/pano?${q.toString()}`;
}

/** «Mening yonimda» xaritasi: nuqta URL'ning #p= qismida — bu qism serverga yuborilmaydi. still — radarsiz. */
export function nearMapUrl(p: { lat: number; lon: number; lang: string; theme: string; still?: boolean }): string {
  const q = new URLSearchParams({ mode: 'near', lang: p.lang, theme: p.theme });
  return `${apiBase()}/map?${q.toString()}#p=${p.lat.toFixed(5)},${p.lon.toFixed(5)}${p.still ? '&still=1' : ''}`;
}

export function mapUrl(p: { district_id?: string | null; region?: string | null; lat?: number; lon?: number; lang: string; theme: string }): string {
  const q = new URLSearchParams();
  if (p.district_id) q.set('district_id', p.district_id);
  if (p.region) q.set('region', p.region);
  if (p.lat != null && p.lon != null) {
    q.set('lat', String(p.lat));
    q.set('lon', String(p.lon));
  }
  q.set('lang', p.lang);
  q.set('theme', p.theme);
  return `${apiBase()}/map?${q.toString()}`;
}
