import { useRouter } from 'expo-router';
import * as WebBrowser from 'expo-web-browser';
import { useQuery } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ActivityIndicator, Pressable, StyleSheet, useWindowDimensions, View } from 'react-native';

import type {
  Card, CostCard, CostRow, CostStartCard, LawCard, LocationCard, NearCard, NearPharmacy, NoticeCard, PriceCard, PriceRow, RegionCard, Source,
} from '@/lib/api';
import { api, mapUrl, nearMapUrl } from '@/lib/api';
import { fmtMoney, fmtNum } from '@/lib/format';
import { useApp } from '@/lib/store';
import { radius, space } from '@/lib/theme';
import { useColors, useScheme } from '@/lib/use-colors';

import { BarChart } from './bar-chart';
import { LocationMap } from './location-map';
import { IslimiCorner } from './patterns';
import { Badge, Btn, Chip, Divider, Icon, Row, Txt } from './ui';

type Common = { sources: Source[]; onSource?: (id: string) => void };

export function CardView({ card, ...rest }: { card: Card } & Common) {
  switch (card.type) {
    case 'price':
      return <PriceCardView card={card} {...rest} />;
    case 'law':
      return <LawCardView card={card} {...rest} />;
    case 'location':
      return <LocationCardView card={card} {...rest} />;
    case 'cost_start':
      return <CostStartView card={card} {...rest} />;
    case 'cost':
      return <CostCardView card={card} {...rest} />;
    case 'region':
      return <RegionCardView card={card} {...rest} />;
    case 'notice':
      return <NoticeView card={card} />;
    case 'ask_location':
      return <AskLocationView />;
    case 'quick_actions':
      return <QuickActions />;
    case 'near':
      return <NearCardView card={card} />;
    default:
      return null;
  }
}

function Frame({ title, icon, children, right }: {
  title: string; icon: Parameters<typeof Icon>[0]['name']; children: React.ReactNode; right?: React.ReactNode;
}) {
  const c = useColors();
  return (
    <View style={[styles.card, { backgroundColor: c.surface, borderColor: c.border }]}>
      <IslimiCorner corner="tr" size={28} color={c.accent} opacity={0.45} />
      <Row style={{ marginBottom: space.sm, justifyContent: 'space-between', paddingRight: 26 }} wrap>
        <Row gap={8} style={{ flexShrink: 1 }}>
          <View style={[styles.cardIcon, { backgroundColor: c.mint }]}>
            <Icon name={icon} size={16} color={c.primary} />
          </View>
          <Txt bold size={15.5} style={{ color: c.lapis, flexShrink: 1 }}>{title}</Txt>
        </Row>
        {right}
      </Row>
      {children}
    </View>
  );
}

function SourceTag({ id, sources, onSource }: { id?: string } & Common) {
  const c = useColors();
  if (!id) return null;
  const s = sources.find((x) => x.id === id);
  return (
    <Pressable onPress={() => onSource?.(id)} hitSlop={6}>
      <Row gap={4}>
        <Icon name="document-text-outline" size={14} color={c.primary} />
        <Txt size={13} style={{ color: c.primary }}>{s ? `${id}: ${s.title.length > 28 ? s.title.slice(0, 27) + '…' : s.title}` : id}</Txt>
      </Row>
    </Pressable>
  );
}

// ------------------------------------------------------------------ narx

function PriceLine({ r, lang }: { r: PriceRow; lang: string }) {
  const { t } = useTranslation();
  const c = useColors();
  return (
    <View style={[styles.priceRow, { borderColor: c.border }]}>
      <View style={{ flex: 1, minWidth: 180 }}>
        <Txt bold size={15}>{r.trade_name}</Txt>
        <Txt size={13.5} muted numberOfLines={2}>{r.package}</Txt>
        <Txt size={13} muted numberOfLines={1}>{r.manufacturer}{r.reg_number ? ` · ${r.reg_number}` : ''}</Txt>
      </View>
      <View style={{ alignItems: 'flex-end', minWidth: 120 }}>
        <Txt bold size={15} style={{ color: c.primary }}>{fmtMoney(r.retail_uzs, lang)}</Txt>
        <Txt size={13} muted>{t('card.wholesale')}: {fmtMoney(r.wholesale_uzs, lang)}</Txt>
        {r.ceiling_price != null ? (
          <Txt size={12.5} muted>{t('card.ceiling')}: {fmtNum(r.ceiling_price, 2)} {r.currency ?? ''}</Txt>
        ) : null}
      </View>
    </View>
  );
}

