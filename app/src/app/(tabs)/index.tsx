/**
 * Asosiy ekran — Suhbat.
 *  - Kompyuter (keng web): 3 ustun — suhbatlar ro'yxati | chat | "Mening dorixonam" paneli.
 *  - Telefon: chat asosiy ekran; tepada o'suvchi novda belgisi "Mening dorixonam"ni pastdan ochadi,
 *    chapdagi tugma suhbatlar ro'yxatini ochadi.
 */
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Platform, Pressable, ScrollView, StyleSheet, useWindowDimensions, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { ChatView } from '@/components/chat-view';
import { ConversationList, ConversationSheet } from '@/components/conversation-list';
import { AppHeader } from '@/components/header';
import { PassportPanel, PassportSheet, usePassportProgress } from '@/components/passport-panel';
import { Seedling } from '@/components/seedling';
import { Icon, Txt } from '@/components/ui';
import { useApp } from '@/lib/store';
import { space, WIDE } from '@/lib/theme';
import { useColors } from '@/lib/use-colors';

export default function ChatScreen() {
  const { t } = useTranslation();
  const c = useColors();
  const { width } = useWindowDimensions();
  const wide = Platform.OS === 'web' && width >= WIDE;
  const { active, newConversation } = useApp();
  const { arr, count } = usePassportProgress(active.passport);
  const [convOpen, setConvOpen] = useState(false);
  const [passOpen, setPassOpen] = useState(false);

  if (wide) {
    return (
      <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: c.bg }}>
        <AppHeader />
        <View style={{ flex: 1, flexDirection: 'row' }}>
          <View style={[styles.left, { borderColor: c.border, backgroundColor: c.surface }]}>
            <ConversationList showNav />
          </View>
          <View style={{ flex: 1 }}>
            <ChatView key={active.id} />
          </View>
          <View style={[styles.right, { borderColor: c.border }]}>
            <ScrollView contentContainerStyle={{ padding: space.md }} keyboardShouldPersistTaps="handled">
              <PassportPanel />
            </ScrollView>
          </View>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: c.bg }}>
      <AppHeader
        compact
        left={
          <Pressable onPress={() => setConvOpen(true)} hitSlop={8} accessibilityLabel={t('conv.title')}>
            <Icon name="menu" size={24} color={c.primary} />
          </Pressable>
        }
        right={
          <>
            <Pressable onPress={newConversation} hitSlop={8} accessibilityLabel={t('conv.new')}>
              <Icon name="create-outline" size={22} color={c.primary} />
            </Pressable>
            <Pressable onPress={() => setPassOpen(true)} accessibilityLabel={t('passport.open')} style={styles.seedBtn}>
              <Seedling filled={arr} size={36} />
              <Txt size={11} bold style={{ color: c.leafOn, marginTop: -2 }}>{count}/5</Txt>
            </Pressable>
          </>
        }
      />
      <ChatView key={active.id} />
      <ConversationSheet visible={convOpen} onClose={() => setConvOpen(false)} />
      <PassportSheet visible={passOpen} onClose={() => setPassOpen(false)} />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  left: { width: 270, borderRightWidth: StyleSheet.hairlineWidth, padding: space.md },
  right: { width: 400, borderLeftWidth: StyleSheet.hairlineWidth },
  seedBtn: { alignItems: 'center', justifyContent: 'center' },
});
