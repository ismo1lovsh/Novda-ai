/**
 * Novda AI dizayni: o'zbek milliy ranglari — feruza, lojuvard (lapis), terrakota, za'faron — iliq fil suyagi fonida.
 * Standart mavzu — kunduzgi (yorug'). Tungi mavzu sozlamalarda ixtiyoriy; "auto" — 07:00–19:00 kunduzgi.
 *
 * Kontrast (WCAG AA, oddiy matn ≥ 4,5): matn/fon 13,6; xira matn/fon 5,9; oq/primary 5,9; primary/fon 5,5;
 * oq/lojuvard 8,4; terrakota matni (#A64E28)/fon 5,3. Ochiq feruza (#1FA3A3) va za'faron — faqat bezak va yirik elementlar.
 */
import { useEffect, useState } from 'react';
import { Platform } from 'react-native';

export type ThemeMode = 'auto' | 'light' | 'dark';

/** Brend ranglari (naqshlar va bezak uchun — matn uchun emas). */
export const brand = {
  turquoise: '#1FA3A3',
  lapis: '#1E4D8C',
  terracotta: '#C8643B',
  saffron: '#E3A72F',
  ivory: '#FBF8F1',
};

export const palette = {
  light: {
    bg: '#FBF8F1',
    surface: '#FFFFFF',
    surfaceAlt: '#F3EEE2',
    mint: '#E6F4F3',
    border: '#E4DCCB',
    text: '#1F2A3C',
    textMuted: '#556274',
    primary: '#11706F',
    primaryText: '#FFFFFF',
    accent: '#1FA3A3',
    lapis: '#1E4D8C',
    terracotta: '#A64E28',
    saffron: '#E3A72F',
    userBubble: '#1E4D8C',
    userText: '#FFFFFF',
    danger: '#B3261E',
    warn: '#8A5F00',
    low: '#1FA3A3',
    avg: '#E3A72F',
    high: '#C8643B',
    official: '#1E4D8C',
    user: '#6A3FB5',
    leafOn: '#2B7F4A',
    leafOff: '#D8CFBC',
    pattern: '#1E4D8C',
    shadow: 'rgba(31, 42, 60, 0.08)',
  },
  dark: {
    bg: '#141A20',
    surface: '#1C242C',
    surfaceAlt: '#232D37',
    mint: '#173538',
    border: '#2E3A46',
    text: '#EDE7DA',
    textMuted: '#A9B2BD',
    primary: '#3CC0C0',
    primaryText: '#0B1A1F',
    accent: '#3CC0C0',
    lapis: '#8FB3EA',
    terracotta: '#E8916A',
    saffron: '#E9B850',
    userBubble: '#2A5288',
    userText: '#FFFFFF',
    danger: '#F08A80',
    warn: '#E9B850',
    low: '#3CC0C0',
    avg: '#E9B850',
    high: '#E8916A',
    official: '#8FB3EA',
    user: '#B9A0F0',
    leafOn: '#5CC487',
    leafOff: '#3A4652',
    pattern: '#8FB3EA',
    shadow: 'rgba(0, 0, 0, 0.35)',
  },
};

export type Colors = typeof palette.light;

export const radius = { sm: 8, md: 12, lg: 18, xl: 24, pill: 999 };
export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 };

/** Shrift: Noto Sans — o'zbek lotin harflari (oʻ, gʻ, sh, ch) va kirillni to'liq chiqaradi. */
export const fonts = {
  regular: 'NotoSans_400Regular',
  medium: 'NotoSans_600SemiBold',
  semibold: 'NotoSans_600SemiBold',
  bold: 'NotoSans_700Bold',
};

/** Matn o'lchami: o'qilishi oson bo'lishi uchun asosiy matn 16. */
export const type = { body: 16, small: 14, tiny: 12.5, h1: 26, h2: 20, h3: 17 };

export function fontFor(weight?: '400' | '500' | '600' | '700'): string {
  if (weight === '700') return fonts.bold;
  if (weight === '600') return fonts.semibold;
  if (weight === '500') return fonts.medium;
  return fonts.regular;
}

/** 07:00–19:00 — kunduz. */
export function isDayTime(d = new Date()): boolean {
  const h = d.getHours();
  return h >= 7 && h < 19;
}

/** Mavzuni har daqiqada qayta tekshiradi (auto rejimida soat 19:00 da o'zi almashadi). */
export function useResolvedScheme(mode: ThemeMode): 'light' | 'dark' {
  const [day, setDay] = useState(isDayTime());
  useEffect(() => {
    if (mode !== 'auto') return;
    const t = setInterval(() => setDay(isDayTime()), 60_000);
    return () => clearInterval(t);
  }, [mode]);
  if (mode === 'light') return 'light';
  if (mode === 'dark') return 'dark';
  return day ? 'light' : 'dark';
}

export function cardShadow(c: Colors) {
  return Platform.select({
    web: { boxShadow: `0 1px 2px ${c.shadow}, 0 6px 18px ${c.shadow}` },
    default: { shadowColor: '#1F2A3C', shadowOpacity: 0.07, shadowRadius: 10, shadowOffset: { width: 0, height: 3 }, elevation: 2 },
  });
}

/** Kompyuter (keng web) chegarasi: 3 ustunli suhbat sahifasi va yashirin pastki tablar. */
export const WIDE = 1100;