function PriceCardView({ card, sources, onSource }: { card: PriceCard } & Common) {
  const { t, i18n } = useTranslation();
  const { ask } = useApp();
  const [all, setAll] = useState(false);
  const rows = all ? card.rows : card.rows.slice(0, 4);
  return (
    <Frame title={`${t('card.price')}: ${card.match.name}`} icon="pricetags-outline" right={<Badge label={t('card.found', { n: card.total })} />}>
      {rows.map((r, i) => <PriceLine key={`${r.source_row}-${i}`} r={r} lang={i18n.language} />)}
      {card.rows.length > 4 ? (
        <Btn small kind="ghost" title={all ? t('card.showLess') : t('card.showAll')} onPress={() => setAll(!all)} style={{ alignSelf: 'flex-start', marginTop: 6 }} />
      ) : null}
      {card.analogs && card.analogs.length ? (
        <>
          <Divider />
          <Txt bold size={14.5} style={{ marginBottom: 4 }}>{t('card.analogs')}</Txt>
          {card.analogs.slice(0, 4).map((r, i) => <PriceLine key={`a${i}`} r={r} lang={i18n.language} />)}
        </>
      ) : null}
      {card.other_matches && card.other_matches.length ? (
        <>
          <Txt size={13.5} muted style={{ marginTop: 8, marginBottom: 6 }}>{t('card.otherMatches')}</Txt>
          <Row wrap>
            {card.other_matches.map((m) => (
              <Chip key={m.name} label={m.name} onPress={() => ask(i18n.language === 'ru' ? `Цена ${m.name}` : `${m.name} narxi`)} />
            ))}
          </Row>
        </>
      ) : null}
      <View style={{ marginTop: 8 }}>
        <SourceTag id={card.source_id} sources={sources} onSource={onSource} />
      </View>
    </Frame>
  );
}

// ------------------------------------------------------------------ qonun

function LawCardView({ card, sources, onSource }: { card: LawCard } & Common) {
  const { t } = useTranslation();
  const router = useRouter();
  const c = useColors();
  const [open, setOpen] = useState<number | null>(0);
  return (
    <Frame title={t('card.law')} icon="library-outline">
      {card.items.map((it, i) => {
        const on = open === i;
        return (
          <View key={`${it.doc_key}-${it.article}-${i}`} style={[styles.lawItem, { borderColor: c.border, backgroundColor: on ? c.surfaceAlt : 'transparent' }]}>
            <Pressable onPress={() => setOpen(on ? null : i)}>
              <Row style={{ justifyContent: 'space-between', alignItems: 'flex-start' }}>
                <View style={{ flex: 1 }}>
                  <Txt bold size={14.5} numberOfLines={on ? undefined : 2}>{it.doc_title}</Txt>
                  <Txt size={13} muted>
                    {[it.doc_number ? `№ ${it.doc_number}` : null, it.doc_date].filter(Boolean).join(' · ')}
                  </Txt>
                </View>
                <Badge label={it.article} color={c.lapis} />
              </Row>
            </Pressable>
            {on ? (
              <>
                {it.article_title ? <Txt size={14} bold style={{ marginTop: 6 }}>{it.article_title}</Txt> : null}
                <Txt size={14.5} style={{ marginTop: 6, fontStyle: 'italic' }} selectable>«{it.text}»</Txt>
                {it.lang_note ? <Txt size={13} style={{ color: c.warn, marginTop: 4 }}>{it.lang_note}</Txt> : null}
                <Row wrap style={{ marginTop: 8 }}>
                  <Btn small kind="soft" icon="reader-outline" title={t('card.fullText')}
                    onPress={() => router.push({ pathname: '/article', params: { doc_key: it.doc_key, article: it.article, lang: it.lang } })} />
                  <Btn small kind="ghost" icon="open-outline" title={t('card.openLex')} onPress={() => WebBrowser.openBrowserAsync(it.url)} />
                  <SourceTag id={it.source_id} sources={sources} onSource={onSource} />
                </Row>
              </>
            ) : null}
          </View>
        );
      })}
    </Frame>
  );
}

