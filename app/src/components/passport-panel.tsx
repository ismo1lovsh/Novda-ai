/**
 * "Mening dorixonam" — dorixona pasporti paneli. Suhbat davomida o'zi to'ladi (server "project" yamoqlari),
 * foydalanuvchi bino, litsenziya ro'yxati va assortimentni shu yerda o'zi ham belgilaydi.
 * Har bo'lim yonidagi barg to'ldirilganda yashil bo'ladi; yuqoridagi novda shu barglar bilan o'sadi.
 */
import { useQuery } from '@tanstack/react-query';
import { router } from 'expo-router';
import * as WebBrowser from 'expo-web-browser';
import { useMemo, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Modal, Platform, Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, { Path } from 'react-native-svg';

import { api, ApiError, mapUrl, type ChecklistItem } from '@/lib/api';
import { fmtMoney, fmtNum, parseNum } from '@/lib/format';
import { filledSections, type Passport, type SectionId } from '@/lib/passport';
import { downloadPassportPdf } from '@/lib/pdf-download';
import { useApp } from '@/lib/store';
import { radius, space } from '@/lib/theme';
import { useColors, useScheme } from '@/lib/use-colors';
import { useCredits } from '@/lib/use-credits';

import { LocationMap } from './location-map';
import { IslimiCorner } from './patterns';
import { Seedling } from './seedling';
import { Badge, Btn, Chip, Field, Icon, Row, Segmented, Txt } from './ui';

export function useChecklist() {
  const { i18n } = useTranslation();
  return useQuery({ queryKey: ['checklist', i18n.language], queryFn: () => api.checklist(i18n.language), staleTime: 3_600_000 });
}

/** Pasport bo'limlari holati (novda barglari uchun). */
export function usePassportProgress(p: Passport | null | undefined) {
  const chk = useChecklist();
  const f = filledSections(p, chk.data?.items.length ?? 0);
  const arr = [f.place, f.building, f.license, f.cost, f.assortment];
  return { filled: f, arr, count: arr.filter(Boolean).length };
}

/** PDF muqovasi uchun ism (OneID). Faqat shu so'rovda serverga boradi: saqlanmaydi, AI'ga yuborilmaydi. */
function ownerName(u: { first_name?: string; last_name?: string; middle_name?: string; full_name?: string } | null): string | null {
  if (!u) return null;
  const raw = [u.last_name, u.first_name, u.middle_name].filter(Boolean).join(' ') || u.full_name || '';
  // OneID ko'pincha KATTA harf bilan beradi: "ALIYEV VALI" -> "Aliyev Vali" (G'ANIYEV -> G'aniyev)
  const name = raw.trim().split(/\s+/).map((w) => (w ? w[0].toUpperCase() + w.slice(1).toLowerCase() : w)).join(' ');
  return name || null;
}

function Leaf({ on, size = 20 }: { on: boolean; size?: number }) {
  const c = useColors();
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      <Path d="M4 20 C 3 11, 9 4, 20 3 C 21 13, 14 20, 4 20 Z" fill={on ? c.leafOn : 'none'} stroke={on ? c.leafOn : c.leafOff} strokeWidth={1.8} />
      <Path d="M5 19 C 9 14, 13 10, 17 6" stroke={on ? '#FFFFFF' : c.leafOff} strokeWidth={1.3} fill="none" strokeLinecap="round" />
    </Svg>
  );
}

function Section({ id, title, on, children, defaultOpen = true }: {
  id: SectionId; title: string; on: boolean; children: ReactNode; defaultOpen?: boolean;
}) {
  const c = useColors();
  const [open, setOpen] = useState(defaultOpen);
  return (
    <View style={[styles.section, { backgroundColor: c.surface, borderColor: on ? c.leafOn : c.border }]} testID={`passport-${id}`}>
      <Pressable onPress={() => setOpen(!open)} style={styles.sectionHead} accessibilityRole="button">
        <Row gap={8} style={{ flex: 1 }}>
          <Leaf on={on} />
          <Txt bold size={16} style={{ color: c.lapis }}>{title}</Txt>
        </Row>
        <Icon name={open ? 'chevron-up' : 'chevron-down'} size={18} color={c.textMuted} />
      </Pressable>
      {open ? <View style={{ paddingHorizontal: space.md, paddingBottom: space.md, gap: 6 }}>{children}</View> : null}
    </View>
  );
}

