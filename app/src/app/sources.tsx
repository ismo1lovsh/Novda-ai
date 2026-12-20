import { useQuery } from '@tanstack/react-query';
import * as WebBrowser from 'expo-web-browser';
import { useTranslation } from 'react-i18next';
import { Pressable, View } from 'react-native';

import { Box, Divider, H, Icon, Loading, Row, Screen, Txt } from '@/components/ui';
import { api } from '@/lib/api';
import { fmtDate, fmtNum } from '@/lib/format';
import { useColors } from '@/lib/use-colors';

export default function Sources() {
  const { t, i18n } = useTranslation();
  const c = useColors();
  const q = useQuery({ queryKey: ['meta'], queryFn: api.meta });
  if (!q.data) return <Screen>{q.isError ? <Txt>{t('common.offline')}</Txt> : <Loading />}</Screen>;
  const d = q.data;
  const gp = d.geocode?.precision_counts ?? {};
  return (
    <Screen edges={['left', 'right', 'bottom']}>
      <Txt muted style={{ marginBottom: 12 }}>{t('sources.intro')}</Txt>
      <Box>
        <H size={16}>{t('sources.tables')}</H>
        {d.tables.map((tb) => (
          <View key={tb.table_name} style={{ paddingVertical: 6 }}>
            <Row style={{ justifyContent: 'space-between' }}>
              <Txt bold size={13.5}>{tb.table_name}</Txt>
              <Txt size={13}>{fmtNum(tb.rows)} {t('sources.rows')}</Txt>
            </Row>
            <Txt size={12.5} muted>{tb.source}{tb.fetched_at ? ` · ${fmtDate(tb.fetched_at)}` : ''}</Txt>
          </View>
        ))}
        {d.build ? <Txt size={12} muted style={{ marginTop: 6 }}>{t('sources.build')}: {d.build}</Txt> : null}
      </Box>
      <Box>
        <H size={16}>{t('sources.laws')}</H>
        {d.laws.map((l) => (
          <Pressable key={l.doc_key} onPress={() => WebBrowser.openBrowserAsync(i18n.language === 'ru' && l.url_ru ? l.url_ru : l.url)}
            style={{ paddingVertical: 7 }}>
            <Row style={{ alignItems: 'flex-start' }}>
              <Icon name="library-outline" size={16} color={c.primary} />
              <View style={{ flex: 1 }}>
                <Txt size={13.5}>{l.title}</Txt>
                <Txt size={12} muted>{[l.number, l.date, l.in_force ? t('sources.inForce') : null].filter(Boolean).join(' · ')}</Txt>
              </View>
              <Icon name="open-outline" size={15} color={c.textMuted} />
            </Row>
          </Pressable>
        ))}
      </Box>
      <Box>
        <H size={16}>{t('sources.geocode')}</H>
        {Object.entries(gp).map(([k, v]) => (
          <Row key={k} style={{ justifyContent: 'space-between', paddingVertical: 3 }}>
            <Txt size={13.5}>{t(`precision.${k}`, { defaultValue: k })}</Txt>
            <Txt size={13.5} bold>{fmtNum(v)}</Txt>
          </Row>
        ))}
        <Divider />
        <Txt size={12} muted>Nominatim / OpenStreetMap · © OpenStreetMap contributors (ODbL)</Txt>
      </Box>
      {d.siat?.length ? (
        <Box>
          <H size={16}>{t('sources.siat')}</H>
          {d.siat.map((s) => (
            <View key={s.id} style={{ paddingVertical: 4 }}>
              <Txt size={13.5}>#{s.id} — {s.name}</Txt>
              <Txt size={12} muted>{s.years} · {fmtNum(s.rows)} {t('sources.rows')}</Txt>
            </View>
          ))}
          <Txt size={12} muted style={{ marginTop: 6 }}>siat.stat.uz — CC BY 4.0</Txt>
        </Box>
      ) : null}
    </Screen>
  );
}