// ------------------------------------------------------------------ joy (xarita chat ichida)

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  const c = useColors();
  return (
    <View style={[styles.stat, { backgroundColor: c.surfaceAlt }]}>
      <Txt size={12.5} muted>{label}</Txt>
      <Txt bold size={17}>{value}</Txt>
      {sub ? <Txt size={12} muted>{sub}</Txt> : null}
    </View>
  );
}

function LocationCardView({ card, sources, onSource }: { card: LocationCard } & Common) {
  const { t, i18n } = useTranslation();
  const c = useColors();
  const scheme = useScheme();
  const { ask } = useApp();
  const { width } = useWindowDimensions();
  const st = card.stats;
  const lvl = card.assess?.density_level;
  const lvlColor = lvl === 'low' ? c.primary : lvl === 'high' ? c.terracotta : c.warn;
  const gp = st.geo_precision ?? {};
  const chartW = Math.min(width - 80, 520);
  const yr = (y?: number | null) => (y ? String(Math.round(y)) : undefined);
  return (
    <Frame title={`${t('card.location')}: ${st.district}`} icon="location-outline" right={<Badge label={st.region} color={c.lapis} />}>
      <Row wrap style={{ marginBottom: space.sm }}>
        <Badge label={t(`card.${lvl ?? 'avg'}`)} color={lvlColor} />
        <Badge label={card.assess?.rural ? t('card.rural') : t('card.urban')} color={c.textMuted} />
      </Row>
      <View style={styles.statGrid}>
        <Stat label={t('card.population')} value={fmtNum(st.population)} sub={yr(st.population_year)} />
        <Stat label={t('card.pharmacies')} value={fmtNum(st.pharmacies_count)} />
        <Stat label={t('card.per10k')} value={fmtNum(st.pharmacies_per_10k, 2)} sub={`${t('card.regionAvg')}: ${fmtNum(st.region_per_10k, 2)}`} />
        <Stat label={t('card.peoplePer')} value={fmtNum(st.people_per_pharmacy)} />
        {st.hospitals != null ? <Stat label={t('card.hospitals')} value={fmtNum(st.hospitals)} sub={yr(st.hospitals_year)} /> : null}
        {st.polyclinics != null ? <Stat label={t('card.polyclinics')} value={fmtNum(st.polyclinics)} /> : null}
        {st.doctors != null ? <Stat label={t('card.doctors')} value={fmtNum(st.doctors)} /> : null}
        {st.avg_wage ? <Stat label={t('card.wage')} value={fmtMoney(st.avg_wage, i18n.language)} sub={yr(st.avg_wage_year)} /> : null}
      </View>
      {card.nearby ? (
        <View style={[styles.nearby, { backgroundColor: c.mint }]}>
          <Txt bold size={14}>{t('card.nearby')}</Txt>
          {(['500', '1000'] as const).map((r) => (
            <Txt key={r} size={14}>
              {r === '500' ? t('card.r500') : t('card.r1000')}: {t('card.nearPh')} {card.nearby!.pharmacies[r] ?? 0} · {t('card.nearH')}{' '}
              {card.nearby!.health[r]?.hospital ?? 0} · {t('card.nearC')} {(card.nearby!.health[r]?.clinic ?? 0) + (card.nearby!.health[r]?.doctors ?? 0)}
            </Txt>
          ))}
        </View>
      ) : null}
      {card.map ? (
        <View style={{ marginTop: space.sm }}>
          <LocationMap
            height={280}
            url={mapUrl({ district_id: st.district_id, lat: card.map.marker?.[0], lon: card.map.marker?.[1], lang: i18n.language, theme: scheme })}
            point={card.map.marker}
            title={st.district}
            attribution={card.map.attribution}
            onAsk={(lat, lon) => ask(t('chat.pointQ'), [lat, lon])}
          />
        </View>
      ) : null}
      <Txt bold size={14} style={{ marginTop: space.md, marginBottom: 4 }}>{t('card.chart')}</Txt>
      <BarChart
        width={chartW}
        reference={st.region_per_10k}
        referenceLabel={t('card.regionAvg')}
        bars={[{ label: st.district, value: st.pharmacies_per_10k, highlight: true },
          ...card.neighbors.map((n) => ({ label: n.district, value: n.pharmacies_per_10k }))]}
      />
      <Txt size={12.5} muted style={{ marginTop: 8 }}>
        {t('card.precision')}: {Object.entries(gp).map(([k, v]) => `${t(`precision.${k}`, { defaultValue: k })} ${v}`).join(' · ')}
      </Txt>
      <Row wrap style={{ marginTop: 8 }}>
        {card.source_ids.map((id) => <SourceTag key={id} id={id} sources={sources} onSource={onSource} />)}
      </Row>
    </Frame>
  );
}

