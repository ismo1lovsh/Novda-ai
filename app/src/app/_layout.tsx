import '@/global.css';
import '@/lib/i18n';

import { NotoSans_400Regular } from '@expo-google-fonts/noto-sans/400Regular';
import { NotoSans_600SemiBold } from '@expo-google-fonts/noto-sans/600SemiBold';
import { NotoSans_700Bold } from '@expo-google-fonts/noto-sans/700Bold';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useFonts } from 'expo-font';
import { DarkTheme, DefaultTheme, Stack, ThemeProvider } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';

import { AppProvider } from '@/lib/store';
import { fonts, palette } from '@/lib/theme';
import { useScheme } from '@/lib/use-colors';

SplashScreen.preventAutoHideAsync().catch(() => {});

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 60_000, refetchOnWindowFocus: false } },
});

function Themed() {
  const scheme = useScheme();
  const { t } = useTranslation();
  const p = palette[scheme];
  const base = scheme === 'dark' ? DarkTheme : DefaultTheme;
  const theme = {
    ...base,
    colors: { ...base.colors, primary: p.primary, background: p.bg, card: p.surface, text: p.text, border: p.border },
  };
  return (
    <ThemeProvider value={theme}>
      <StatusBar style={scheme === 'dark' ? 'light' : 'dark'} />
      <Stack screenOptions={{
        headerTintColor: p.primary, headerStyle: { backgroundColor: p.surface },
        headerTitleStyle: { color: p.lapis, fontFamily: fonts.bold }, contentStyle: { backgroundColor: p.bg },
      }}>
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        <Stack.Screen name="login" options={{ headerShown: false }} />
        <Stack.Screen name="article" options={{ title: t('article.title') }} />
        <Stack.Screen name="tariffs" options={{ title: t('tariffs.title') }} />
        <Stack.Screen name="settings" options={{ title: t('settings.title') }} />
        <Stack.Screen name="sources" options={{ title: t('sources.title') }} />
        <Stack.Screen name="p/[doc]" options={{ title: t('doc.title') }} />
      </Stack>
    </ThemeProvider>
  );
}

export default function RootLayout() {
  // Noto Sans: o'zbek lotin (oʻ, gʻ) va kirill harflari uchun to'liq qamrov
  const [loaded, error] = useFonts({
    [fonts.regular]: NotoSans_400Regular,
    [fonts.semibold]: NotoSans_600SemiBold,
    [fonts.bold]: NotoSans_700Bold,
  });
  const ready = loaded || !!error;
  useEffect(() => {
    if (ready) SplashScreen.hideAsync().catch(() => {});
  }, [ready]);
  if (!ready) return null;
  return (
    <QueryClientProvider client={queryClient}>
      <AppProvider>
        <Themed />
      </AppProvider>
    </QueryClientProvider>
  );
}
