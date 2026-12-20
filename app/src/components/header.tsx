import { useRouter } from 'expo-router';
import { useTranslation } from 'react-i18next';
import { Pressable, StyleSheet, View } from 'react-native';

import { useCredits } from '@/lib/use-credits';
import { radius, space } from '@/lib/theme';
import { useColors } from '@/lib/use-colors';

import { Logo } from './logo';
import { IkatBorder } from './patterns';
import { Icon, Row, Txt } from './ui';

/** Yuqori panel: logotip, nom, (ixtiyoriy) qo'shimcha tugmalar va o'ng burchakda kredit hisoblagichi; ostida ikat hoshiya. */
export function AppHeader({ right, left, compact }: { right?: React.ReactNode; left?: React.ReactNode; compact?: boolean }) {
  const { t } = useTranslation();
  const c = useColors();
  const router = useRouter();
  const { credits } = useCredits();
  return (
    <View style={{ backgroundColor: c.surface }}>
      <View style={styles.bar}>
        <Row gap={10} style={{ flex: 1, minWidth: 0 }}>
          {left}
          <Logo size={compact ? 32 : 38} />
          <View style={{ flex: 1, minWidth: 0 }}>
            <Txt bold size={18} style={{ color: c.lapis, fontWeight: '700' }}>{t('app.name')}</Txt>
            {!compact ? <Txt size={12.5} muted numberOfLines={1}>{t('app.tagline')}</Txt> : null}
          </View>
        </Row>
        <Row gap={10} style={{ flexShrink: 0, marginLeft: 8 }}>
          {right}
          <Pressable onPress={() => router.push('/tariffs')} style={[styles.pill, { backgroundColor: c.mint, borderColor: c.accent }]}
            accessibilityLabel="credits">
            <Icon name="leaf" size={15} color={c.primary} />
            <Txt bold size={14} style={{ color: c.primary }}>{credits ? credits.balance : '…'}</Txt>
            <Txt size={12.5} style={{ color: c.primary }}>{credits ? credits.tariff : ''}</Txt>
          </Pressable>
        </Row>
      </View>
      <IkatBorder height={6} />
    </View>
  );
}

const styles = StyleSheet.create({
  bar: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingHorizontal: space.lg, paddingVertical: 10 },
  pill: {
    flexDirection: 'row', alignItems: 'center', gap: 5, paddingHorizontal: 11, paddingVertical: 6, borderRadius: radius.pill,
    borderWidth: StyleSheet.hairlineWidth,
  },
});