// ------------------------------------------------------------------ viloyat ko'rinishi

function RegionCardView({ card, sources, onSource }: { card: RegionCard } & Common) {
  const { t, i18n } = useTranslation();
  const c = useColors();
  const { ask } = useApp();
  const [all, setAll] = useState(false);
  const ds = [...card.districts].sort((a, b) => (b.per_10k ?? 0) - (a.per_10k ?? 0));
  const max = Math.max(0.01, ...ds.map((d) => d.per_10k ?? 0));
  const shown = all ? ds : ds.slice(0, 8);
  const ru = i18n.language === 'ru';
  return (
    <Frame title={`${t('card.region')}: ${card.region}`} icon="map-outline"
      right={card.region_per_10k != null ? <Badge label={`${t('card.regionAvgShort')}: ${fmtNum(card.region_per_10k, 2)}`} color={c.lapis} /> : null}>
      <Txt size={13} muted style={{ marginBottom: 6 }}>{t('card.per10k')} · {t('card.pickDistrict')}</Txt>
      {shown.map((d) => {
        const v = d.per_10k ?? 0;
        const above = card.region_per_10k != null && v > card.region_per_10k;
        return (
          <Pressable key={d.district_id} onPress={() => ask(ru ? `Плотность аптек: ${d.district}` : `${d.district}: dorixonalar zichligi qanday?`)}
            style={({ pressed }) => [styles.regRow, { opacity: pressed ? 0.7 : 1 }]}>
            <Txt size={14} style={{ width: 130 }} numberOfLines={1}>{d.district}</Txt>
            <View style={[styles.regTrack, { backgroundColor: c.surfaceAlt }]}>
              <View style={{ width: `${Math.max(4, (v / max) * 100)}%`, height: '100%', borderRadius: 4, backgroundColor: above ? c.high : c.low }} />
            </View>
            <Txt size={13.5} bold style={{ width: 44, textAlign: 'right' }}>{fmtNum(d.per_10k, 2)}</Txt>
          </Pressable>
        );
      })}
      {ds.length > 8 ? (
        <Btn small kind="ghost" title={all ? t('card.showLess') : t('card.showAll')} onPress={() => setAll(!all)} style={{ alignSelf: 'flex-start', marginTop: 4 }} />
      ) : null}
      <View style={{ marginTop: 6 }}>
        <SourceTag id={card.source_id} sources={sources} onSource={onSource} />
      </View>
    </Frame>
  );
}

// ------------------------------------------------------------------ xarajat

function TagBadge({ tag }: { tag: string }) {
  const { t } = useTranslation();
  const c = useColors();
  const color = tag === 'official' ? c.official : tag === 'user' ? c.user : c.warn;
  const label = tag === 'official' ? t('passport.tagOfficial') : tag === 'user' ? t('passport.tagUser') : t('passport.tagMixed');
  return <Badge label={label} color={color} />;
}

