import { useRouter } from 'expo-router';
import { useTranslation } from 'react-i18next';
import { Modal, Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { filledSections } from '@/lib/passport';
import { useApp } from '@/lib/store';
import { radius, space } from '@/lib/theme';
import { useColors } from '@/lib/use-colors';

import { Btn, Icon, Row, Txt } from './ui';

function when(ts: number): string {
  const d = new Date(ts);
  const now = new Date();
  if (d.toDateString() === now.toDateString()) {
    return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  }
  return `${String(d.getDate()).padStart(2, '0')}.${String(d.getMonth() + 1).padStart(2, '0')}`;
}

/** Suhbatlar ro'yxati: "Yangi suhbat" tugmasi, har suhbat — sarlavha, vaqt va pasportdagi barglar soni. */
export function ConversationList({ onPicked, showNav }: { onPicked?: () => void; showNav?: boolean }) {
  const { t } = useTranslation();
  const c = useColors();
  const router = useRouter();
  const { conversations, activeId, newConversation, selectConversation, deleteConversation, user } = useApp();
  return (
    <View style={{ flex: 1, gap: space.sm }}>
      <Btn icon="add" title={t('conv.new')} onPress={() => { newConversation(); onPicked?.(); }} />
      <Txt bold size={13} muted style={{ marginTop: 4, marginLeft: 4 }}>{t('conv.title')}</Txt>
      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ gap: 4 }}>
        {conversations.map((cv) => {
          const on = cv.id === activeId;
          const leaves = Object.values(filledSections(cv.passport)).filter(Boolean).length;
          return (
            <Pressable key={cv.id} onPress={() => { selectConversation(cv.id); onPicked?.(); }}
              style={({ pressed }) => [styles.item, { backgroundColor: on ? c.mint : pressed ? c.surfaceAlt : 'transparent', borderColor: on ? c.accent : 'transparent' }]}>
              <View style={{ flex: 1, minWidth: 0 }}>
                <Txt size={14.5} bold={on} numberOfLines={1}>{cv.title || t('conv.untitled')}</Txt>
                <Row gap={6}>
                  <Txt size={12} muted>{when(cv.updatedAt)}</Txt>
                  {leaves ? (
                    <Row gap={2}>
                      <Icon name="leaf" size={12} color={c.leafOn} />
                      <Txt size={12} style={{ color: c.leafOn }}>{leaves}/5</Txt>
                    </Row>
                  ) : null}
                </Row>
              </View>
              {cv.messages.length || Object.keys(cv.passport).length ? (
                <Pressable onPress={() => deleteConversation(cv.id)} hitSlop={8} accessibilityLabel={t('conv.delete')}>
                  <Icon name="trash-outline" size={16} color={c.textMuted} />
                </Pressable>
              ) : null}
            </Pressable>
          );
        })}
      </ScrollView>
      {showNav ? (
        <View style={[styles.nav, { borderColor: c.border }]}>
          <Pressable onPress={() => router.push('/profile')} style={styles.navItem}>
            <Icon name="person-circle-outline" size={20} color={c.primary} />
            <Txt size={14} numberOfLines={1} style={{ flex: 1 }}>{user?.first_name ? `${user.first_name} ${user.last_name ?? ''}` : t('tabs.profile')}</Txt>
            {user?.demo ? <Txt size={11} bold style={{ color: c.terracotta }}>DEMO</Txt> : null}
          </Pressable>
          <Pressable onPress={() => router.push('/settings')} style={styles.navItem}>
            <Icon name="settings-outline" size={20} color={c.primary} />
            <Txt size={14}>{t('profile.settings')}</Txt>
          </Pressable>
        </View>
      ) : null}
    </View>
  );
}

/** Telefon: suhbatlar ro'yxati pastdan chiqadigan oynada. */
export function ConversationSheet({ visible, onClose }: { visible: boolean; onClose: () => void }) {
  const c = useColors();
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <Pressable style={styles.backdrop} onPress={onClose} />
      <View style={[styles.sheet, { backgroundColor: c.bg, paddingBottom: insets.bottom + space.md, borderColor: c.border }]}>
        <View style={[styles.grabber, { backgroundColor: c.border }]} />
        <ConversationList onPicked={onClose} />
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  item: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 9, paddingHorizontal: 10, borderRadius: radius.md, borderWidth: 1 },
  nav: { borderTopWidth: StyleSheet.hairlineWidth, paddingTop: space.sm, gap: 2 },
  navItem: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 8, paddingHorizontal: 6 },
  backdrop: { flex: 1, backgroundColor: 'rgba(20,26,32,0.35)' },
  sheet: { height: '70%', borderTopLeftRadius: radius.xl, borderTopRightRadius: radius.xl, padding: space.lg, borderWidth: StyleSheet.hairlineWidth },
  grabber: { width: 44, height: 5, borderRadius: 3, alignSelf: 'center', marginBottom: space.md },
});
