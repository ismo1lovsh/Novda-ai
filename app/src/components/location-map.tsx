import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Modal, Pressable, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { api, panoUrl } from '@/lib/api';
import { space } from '@/lib/theme';
import { useColors, useScheme } from '@/lib/use-colors';

import { MapFrame, type MapMessage } from './map-frame';
import { Btn, Icon, Row, Txt } from './ui';

type Pano = { lat: number; lon: number; name?: string | null; from: 'card' | 'map' };
type Open = null | { mode: 'map' } | ({ mode: 'pano' } & Pano);

/**
 * Joy xaritasi: Yandex 3D (egilgan, aylantiriladi) yoki zaxira Leaflet. Ostida «Ko'chadan ko'rish» (Yandex panoramasi)
 * va «To'liq ekran» tugmalari. Panorama va katta xarita alohida oynada ochiladi.
 */
export function LocationMap({ url, fullUrl, height, point, title, attribution, onAsk, onFrameMessage, panoTarget }: {
  url: string;
  /** «To'liq ekran» uchun boshqa manzil (masalan, radarsiz) — berilmasa url. */
  fullUrl?: string;
  height: number;
  point?: [number, number] | null;
  title?: string | null;
  attribution?: string | null;
  onAsk?: (lat: number, lon: number) => void;
  /** Kartochkadagi xaritadan kelgan har bir xabar (masalan, radar hisoblagichi). */
  onFrameMessage?: (m: MapMessage) => void;
  /** Tashqaridan panorama ochish (masalan, ro'yxatdagi dorixona bosilganda); nonce har safar yangi. */
  panoTarget?: { lat: number; lon: number; name?: string | null; nonce: number } | null;
}) {
  const { t, i18n } = useTranslation();
  const c = useColors();
  const cfg = useQuery({ queryKey: ['map-config'], queryFn: api.mapConfig, staleTime: 5 * 60_000 });
  // sahifaning o'zi aytgani ustun: masalan, kalit bor, lekin Yandex yuklanmay zaxiraga o'tgan bo'lsa
  const [live, setLive] = useState<{ engine: 'yandex' | 'leaflet'; version?: string; reason?: string | null } | null>(null);
  const [open, setOpen] = useState<Open>(null);
  const engine = live?.engine ?? cfg.data?.engine;
  const reason = live ? live.reason : cfg.data?.reason;
  const yandex = engine === 'yandex';
  // panorama (JS API 2.1) xarita turidan qat'i nazar ishlaydi — kalit sozlangan bo'lsa zaxira xaritada ham
  const panoOk = cfg.data?.panorama === true;

  // tashqaridan panorama so'rovi: har yangi nonce bir marta ochadi (effektsiz — render paytida, React tavsiyasi bo'yicha)
  const [panoSeen, setPanoSeen] = useState<number | null>(null);
  if (panoTarget && panoOk && panoTarget.nonce !== panoSeen) {
    setPanoSeen(panoTarget.nonce);
    setOpen({ mode: 'pano', lat: panoTarget.lat, lon: panoTarget.lon, name: panoTarget.name, from: 'card' });
  }

  const onMessage = (m: MapMessage) => {
    onFrameMessage?.(m);
    if (m.type === 'engine') setLive({ engine: m.engine, version: m.version, reason: m.reason ?? null });
    else if (m.type === 'ask') {
      setOpen(null);
      onAsk?.(m.lat, m.lon);
    } else if (m.type === 'pano' && panoOk) setOpen({ mode: 'pano', lat: m.lat, lon: m.lon, name: m.name, from: 'card' });
  };

  const note = yandex
    ? t('map.attrY', { a: attribution ?? '© OpenStreetMap contributors' })
    : [reason ? t(`map.fb.${reason}`, { defaultValue: '' }) : '', attribution ?? ''].filter(Boolean).join(' · ');

  return (
    <View>
      <MapFrame height={height} url={url} onMessage={onMessage} />
      <Row style={{ justifyContent: 'space-between', alignItems: 'center', marginTop: 4 }} wrap>
        <Txt size={12} muted style={{ flexShrink: 1, color: !yandex && reason ? c.warn : c.textMuted }}>{note}</Txt>
        <Row gap={2}>
          {point && panoOk ? (
            <Btn small kind="ghost" icon="walk-outline" title={t('map.pano')}
              onPress={() => setOpen({ mode: 'pano', lat: point[0], lon: point[1], name: title, from: 'card' })} />
          ) : null}
          <Btn small kind="ghost" icon="expand-outline" title={t('map.full')} onPress={() => setOpen({ mode: 'map' })} />
        </Row>
      </Row>
      <MapWindow open={open} url={fullUrl ?? url} title={title} lang={i18n.language} panoOk={panoOk} yandex={yandex ? (live?.version ?? '3.0') : null}
        onClose={() => setOpen(null)}
        onBack={() => setOpen({ mode: 'map' })}
        onMessage={(m) => {
          if (m.type === 'engine') setLive({ engine: m.engine, version: m.version, reason: m.reason ?? null });
          else if (m.type === 'ask') {
            setOpen(null);
            onAsk?.(m.lat, m.lon);
          } else if (m.type === 'pano' && panoOk) setOpen({ mode: 'pano', lat: m.lat, lon: m.lon, name: m.name, from: 'map' });
        }} />
    </View>
  );
}