function srcTitle(s: any): string | null {
  const first = Array.isArray(s) ? s[0] : s;
  if (!first) return null;
  const tt = [first.title, first.article ?? first.detail].filter(Boolean).join(', ');
  return tt.length > 80 ? tt.slice(0, 79) + '…' : tt;
}

function CostLines({ title, rows, total, lang }: { title: string; rows?: CostRow[]; total?: number | null; lang: string }) {
  const { t } = useTranslation();
  const c = useColors();
  if (!rows?.length) return null;
  return (
    <View style={{ marginBottom: space.sm }}>
      <Txt bold size={14.5} style={{ color: c.lapis, marginBottom: 2 }}>{title}</Txt>
      {rows.map((r) => (
        <View key={r.key} style={[styles.costLine, { borderColor: c.border }]}>
          <View style={{ flex: 1, gap: 2 }}>
            <Txt size={14}>{r.label}</Txt>
            <Row wrap gap={6}>
              <TagBadge tag={r.tag} />
              {srcTitle(r.source) ? <Txt size={12} muted style={{ flexShrink: 1 }}>{srcTitle(r.source)}</Txt> : null}
            </Row>
          </View>
          <Txt bold size={14}>{fmtMoney(r.amount, lang)}</Txt>
        </View>
      ))}
      {total != null ? (
        <Row style={{ justifyContent: 'space-between', marginTop: 6 }}>
          <Txt bold>{t('cost.total')}</Txt>
          <Txt bold size={17} style={{ color: c.primary }}>{fmtMoney(total, lang)}</Txt>
        </Row>
      ) : null}
    </View>
  );
}

function CostCardView({ card }: { card: CostCard } & Common) {
  const { t, i18n } = useTranslation();
  const c = useColors();
  const r = card.result;
  return (
    <Frame title={t('card.costCard')} icon="calculator-outline">
      <CostLines title={t('cost.initial')} rows={r.initial} total={r.totals?.initial} lang={i18n.language} />
      <CostLines title={t('cost.monthly')} rows={r.monthly} total={r.totals?.monthly} lang={i18n.language} />
      {r.missing?.length ? (
        <Txt size={13.5} muted>{t('passport.missing', { list: r.missing.join(', ') })}</Txt>
      ) : null}
      {r.warnings?.length ? (
        <View style={[styles.notice, { borderColor: c.saffron, marginTop: 6 }]}>
          <Icon name="alert-circle-outline" size={18} color={c.warn} />
          <Txt size={13.5} style={{ flex: 1 }}>{r.warnings.map((w) => w.text).join(' ')}</Txt>
        </View>
      ) : null}
    </Frame>
  );
}

function CostStartView({ card, sources, onSource }: { card: CostStartCard } & Common) {
  const { t, i18n } = useTranslation();
  const { ask } = useApp();
  const c = useColors();
  const o = card.official;
  const rows: [string, string][] = [
    [t('card.bhm'), fmtMoney(o.bhm, i18n.language)],
    [t('card.feeApp'), fmtMoney(o.fee_app, i18n.language)],
    [t('card.feeDuty'), fmtMoney(o.fee_duty, i18n.language)],
    [t('card.minArea'), o.min_area ? `${fmtNum(o.min_area)} m²` : '—'],
  ];
  return (
    <Frame title={t('card.costTitle')} icon="calculator-outline">
      {rows.map(([k, v]) => (
        <Row key={k} style={{ justifyContent: 'space-between', paddingVertical: 5 }}>
          <Txt size={14.5}>{k}</Txt>
          <Row gap={6}>
            <Txt bold size={14.5}>{v}</Txt>
            <Badge label={t('cost.official')} color={c.official} />
          </Row>
        </Row>
      ))}
      <Row wrap style={{ marginTop: 8 }}>
        <Btn icon="calculator" title={t('card.calc')} onPress={() => ask(t('passport.calcMsg'))} />
        {sources.map((s) => <SourceTag key={s.id} id={s.id} sources={sources} onSource={onSource} />)}
      </Row>
    </Frame>
  );
}

