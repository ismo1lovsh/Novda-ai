import { useMutation, useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { StyleSheet, useWindowDimensions, View } from 'react-native';

import { Badge, Box, Btn, H, Icon, Loading, Row, Screen, Txt } from '@/components/ui';
import { api } from '@/lib/api';
import { fmtNum } from '@/lib/format';
import { success } from '@/lib/haptics';
import { useApp } from '@/lib/store';
import { radius, space } from '@/lib/theme';
import { useColors } from '@/lib/use-colors';
import { useCredits } from '@/lib/use-credits';

export default function Tariffs() {
  const { t } = useTranslation();
  const c = useColors();
  const { width } = useWindowDimensions();
  const { deviceId } = useApp();
  const { credits, setCredits } = useCredits();
  const q = useQuery({ queryKey: ['tariffs'], queryFn: api.tariffs });
  const activate = useMutation({
    mutationFn: (id: string) => api.demoActivate(deviceId, id),
    onSuccess: (r) => {
      setCredits(r);
      success();
    },
  });
  const cols = width >= 900;
  if (!q.data) return <Screen>{q.isError ? <Txt>{t('common.offline')}</Txt> : <Loading />}</Screen>;
  const d = q.data;
  return (
    <Screen edges={['left', 'right', 'bottom']}>
      <View style={[{ gap: space.md }, cols && { flexDirection: 'row', alignItems: 'stretch' }]}>
        {d.tariffs.map((tf) => {
          const current = credits?.tariff === tf.id;
          return (
            <View key={tf.id} style={[styles.col, { borderColor: tf.popular ? c.primary : c.border, backgroundColor: c.surface,
              borderWidth: tf.popular ? 2 : StyleSheet.hairlineWidth }, cols && { flex: 1 }]}>
              {tf.popular ? <View style={[styles.ribbon, { backgroundColor: c.primary }]}><Txt size={12} bold style={{ color: c.primaryText }}>{t('tariffs.popular')}</Txt></View> : null}
              <Row gap={8}>
                <Icon name={tf.id === 'nihol' ? 'leaf-outline' : tf.id === 'novda' ? 'leaf' : 'git-branch'} size={22} color={c.primary} />
                <H size={20} style={{ marginBottom: 0 }}>{tf.name}</H>
              </Row>
              <Txt bold size={24} style={{ color: c.primary, marginTop: 6 }}>
                {tf.price_uzs ? `${fmtNum(tf.price_uzs)} ${t('common.som')}` : t('tariffs.free')}
              </Txt>
              {tf.price_uzs ? <Txt size={12.5} muted>{t('tariffs.month')}</Txt> : <Txt size={12.5} muted> </Txt>}
              <Txt bold style={{ marginVertical: 8 }}>{fmtNum(tf.monthly_credits)} {t('common.credits')} / {t('tariffs.month')}</Txt>
              {tf.features.map((f) => (
                <Row key={f} gap={6} style={{ paddingVertical: 3, alignItems: 'flex-start' }}>
                  <Icon name="checkmark-circle" size={16} color={c.accent} />
                  <Txt size={13.5} style={{ flex: 1 }}>{t(f, { defaultValue: f })}</Txt>
                </Row>
              ))}
              <View style={{ flex: 1 }} />
              {current ? (
                <Badge label={t('tariffs.current')} />
              ) : d.demo_mode ? (
                <Btn small={!cols} kind={tf.popular ? 'primary' : 'soft'} title={t('tariffs.activate')}
                  loading={activate.isPending && activate.variables === tf.id} onPress={() => activate.mutate(tf.id)} style={{ marginTop: space.md }} />
              ) : null}
            </View>
          );
        })}
      </View>
      <Box tint style={{ marginTop: space.md }}>
        <Row gap={8}>
          <Icon name="card-outline" size={18} color={c.primary} />
          <Txt bold style={{ flex: 1 }}>{t('tariffs.payment')}</Txt>
          <Badge label={`${d.payment.providers.join(' · ')}`} color={c.textMuted} />
        </Row>
        <Txt size={13.5} style={{ marginTop: 6 }}>{t('tariffs.topup', { c: d.topup.credits, p: fmtNum(d.topup.price_uzs) })}</Txt>
        {d.demo_mode ? <Txt size={12.5} muted style={{ marginTop: 4 }}>{t('tariffs.demoNote')}</Txt> : null}
      </Box>
      <Box>
        <H size={16}>{t('tariffs.costs')}</H>
        {Object.entries(d.costs).map(([k, v]) => (
          <Row key={k} style={{ justifyContent: 'space-between', paddingVertical: 4 }}>
            <Txt size={13.5}>{t(`tariffs.c_${k}`, { defaultValue: k })}</Txt>
            <Txt bold size={13.5}>{v} {t('common.credits')}</Txt>
          </Row>
        ))}
      </Box>
    </Screen>
  );
}

const styles = StyleSheet.create({
  col: { borderRadius: radius.lg, padding: space.lg, overflow: 'hidden' },
  ribbon: { position: 'absolute', top: 0, right: 0, paddingHorizontal: 12, paddingVertical: 4, borderBottomLeftRadius: radius.md },
});