/** Alohida oyna: katta xarita yoki ko'cha panoramasi (bitta Modal — ichma-ich oyna ochilmaydi). */
function MapWindow({ open, url, title, lang, panoOk, yandex, onClose, onBack, onMessage }: {
  open: Open; url: string; title?: string | null; lang: string; panoOk: boolean; yandex: string | null;
  onClose: () => void; onBack: () => void; onMessage: (m: MapMessage) => void;
}) {
  const { t } = useTranslation();
  const c = useColors();
  const scheme = useScheme();
  const insets = useSafeAreaInsets();
  const pano = open?.mode === 'pano' ? open : null;
  const head = pano ? (pano.name || t('map.panoTitle')) : (title || t('map.title'));
  return (
    <Modal visible={!!open} animationType="fade" onRequestClose={pano && pano.from === 'map' ? onBack : onClose}>
      <View style={[styles.win, { backgroundColor: c.bg, paddingTop: insets.top, paddingBottom: insets.bottom }]}>
        <View style={[styles.head, { borderColor: c.border }]}>
          {pano && pano.from === 'map' ? (
            <Pressable onPress={onBack} hitSlop={10} accessibilityRole="button" accessibilityLabel={t('map.back')}>
              <Icon name="arrow-back" size={22} />
            </Pressable>
          ) : (
            <Icon name={pano ? 'walk-outline' : 'map-outline'} size={20} color={c.primary} />
          )}
          <View style={{ flex: 1 }}>
            <Txt bold size={15} numberOfLines={1}>{head}</Txt>
            {pano ? <Txt size={12} muted numberOfLines={1}>{t('map.panoTitle')} · Yandex</Txt>
              : yandex ? <Txt size={12} muted numberOfLines={1}>{yandex === '2.1' ? t('map.hint2d') : t('map.hint3d')}</Txt> : null}
          </View>
          <Pressable onPress={onClose} hitSlop={10} accessibilityRole="button" accessibilityLabel={t('map.close')}>
            <Icon name="close" size={24} />
          </Pressable>
        </View>
        <View style={{ flex: 1, padding: space.sm }}>
          {pano && panoOk ? (
            <MapFrame key={`p${pano.lat},${pano.lon}`} height="100%" onMessage={onMessage}
              url={panoUrl({ lat: pano.lat, lon: pano.lon, lang, theme: scheme, name: pano.name })} />
          ) : open ? (
            <MapFrame key="m" height="100%" url={url} onMessage={onMessage} />
          ) : null}
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  win: { flex: 1 },
  head: { flexDirection: 'row', alignItems: 'center', gap: space.md, paddingHorizontal: space.md, paddingVertical: space.sm,
    borderBottomWidth: StyleSheet.hairlineWidth },
});