// ------------------------------------------------------------------ boshqa

function NoticeView({ card }: { card: NoticeCard }) {
  const { t } = useTranslation();
  const c = useColors();
  const map = {
    medical: { icon: 'medkit-outline', color: c.danger, text: t('card.medical') },
    other_biz: { icon: 'hand-left-outline', color: c.warn, text: t('card.other') },
    missing: { icon: 'search-outline', color: c.textMuted, text: t('card.missing') },
    no_ai: { icon: 'cloud-offline-outline', color: c.terracotta, text: t('card.noAi') },
  } as const;
  const m = map[card.kind as keyof typeof map] ?? map.missing;
  return (
    <View style={[styles.notice, { borderColor: m.color }]}>
      <Icon name={m.icon} size={19} color={m.color} />
      <Txt size={14} style={{ flex: 1 }}>{m.text}</Txt>
    </View>
  );
}

function AskLocationView() {
  const { t, i18n } = useTranslation();
  const { ask, profile } = useApp();
  const ru = i18n.language === 'ru';
  const examples = ru ? ['г. Ташкент', 'г. Самарканд', 'Ургутский район'] : ['Toshkent shahri', 'Samarqand shahri', 'Urgut tumani'];
  return (
    <View style={{ marginTop: space.sm, gap: 6 }}>
      <Txt size={13.5} muted>{t('card.askLocation')}</Txt>
      <Row wrap>
        {profile.district_name ? (
          <Chip icon="person-outline" label={`${t('card.useProfile')}: ${profile.district_name}`}
            onPress={() => ask(ru ? `Мой район: ${profile.district_name}` : `Mening tumanim: ${profile.district_name}`)} />
        ) : null}
        {examples.map((e) => <Chip key={e} icon="location-outline" label={e} onPress={() => ask(e)} />)}
      </Row>
    </View>
  );
}

// ------------------------------------------------------------------ «Mening yonimda»