function NumField({ label, value, onCommit, hint }: { label: string; value?: number | null; onCommit: (n: number | null) => void; hint?: string }) {
  const [s, setS] = useState(value != null ? String(value) : '');
  const [prev, setPrev] = useState(value);
  if (value !== prev) {
    // qiymat tashqaridan (chatdan) o'zgardi — maydonni yangilaymiz (foydalanuvchi yozayotgan qiymat bilan bir xil bo'lsa tegmaymiz)
    setPrev(value);
    if (parseNum(s) !== (value ?? null)) setS(value != null ? String(value) : '');
  }
  return (
    <Field numeric label={label} value={s} hint={hint}
      onChangeText={(x) => {
        setS(x);
        onCommit(parseNum(x));
      }} />
  );
}

export function PassportPanel({ showHeader = true }: { showHeader?: boolean }) {
  const { t, i18n } = useTranslation();
  const c = useColors();
  const scheme = useScheme();
  const lang = i18n.language;
  const { active, updatePassport, ask, deviceId, user } = useApp();
  const { setCredits } = useCredits();
  const p = active.passport ?? {};
  const convId = active.id;
  const { filled, arr, count } = usePassportProgress(p);
  const chk = useChecklist();
  const groups = useQuery({ queryKey: ['cost-groups', lang], queryFn: () => api.costGroups(lang), staleTime: 3_600_000 });
  const [openItem, setOpenItem] = useState<string | null>(null);
  const [pdfBusy, setPdfBusy] = useState(false);
  const [pdfErr, setPdfErr] = useState<{ msg: string; tariffs: boolean } | null>(null);
  const set = (fn: (p: Passport) => Passport) => updatePassport(convId, fn);
  const checked = useMemo(() => new Set(p.license?.checked ?? []), [p.license?.checked]);
  const loc = p.location;
  const b = p.building ?? {};
  const minArea = groups.data?.official?.min_area ?? null;
  const lvl = loc?.density_level;
  const lvlColor = lvl === 'low' ? c.primary : lvl === 'high' ? c.terracotta : c.warn;

  const toggle = (id: string) =>
    set((x) => {
      const cur = new Set(x.license?.checked ?? []);
      if (cur.has(id)) cur.delete(id);
      else cur.add(id);
      return { ...x, license: { checked: [...cur] }, updatedAt: Date.now() };
    });

  const pdf = async () => {
    setPdfBusy(true);
    setPdfErr(null);
    try {
      await downloadPassportPdf({ device_id: deviceId, lang, passport: p, owner_name: ownerName(user) });
      api.credits(deviceId).then(setCredits).catch(() => {});
    } catch (e) {
      const bd = (e as ApiError).body;
      const paid = bd?.error === 'tariff' || bd?.error === 'no_credits';
      setPdfErr({
        msg: bd?.error === 'tariff' ? t('cost.needTariff') : bd?.error === 'no_credits'
          ? t('chat.noCredits', { needed: bd.needed, balance: bd.balance }) : t('common.offline'),
        tariffs: paid,
      });
    } finally {
      setPdfBusy(false);
    }
  };

  const items = chk.data?.items ?? [];
  const renderItem = (it: ChecklistItem) => {
    const on = checked.has(it.id);
    const expanded = openItem === it.id;
    return (
      <View key={it.id} style={[styles.chkItem, { borderColor: c.border }]}>
        <Row style={{ alignItems: 'flex-start' }} gap={8}>
          <Pressable onPress={() => toggle(it.id)} hitSlop={8} accessibilityRole="checkbox" accessibilityState={{ checked: on }}>
            <Icon name={on ? 'checkbox' : 'square-outline'} size={22} color={on ? c.leafOn : c.textMuted} />
          </Pressable>
          <Pressable style={{ flex: 1 }} onPress={() => setOpenItem(expanded ? null : it.id)}>
            <Txt size={14} style={on ? { color: c.textMuted } : undefined}>{it.title}</Txt>
            <Row gap={6} wrap>
              <Txt size={12} muted>{it.article}</Txt>
              {it.critical ? <Badge label={t('passport.critical')} color={c.terracotta} /> : null}
            </Row>
            {expanded ? <Txt size={13.5} style={{ marginTop: 4, fontStyle: 'italic' }} selectable>«{it.text}»</Txt> : null}
          </Pressable>
        </Row>
      </View>
    );
  };

  return (
    <View style={{ gap: space.sm }}>
      {showHeader ? (
        <View style={[styles.head, { backgroundColor: c.surface, borderColor: c.border }]}>
          <IslimiCorner corner="tl" size={30} color={c.accent} opacity={0.45} />
          <IslimiCorner corner="br" size={30} color={c.accent} opacity={0.45} />
          <Seedling filled={arr} size={92} />
          <View style={{ flex: 1 }}>
            <Txt bold size={19} style={{ color: c.lapis, fontWeight: '700' }}>{t('passport.title')}</Txt>
            <Txt size={13.5} muted>{t('passport.subtitle')}</Txt>
            <Txt bold size={14} style={{ color: c.leafOn, marginTop: 4 }}>{t('passport.progress', { n: count })}</Txt>
          </View>
        </View>
      ) : null}

      {/* 1. Joy */}
      <Section id="place" title={t('passport.place')} on={filled.place}>
        {loc?.district || loc?.label ? (
          <>
            {loc.district ? <Txt bold size={15}>{loc.district}{loc.region ? `, ${loc.region}` : ''}</Txt> : null}
            {loc.label ? <Txt size={14} muted>{loc.label}</Txt> : null}
            {loc.per_10k != null ? (
              <Row wrap gap={6}>
                <Badge label={`${fmtNum(loc.per_10k, 2)} ${t('passport.density')}`} color={lvlColor} />
                {loc.region_per_10k != null ? <Txt size={13} muted>{t('passport.regionAvg')}: {fmtNum(loc.region_per_10k, 2)}</Txt> : null}
              </Row>
            ) : null}
            {loc.pharmacies_count != null ? (
              <Txt size={14}>{fmtNum(loc.pharmacies_count)} {t('passport.pharmacies')} · {t('card.population')}: {fmtNum(loc.population)}</Txt>
            ) : null}
            {loc.nearby?.pharmacies_500 != null ? (
              <Txt size={14}>{t('passport.near500', { n: loc.nearby.pharmacies_500 })} · {t('passport.near1000', { n: loc.nearby.pharmacies_1000 ?? 0 })}</Txt>
            ) : null}
            {loc.district_id ? (
              <LocationMap height={190}
                url={mapUrl({ district_id: loc.district_id, lat: loc.lat ?? undefined, lon: loc.lon ?? undefined, lang, theme: scheme })}
                point={loc.lat != null && loc.lon != null ? [loc.lat, loc.lon] : null}
                title={loc.label || loc.district}
                attribution="© OpenStreetMap contributors"
                onAsk={(lat, lon) => ask(t('chat.pointQ'), [lat, lon])} />
            ) : null}
            <Btn small kind="ghost" icon="swap-horizontal-outline" title={t('passport.changePlace')} onPress={() => ask(t('passport.askPlace'))}
              style={{ alignSelf: 'flex-start' }} />
          </>
        ) : (
          <>
            <Txt size={14} muted>{t('passport.placeEmpty')}</Txt>
            <Btn small kind="soft" icon="location-outline" title={t('passport.askPlace')} onPress={() => ask(t('passport.askPlace'))}
              style={{ alignSelf: 'flex-start' }} />
          </>
        )}
      </Section>

      {/* 2. Bino */}
      <Section id="building" title={t('passport.building')} on={filled.building}>
        <Segmented value={(b.type ?? '') as 'own' | 'rent' | 'buy' | ''}
          onChange={(v) => set((x) => ({ ...x, building: { ...(x.building ?? {}), type: v || null } }))}
          options={[{ value: 'own', label: t('passport.bOwn') }, { value: 'rent', label: t('passport.bRent') }, { value: 'buy', label: t('passport.bBuy') }]} />
        <View style={{ height: 6 }} />
        <NumField label={t('passport.area')} value={b.area_m2}
          hint={minArea ? t('passport.minArea', { n: fmtNum(minArea) }) : undefined}
          onCommit={(n) => set((x) => ({ ...x, building: { ...(x.building ?? {}), area_m2: n } }))} />
        {b.type === 'rent' ? (
          <NumField label={t('passport.rent')} value={b.rent_month}
            onCommit={(n) => set((x) => ({ ...x, building: { ...(x.building ?? {}), rent_month: n } }))} />
        ) : null}
        {b.type === 'buy' ? (
          <NumField label={t('passport.buy')} value={b.buy_price}
            onCommit={(n) => set((x) => ({ ...x, building: { ...(x.building ?? {}), buy_price: n } }))} />
        ) : null}
        {b.area_m2 && minArea && b.area_m2 < minArea ? (
          <Txt size={13} style={{ color: c.terracotta }}>{t('passport.minArea', { n: fmtNum(minArea) })}</Txt>
        ) : null}
      </Section>

      {/* 3. Litsenziya talablari */}
      <Section id="license" title={t('passport.license')} on={filled.license} defaultOpen={false}>
        <Txt size={13} muted>{t('passport.licIntro')}</Txt>
        {items.length ? <Txt bold size={13.5} style={{ color: c.leafOn }}>{t('passport.licDone', { n: checked.size, total: items.length })}</Txt> : null}
        {chk.data?.lang_note ? <Txt size={12.5} style={{ color: c.warn }}>{chk.data.lang_note}</Txt> : null}
        {items.some((x) => x.group === 'docs') ? <Txt bold size={14}>{t('passport.licDocs')}</Txt> : null}
        {items.filter((x) => x.group === 'docs').map(renderItem)}
        {items.some((x) => x.group === 'req') ? <Txt bold size={14} style={{ marginTop: 4 }}>{t('passport.licReq')}</Txt> : null}
        {items.filter((x) => x.group === 'req').map(renderItem)}
        {chk.data?.url ? (
          <Btn small kind="ghost" icon="open-outline" title={t('passport.openLex')} onPress={() => WebBrowser.openBrowserAsync(chk.data!.url!)}
            style={{ alignSelf: 'flex-start' }} />
        ) : null}
      </Section>

      {/* 4. Xarajat */}
      <Section id="cost" title={t('passport.cost')} on={filled.cost}>
        {p.cost?.totals ? (
          <>
            <Row style={{ gap: 8 }}>
              <View style={[styles.total, { backgroundColor: c.mint }]}>
                <Txt size={12.5} muted>{t('passport.initial')}</Txt>
                <Txt bold size={17} style={{ color: c.primary }}>{fmtMoney(p.cost.totals.initial ?? null, lang)}</Txt>
              </View>
              <View style={[styles.total, { backgroundColor: c.surfaceAlt }]}>
                <Txt size={12.5} muted>{t('passport.monthly')}</Txt>
                <Txt bold size={17} style={{ color: c.lapis }}>{fmtMoney(p.cost.totals.monthly ?? null, lang)}</Txt>
              </View>
            </Row>
            {[...(p.cost.initial ?? []), ...(p.cost.monthly ?? [])].map((r, i) => (
              <View key={`${r.key ?? r.label}-${i}`} style={[styles.line, { borderColor: c.border }]}>
                <View style={{ flex: 1 }}>
                  <Txt size={13.5}>{r.label}</Txt>
                  <Row gap={6} wrap>
                    <Badge label={r.tag === 'official' ? t('passport.tagOfficial') : r.tag === 'user' ? t('passport.tagUser') : t('passport.tagMixed')}
                      color={r.tag === 'official' ? c.official : r.tag === 'user' ? c.user : c.warn} />
                    {r.src ? <Txt size={11.5} muted numberOfLines={1} style={{ flexShrink: 1 }}>{r.src}</Txt> : null}
                  </Row>
                </View>
                <Txt bold size={13.5}>{fmtMoney(r.amount, lang)}</Txt>
              </View>
            ))}
            {p.cost.missing?.length ? <Txt size={13} muted>{t('passport.missing', { list: p.cost.missing.join(', ') })}</Txt> : null}
            <Btn small kind="ghost" icon="refresh" title={t('passport.recalc')} onPress={() => ask(t('passport.calcMsg'))} style={{ alignSelf: 'flex-start' }} />
          </>
        ) : (
          <>
            <Txt size={14} muted>{t('passport.costEmpty')}</Txt>
            <Btn small kind="soft" icon="calculator-outline" title={t('passport.calc')} onPress={() => ask(t('passport.calcMsg'))}
              style={{ alignSelf: 'flex-start' }} />
          </>
        )}
      </Section>

      {/* 5. Assortiment */}
      <Section id="assortment" title={t('passport.assortment')} on={filled.assortment} defaultOpen={false}>
        <Txt size={13} muted>{t('passport.groupsHint')}</Txt>
        {(groups.data?.groups ?? []).map((g: any) => {
          const on = !!p.assortment?.groups?.includes(g.id);
          return (
            <Pressable key={g.id}
              onPress={() => set((x) => {
                const cur = new Set(x.assortment?.groups ?? []);
                if (cur.has(g.id)) cur.delete(g.id);
                else cur.add(g.id);
                return { ...x, assortment: { groups: [...cur] } };
              })}
              style={[styles.group, { borderColor: on ? c.leafOn : c.border, backgroundColor: on ? c.mint : c.surface }]}>
              <Row style={{ justifyContent: 'space-between' }}>
                <Txt bold size={14} style={{ flex: 1 }}>{g.name}</Txt>
                <Icon name={on ? 'checkbox' : 'square-outline'} size={20} color={on ? c.leafOn : c.textMuted} />
              </Row>
              <Txt size={12.5} muted numberOfLines={on ? undefined : 2}>
                {g.items.slice(0, on ? 8 : 3).map((it: any) => `${it.mnn} — ${t('passport.median')} ${fmtMoney(it.median_wholesale_uzs, lang)}`).join(' · ')}
              </Txt>
            </Pressable>
          );
        })}
        {p.drugs_seen?.length ? (
          <>
            <Txt bold size={13.5} style={{ marginTop: 4 }}>{t('passport.seen')}</Txt>
            <Row wrap>
              {p.drugs_seen.slice(-8).map((d) => (
                <Chip key={d.name} label={`${d.name}${d.min_retail != null ? ` · ${fmtMoney(d.min_retail, lang)}` : ''}`} />
              ))}
            </Row>
          </>
        ) : null}
      </Section>

      {/* PDF (tarif yoki kredit yetmasa — tariflar sahifasiga tugma) */}
      <View style={[styles.pdf, { backgroundColor: c.surface, borderColor: c.border }]}>
        <Btn icon={Platform.OS === 'web' ? 'download-outline' : 'share-outline'} title={t('passport.pdf')} loading={pdfBusy} onPress={pdf} />
        <Txt size={12.5} muted style={{ textAlign: 'center' }}>{t('passport.pdfHint')}</Txt>
        {pdfErr ? <Txt size={13} style={{ color: c.danger, textAlign: 'center' }}>{pdfErr.msg}</Txt> : null}
        {pdfErr?.tariffs ? <Btn kind="soft" small icon="pricetags-outline" title={t('chat.toTariffs')} onPress={() => router.push('/tariffs')} /> : null}
      </View>
    </View>
  );
}

