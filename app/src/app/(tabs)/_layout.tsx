import Ionicons from '@expo/vector-icons/Ionicons';
import { Redirect, Tabs } from 'expo-router';
import { useTranslation } from 'react-i18next';
import { Platform, useWindowDimensions } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { useApp } from '@/lib/store';
import { fontFor, WIDE } from '@/lib/theme';
import { useColors } from '@/lib/use-colors';

type IconName = React.ComponentProps<typeof Ionicons>['name'];

export default function TabLayout() {
  const { t } = useTranslation();
  const c = useColors();
  const { width } = useWindowDimensions();
  const { ready, user, guest } = useApp();
  const insets = useSafeAreaInsets();
  // kompyuter (keng web) ekranida pastki tablar yashiriladi — chap ustunda suhbatlar va profil havolasi bor
  const wide = Platform.OS === 'web' && width >= WIDE;
  if (ready && !user && !guest) return <Redirect href="/login" />;
  const icon = (name: IconName, active: IconName) =>
    function TabIcon({ color, focused, size }: { color: unknown; focused: boolean; size: number }) {
      return <Ionicons name={focused ? active : name} size={size} color={color as string} />;
    };
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: c.primary,
        tabBarInactiveTintColor: c.textMuted,
        // Noto Sans harflari balandroq — standart 49px panelda yozuv kesilib qoladi, shuning uchun balandlik aniq beriladi
        tabBarLabelStyle: { fontFamily: fontFor('600'), fontSize: 12.5, lineHeight: 16, flexShrink: 0 },
        tabBarStyle: wide ? { display: 'none' } : {
          backgroundColor: c.surface, borderTopColor: c.border,
          height: 70 + insets.bottom, paddingTop: 6, paddingBottom: 8 + insets.bottom,
        },
      }}>
      <Tabs.Screen name="index" options={{ title: t('tabs.chat'), tabBarIcon: icon('chatbubbles-outline', 'chatbubbles') }} />
      <Tabs.Screen name="passport" options={{ title: t('tabs.passport'), tabBarIcon: icon('leaf-outline', 'leaf') }} />
      <Tabs.Screen name="profile" options={{ title: t('tabs.profile'), tabBarIcon: icon('person-circle-outline', 'person-circle') }} />
    </Tabs>
  );
}