/** Qurilmada yaratilgan kartochka: joylashuv -> radar -> 1 km ichidagi dorixonalar. Serverga ham, AI'ga ham bormaydi. */
function NearCardView({ card }: { card: NearCard }) {
  const { t, i18n } = useTranslation();
  const c = useColors();
  const scheme = useScheme();
  const { ask } = useApp();
  const ru = i18n.language === 'ru';
  const cfg = useQuery({ queryKey: ['map-config'], queryFn: api.mapConfig, staleTime: 5 * 60_000 });
  const panoOk = cfg.data?.panorama === true;
  // radar faqat yangi qidiruvda; eski suhbat qayta ochilganda — darhol natija
  const [fresh] = useState(() => Date.now() - card.at < 60_000);
  const [radar, setRadar] = useState({ n: 0, running: false, done: !fresh });
  const [pano, setPano] = useState<{ lat: number; lon: number; name?: string | null; nonce: number } | null>(null);
  const res = card.result ?? null;

  // xarita radar haqida xabar bermasa (masalan, yuklanmadi) — natija kelgach 5 soniyada baribir ko'rsatamiz
  useEffect(() => {
    if (!res || radar.done || radar.running) return;
    const id = setTimeout(() => setRadar((r) => (r.running ? r : { ...r, done: true })), 5000);
    return () => clearTimeout(id);
  }, [res, radar.done, radar.running]);

  const retryQ = ru ? 'Аптеки рядом со мной' : 'Yaqin atrofimdagi dorixonalar';
  const examples = ru ? ['Чиланзар, улица Бунёдкор', 'Самарканд, рядом с Регистаном', 'Ургутский район']
    : ["Chilonzor, Bunyodkor ko'chasi", 'Samarqand, Registon yonida', 'Urgut tumani'];
  const dist = (m: number) => (m < 1000 ? `${Math.round(m / 10) * 10} ${ru ? 'м' : 'm'}`
    : `${(m / 1000).toFixed(1).replace('.', ',')} ${ru ? 'км' : 'km'}`);
  const status = card.status === 'locating' && !fresh ? 'unavailable' : card.status;

  if (status === 'locating') {
    return (
      <Frame title={t('near.title')} icon="locate-outline">
        <Row gap={10}><ActivityIndicator color={c.primary} /><Txt size={14} muted style={{ flex: 1 }}>{t('near.locating')}</Txt></Row>
      </Frame>
    );
  }
  if (status === 'denied' || status === 'unavailable' || status === 'insecure' || status === 'error') {
    return (
      <Frame title={t('near.title')} icon="locate-outline">
        <Txt size={14.5}>{t(`near.${status}`)}</Txt>
        {status === 'error' ? (
          <Btn small kind="ghost" icon="refresh" title={t('near.retry')} onPress={() => ask(retryQ)} style={{ alignSelf: 'flex-start', marginTop: 6 }} />
        ) : (
          <Row wrap style={{ marginTop: 6 }}>
            {examples.map((e) => <Chip key={e} icon="location-outline" label={e} onPress={() => ask(e)} />)}
          </Row>
        )}
      </Frame>
    );
  }

  const pt = card.point;
  const list: { p: NearPharmacy; approx: boolean }[] = (res?.exact ?? []).slice(0, 5).map((p) => ({ p, approx: false }));
  if (res && list.length < 3) list.push(...res.approx.slice(0, 3 - list.length).map((p) => ({ p, approx: true })));
  const dot = (prec: string) => (prec === 'uy' ? { backgroundColor: c.primary, borderColor: '#fff', borderStyle: 'solid' as const }
    : prec === "ko'cha" ? { backgroundColor: '#4FC1BE', borderColor: c.primary, borderStyle: 'solid' as const }
      : { backgroundColor: '#fff', borderColor: '#1FA3A3', borderStyle: 'dashed' as const });

  return (
    <Frame title={t('near.title')} icon="locate-outline">
      {pt ? (
        <LocationMap height={270}
          url={nearMapUrl({ lat: pt[0], lon: pt[1], lang: i18n.language, theme: scheme, still: !fresh })}
          fullUrl={nearMapUrl({ lat: pt[0], lon: pt[1], lang: i18n.language, theme: scheme, still: true })}
          point={null} title={t('near.me')} attribution="© OpenStreetMap contributors" panoTarget={pano}
          onFrameMessage={(m) => {
            if (m.type === 'near_start') setRadar((r) => ({ ...r, running: true }));
            else if (m.type === 'near_found') setRadar((r) => (r.done ? r : { ...r, n: m.n }));
            else if (m.type === 'near_done') setRadar({ n: m.exact, running: false, done: true });
          }} />
      ) : null}
      {!radar.done || !res ? (
        <Row gap={8} style={{ marginTop: 8 }}>
          <ActivityIndicator size="small" color="#1FA3A3" />
          <Txt bold size={14.5} style={{ color: c.primary }}>{t('near.searching')}</Txt>
          <Txt size={14} muted>{t('near.found', { n: radar.n })}</Txt>
        </Row>
      ) : (
        <View style={{ marginTop: 8, gap: 4 }}>
          <Txt bold size={15.5}>{res.outside ? t('near.outside') : res.counts.exact ? t('near.count', { n: res.counts.exact }) : t('near.none')}</Txt>
          {!res.outside ? <Txt size={13} muted>{t('near.exactNote')}</Txt> : null}
          {res.counts.approx ? <Txt size={14}>{t('near.approx', { n: res.counts.approx })}</Txt> : null}
          {res.district && res.district_unknown ? <Txt size={14}>{t('near.unknown', { d: res.district.name, n: res.district_unknown })}</Txt> : null}
          {list.length ? (
            <View style={{ marginTop: 6 }}>
              <Txt bold size={14} style={{ marginBottom: 4 }}>{t('near.nearest')}{panoOk ? ` · ${t('near.tapPano')}` : ''}</Txt>
              {list.map(({ p, approx }) => (
                <Pressable key={`${p.row}`} disabled={!panoOk}
                  onPress={() => setPano({ lat: p.lat, lon: p.lon, name: p.name, nonce: Date.now() })}
                  accessibilityRole={panoOk ? 'button' : undefined}
                  accessibilityLabel={panoOk ? `${p.name}, ${dist(p.distance_m)}. ${t('map.pano')}` : undefined}
                  style={({ pressed }) => [styles.nearRow, { borderColor: c.border, backgroundColor: pressed ? c.mint : 'transparent' }]}>
                  <View style={[styles.nearDot, dot(p.precision)]} />
                  <View style={{ flex: 1, gap: 1 }}>
                    <Row gap={6} style={{ justifyContent: 'space-between' }}>
                      <Txt bold size={14.5} numberOfLines={1} style={{ flexShrink: 1 }}>{p.name}</Txt>
                      <Txt bold size={14} style={{ color: c.lapis }}>{dist(p.distance_m)}</Txt>
                    </Row>
                    {p.address ? <Txt size={12.5} muted numberOfLines={2}>{p.address}</Txt> : null}
                    <Row gap={10}>
                      <Txt size={12} style={{ color: approx ? c.warn : c.primary }}>
                        {approx ? t('near.approxTag') : `${t('card.precision')}: ${t(`precision.${p.precision}`, { defaultValue: p.precision })}`}
                      </Txt>
                      {panoOk ? (
                        <Row gap={3}><Icon name="walk-outline" size={14} color={c.primary} /><Txt size={12} style={{ color: c.primary }}>{t('map.pano')}</Txt></Row>
                      ) : null}
                    </Row>
                  </View>
                </Pressable>
              ))}
            </View>
          ) : null}
        </View>
      )}
      <Txt size={12} muted style={{ marginTop: 8 }}>{t('near.privacy')}</Txt>
      <Txt size={12} muted>{t('near.source')}</Txt>
    </Frame>
  );
}

