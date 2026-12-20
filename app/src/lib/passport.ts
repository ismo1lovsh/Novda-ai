/**
 * "Mening dorixonam" — dorixona pasporti (biznes reja). Chat davomida serverdan keladigan "project" yamoqlari
 * (patch) bilan to'ladi; foydalanuvchi panelda o'zi ham o'zgartirishi mumkin.
 */

export type CostLine = { key?: string; label: string; amount: number | null; tag: string; tag_label?: string; src?: string | null };

export type Passport = {
  location?: {
    district_id?: string | null; district?: string | null; region?: string | null; kind?: string | null;
    pharmacies_count?: number | null; population?: number | null; per_10k?: number | null; region_per_10k?: number | null;
    density_level?: 'low' | 'avg' | 'high' | null; lat?: number | null; lon?: number | null; label?: string | null;
    nearby?: { pharmacies_500?: number | null; pharmacies_1000?: number | null } | null;
  } | null;
  building?: { type?: 'own' | 'rent' | 'buy' | null; area_m2?: number | null; rent_month?: number | null; buy_price?: number | null } | null;
  license?: { checked: string[] } | null;
  cost?: {
    totals?: { initial?: number | null; monthly?: number | null; initial_official?: number | null } | null;
    missing?: string[]; initial?: CostLine[]; monthly?: CostLine[]; inputs?: Record<string, unknown>;
  } | null;
  assortment?: { groups: string[] } | null;
  staff?: { staff_count?: number | null; salary?: number | null; hours?: string | null } | null;
  budget?: number | null;
  notes?: string | null;
  drugs_seen?: { name: string; total?: number; min_retail?: number | null }[];
  laws_seen?: { doc_key: string; article: string; doc_title?: string }[];
  updatedAt?: number;
};

export const SECTIONS = ['place', 'building', 'license', 'cost', 'assortment'] as const;
export type SectionId = (typeof SECTIONS)[number];

/** Har bo'lim to'ldirilganmi (novda bargi yashil bo'ladi). */
export function filledSections(p: Passport | null | undefined, licenseTotal = 0): Record<SectionId, boolean> {
  const b = p?.building ?? {};
  return {
    place: !!(p?.location?.district_id || p?.location?.label),
    building: !!(b.type && (b.area_m2 || b.type === 'own')),
    license: !!(p?.license?.checked?.length && (licenseTotal === 0 || p.license.checked.length >= Math.ceil(licenseTotal / 2))),
    cost: !!(p?.cost?.totals && (p.cost.totals.initial != null || p.cost.totals.monthly != null)),
    assortment: !!(p?.assortment?.groups?.length),
  };
}

function mergeUnique<T>(a: T[] | undefined, b: T[] | undefined, key: (x: T) => string): T[] {
  const out = [...(a ?? [])];
  const seen = new Set(out.map(key));
  for (const x of b ?? []) {
    const k = key(x);
    if (!seen.has(k)) {
      out.push(x);
      seen.add(k);
    }
  }
  return out.slice(-30);
}

/** Serverdan kelgan "project" yamog'ini pasportga qo'shadi. */
export function applyPatch(p: Passport, patch: Record<string, any>): Passport {
  const next: Passport = { ...p, updatedAt: Date.now() };
  if (patch.location) {
    const old = p.location ?? {};
    // boshqa tuman tanlansa eski nuqta/mo'ljal o'chadi
    const sameDistrict = !patch.location.district_id || patch.location.district_id === old.district_id;
    next.location = { ...(sameDistrict ? old : {}), ...patch.location };
  }
  if (patch.building) next.building = { ...(p.building ?? {}), ...patch.building };
  if (patch.cost) next.cost = patch.cost;
  if (patch.assortment?.groups) next.assortment = { groups: Array.from(new Set(patch.assortment.groups as string[])) };
  if (patch.staff) next.staff = { ...(p.staff ?? {}), ...patch.staff };
  if (patch.budget != null) next.budget = patch.budget;
  if (patch.notes) next.notes = patch.notes;
  if (patch.drugs_seen) next.drugs_seen = mergeUnique(p.drugs_seen, patch.drugs_seen, (x) => x.name);
  if (patch.laws_seen) next.laws_seen = mergeUnique(p.laws_seen, patch.laws_seen, (x) => `${x.doc_key}:${x.article}`);
  return next;
}

/** Claude kontekstiga yuboriladigan qisqa pasport (shaxsiy ma'lumotsiz). */
export function passportForServer(p: Passport | null | undefined): Record<string, unknown> | null {
  if (!p) return null;
  const { location, building, license, cost, assortment, staff, budget, notes } = p;
  const out: Record<string, unknown> = {};
  if (location) out.location = location;
  if (building) out.building = building;
  if (license?.checked?.length) out.license = { checked_count: license.checked.length };
  if (cost) out.cost = { totals: cost.totals, missing: cost.missing, inputs: cost.inputs };
  if (assortment) out.assortment = assortment;
  if (staff) out.staff = staff;
  if (budget != null) out.budget = budget;
  if (notes) out.notes = notes;
  return Object.keys(out).length ? out : null;
}
