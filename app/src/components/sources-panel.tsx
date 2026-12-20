import * as WebBrowser from 'expo-web-browser';
import { useTranslation } from 'react-i18next';
import { Modal, Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import type { Source } from '@/lib/api';
import { fmtDate } from '@/lib/format';
import { radius, space } from '@/lib/theme';
import { useColors } from '@/lib/use-colors';

import { Btn, Icon, Row, Txt, type IconName } from './ui';

const ICON: Record<string, IconName> = { excel: 'grid-outline', lex: 'library-outline', siat: 'stats-chart-outline', osm: 'map-outline' };

export function SourcesList({ sources, highlight }: { sources: Source[]; highlight?: string | null }) {
  const { t } = useTranslation();
  const c = useColors();
  if (!sources.length) return <Txt muted size={13}>{t('chat.noSources')}</Txt>;
  return (
    <View style={{ gap: space.sm }}>
      {sources.map((s) => (
        <View key={s.id} style={[styles.item, { borderColor: highlight === s.id ? c.primary : c.border, backgroundColor: c.surface }]}>
          <Row style={{ alignItems: 'flex-start' }}>
            <View style={[styles.icon, { backgroundColor: c.mint }]}>
              <Icon name={ICON[s.type] ?? 'document-outline'} size={16} color={c.primary} />
            </View>
            <View style={{ flex: 1 }}>
              <Txt size={11.5} muted>{s.id} · {t(`src.${s.type}`, { defaultValue: s.type })}</Txt>
              <Txt bold size={13.5}>{s.title}</Txt>
              {s.number || s.date ? (
                <Txt size={12.5} muted>{[s.number ? `№ ${s.number}` : null, s.date].filter(Boolean).join(' · ')}</Txt>
              ) : null}
              {s.detail ? <Txt size={12.5}>{s.detail}</Txt> : null}
              {s.updated ? <Txt size={11.5} muted>{t('src.updated')}: {fmtDate(s.updated)}</Txt> : null}
              {s.url ? (
                <Btn small kind="ghost" icon="open-outline" title={t('src.open')} onPress={() => WebBrowser.openBrowserAsync(s.url!)}
                  style={{ alignSelf: 'flex-start', marginTop: 6 }} />
              ) : null}
            </View>
          </Row>
        </View>
      ))}
    </View>
  );
}

/** Yon panel (keng ekran). */
export function SourcesSide({ sources, highlight }: { sources: Source[]; highlight?: string | null }) {
  const { t } = useTranslation();
  const c = useColors();
  return (
    <View style={[styles.side, { borderColor: c.border, backgroundColor: c.bg }]}>
      <Txt bold size={16} style={{ marginBottom: space.sm }}>{t('chat.sources')}</Txt>
      <ScrollView>
        <SourcesList sources={sources} highlight={highlight} />
      </ScrollView>
    </View>
  );
}

/** Pastdan chiqadigan oyna (telefon). */
export function SourcesSheet({ visible, onClose, sources, highlight }: {
  visible: boolean; onClose: () => void; sources: Source[]; highlight?: string | null;
}) {
  const { t } = useTranslation();
  const c = useColors();
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <Pressable style={styles.backdrop} onPress={onClose} />
      <View style={[styles.sheet, { backgroundColor: c.bg, paddingBottom: insets.bottom + space.lg, borderColor: c.border }]}>
        <View style={[styles.grabber, { backgroundColor: c.border }]} />
        <Row style={{ justifyContent: 'space-between', marginBottom: space.sm }}>
          <Txt bold size={17}>{t('chat.sources')}</Txt>
          <Pressable onPress={onClose} hitSlop={10}>
            <Icon name="close" size={22} />
          </Pressable>
        </Row>
        <ScrollView>
          <SourcesList sources={sources} highlight={highlight} />
        </ScrollView>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  item: { borderWidth: 1, borderRadius: radius.md, padding: space.md },
  icon: { width: 30, height: 30, borderRadius: 9, alignItems: 'center', justifyContent: 'center', marginRight: 4 },
  side: { width: 340, borderLeftWidth: StyleSheet.hairlineWidth, padding: space.lg },
  backdrop: { flex: 1, backgroundColor: 'rgba(0,0,0,0.35)' },
  sheet: { maxHeight: '75%', borderTopLeftRadius: radius.xl, borderTopRightRadius: radius.xl, padding: space.lg, borderWidth: StyleSheet.hairlineWidth },
  grabber: { width: 44, height: 5, borderRadius: 3, alignSelf: 'center', marginBottom: space.md },
});