export function QuickActions() {
  const { t } = useTranslation();
  const { ask } = useApp();
  const keys = ['q1', 'q2', 'q3', 'q4', 'q5', 'q6'] as const;
  return (
    <Row wrap style={{ marginVertical: 4, justifyContent: 'center' }}>
      {keys.map((k) => <Chip key={k} label={t(`home.q.${k}`)} onPress={() => ask(t(`home.q.${k}`))} />)}
    </Row>
  );
}

const styles = StyleSheet.create({
  card: { borderWidth: StyleSheet.hairlineWidth, borderRadius: radius.lg, padding: space.md, marginTop: space.sm, overflow: 'hidden' },
  nearRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 10, paddingVertical: 8, paddingHorizontal: 6, borderTopWidth: StyleSheet.hairlineWidth,
    borderRadius: 8 },
  nearDot: { width: 14, height: 14, borderRadius: 7, borderWidth: 2, marginTop: 3 },
  cardIcon: { width: 28, height: 28, borderRadius: 8, alignItems: 'center', justifyContent: 'center' },
  priceRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, paddingVertical: 8, borderBottomWidth: StyleSheet.hairlineWidth },
  lawItem: { borderWidth: StyleSheet.hairlineWidth, borderRadius: radius.md, padding: space.md, marginBottom: space.sm },
  statGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  stat: { borderRadius: radius.md, paddingVertical: 8, paddingHorizontal: 10, minWidth: 130, flexGrow: 1, flexBasis: '30%' },
  nearby: { borderRadius: radius.md, padding: space.md, marginTop: space.md, gap: 2 },
  notice: { flexDirection: 'row', gap: 10, alignItems: 'center', borderLeftWidth: 3, paddingVertical: 8, paddingHorizontal: 12, marginTop: space.sm },
  regRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 4 },
  regTrack: { flex: 1, height: 10, borderRadius: 4, overflow: 'hidden' },
  costLine: { flexDirection: 'row', gap: 10, paddingVertical: 7, borderBottomWidth: StyleSheet.hairlineWidth, alignItems: 'flex-start' },
});