/** Telefon: pastdan chiqadigan "Mening dorixonam" oynasi. */
export function PassportSheet({ visible, onClose }: { visible: boolean; onClose: () => void }) {
  const c = useColors();
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <Pressable style={styles.backdrop} onPress={onClose} />
      <View style={[styles.sheet, { backgroundColor: c.bg, paddingBottom: insets.bottom + space.md, borderColor: c.border }]}>
        <View style={[styles.grabber, { backgroundColor: c.border }]} />
        <Pressable onPress={onClose} hitSlop={10} style={{ position: 'absolute', right: space.lg, top: space.md, zIndex: 2 }}>
          <Icon name="close" size={24} />
        </Pressable>
        <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ paddingBottom: space.lg }}>
          <PassportPanel />
        </ScrollView>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  head: { flexDirection: 'row', alignItems: 'center', gap: space.md, padding: space.md, borderRadius: radius.lg, borderWidth: StyleSheet.hairlineWidth, overflow: 'hidden' },
  section: { borderRadius: radius.lg, borderWidth: 1, overflow: 'hidden' },
  sectionHead: { flexDirection: 'row', alignItems: 'center', padding: space.md },
  chkItem: { borderBottomWidth: StyleSheet.hairlineWidth, paddingVertical: 6 },
  total: { flex: 1, borderRadius: radius.md, padding: space.sm },
  line: { flexDirection: 'row', gap: 8, paddingVertical: 5, borderBottomWidth: StyleSheet.hairlineWidth },
  group: { borderWidth: 1, borderRadius: radius.md, padding: space.sm + 2, gap: 3 },
  pdf: { borderRadius: radius.lg, borderWidth: StyleSheet.hairlineWidth, padding: space.md, gap: 6 },
  backdrop: { flex: 1, backgroundColor: 'rgba(20,26,32,0.35)' },
  sheet: { height: '88%', borderTopLeftRadius: radius.xl, borderTopRightRadius: radius.xl, padding: space.md, borderWidth: StyleSheet.hairlineWidth },
  grabber: { width: 44, height: 5, borderRadius: 3, alignSelf: 'center', marginBottom: space.md },
});
