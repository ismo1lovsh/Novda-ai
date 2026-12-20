/**
 * PDF'dagi QR kod: /p/NV-2026-000123?k=... — "Dorixona pasporti" nusxasini ochadi (shaxsiy ma'lumotsiz).
 * Ko'rish uchun kirish shart emas; "Mening dorixonamga qo'shish" — nusxani yangi suhbat sifatida saqlaydi va davom ettiradi.
 */
import { useQuery } from '@tanstack/react-query';
import { router, useLocalSearchParams } from 'expo-router';
import { useTranslation } from 'react-i18next';
import { View } from 'react-native';

import { useChecklist } from '@/components/passport-panel';
import { Logo } from '@/components/logo';
import { IkatBorder } from '@/components/patterns';
import { Seedling } from '@/components/seedling';
import { Box, Btn, Divider, Icon, Loading, Row, Screen, Txt } from '@/components/ui';
import { api } from '@/lib/api';
import { fmtDate, fmtMoney, fmtNum } from '@/lib/format';
import { filledSections, type Passport } from '@/lib/passport';
import { useApp } from '@/lib/store';
import { useColors } from '@/lib/use-colors';

export default function PassportDoc() {
  const { t, i18n } = useTranslation();
  const c = useColors();
  const lang = i18n.language;
  const { doc, k } = useLocalSearchParams<{ doc: string; k?: string }>();
  const { importPassport, user, guest } = useApp();
  const chk = useChecklist();
  const groups = useQuery({ queryKey: ['cost-groups', lang], queryFn: () => api.costGroups(lang), staleTime: 3_600_000 });
  const q = useQuery({
    queryKey: ['passport-doc', doc, k],
    queryFn: () => api.passportDoc(String(doc), String(k ?? '')),
    retry: false,
    enabled: !!doc,
  });

  if (q.isLoading) return <Screen><Loading /></Screen>;
  if (!q.data) {
    return (
      <Screen>
        <Box>
          <Row><Icon name="alert-circle-outline" color={c.terracotta} /><Txt bold>{t('doc.title')}</Txt></Row>
          <Txt muted style={{ marginTop: 8 }}>{t('doc.notFound')}</Txt>
        </Box>
        <Btn kind="ghost" icon="home-outline" title={t('doc.home')} onPress={() => router.replace('/')} />
      </Screen>
    );
  }

  const p = (q.data.passport ?? {}) as Passport;
  const f = filledSections(p, chk.data?.items.length ?? 0);
  const arr = [f.place, f.building, f.license, f.cost, f.assortment];
  const n = arr.filter(Boolean).length;
  const loc = p.location;
  const b = p.building;
  const tot = p.cost?.totals;
  const rows: { on: boolean; title: string; value: string }[] = [
    { on: f.place, title: t('passport.place'),
      value: [loc?.region, loc?.district, loc?.label].filter(Boolean).join(', ') || t('passport.empty') },
    { on: f.building, title: t('passport.building'),
      value: b?.type ? [b.type === 'own' ? t('passport.bOwn') : b.type === 'rent' ? t('passport.bRent') : t('passport.bBuy'),
        b.area_m2 ? `${fmtNum(b.area_m2)} m²` : null, b.rent_month ? fmtMoney(b.rent_month, lang) : null].filter(Boolean).join(' · ')
        : t('passport.empty') },
    { on: f.license, title: t('passport.license'),
      value: p.license?.checked?.length ? t('doc.licCount', { n: p.license.checked.length }) : t('passport.empty') },
    { on: f.cost, title: t('passport.cost'),
      value: tot && (tot.initial != null || tot.monthly != null)
        ? [tot.initial != null ? `${t('passport.initial')}: ${fmtMoney(tot.initial, lang)}` : null,
          tot.monthly != null ? `${t('passport.monthly')}: ${fmtMoney(tot.monthly, lang)}` : null].filter(Boolean).join(' · ')
        : t('passport.empty') },
    { on: f.assortment, title: t('passport.assortment'),
      value: p.assortment?.groups?.length
        ? p.assortment.groups.map((g) => (groups.data?.groups as { id: string; name: string }[] | undefined)?.find((x) => x.id === g)?.name ?? g).join(', ')
        : t('passport.empty') },
  ];

  const open = () => {
    importPassport(p, `${t('doc.title')} ${q.data.doc_no}`);
    router.replace(user || guest ? '/passport' : '/login');
  };

  return (
    <Screen>
      <View style={{ alignItems: 'center', gap: 6, marginBottom: 8 }}>
        <Logo size={56} />
        <Txt bold size={24} style={{ color: c.lapis }}>{t('doc.title')}</Txt>
        <Txt muted size={13}>{t('doc.number', { n: q.data.doc_no })} · {t('doc.created', { d: fmtDate(q.data.created) })}</Txt>
        <IkatBorder style={{ width: 140, marginTop: 4 }} />
      </View>
      <Box ornament>
        <Row gap={12}>
          <Seedling filled={arr} size={86} />
          <Txt bold size={16} style={{ flex: 1 }}>{t('doc.ready', { n })}</Txt>
        </Row>
        <Divider />
        {rows.map((r) => (
          <Row key={r.title} gap={10} style={{ paddingVertical: 6, alignItems: 'flex-start' }}>
            <Icon name={r.on ? 'leaf' : 'leaf-outline'} size={18} color={r.on ? c.leafOn : c.leafOff} />
            <View style={{ flex: 1 }}>
              <Txt bold size={14}>{r.title}</Txt>
              <Txt muted size={13}>{r.value}</Txt>
            </View>
          </Row>
        ))}
      </Box>
      <Txt muted size={12.5} style={{ marginBottom: 10 }}>{t('doc.hint')}</Txt>
      <Btn icon="add-circle-outline" title={t('doc.open')} onPress={open} />
    </Screen>
  );
}
