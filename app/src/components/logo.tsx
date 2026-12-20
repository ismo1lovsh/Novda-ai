import Svg, { Circle, Defs, LinearGradient, Path, Stop } from 'react-native-svg';

import { brand } from '@/lib/theme';

/**
 * Novda logotipi — islimi uslubidagi novda bargi: ikki bo'lakli (rumiy) barg, ichida jingalak tomir
 * va pastda islimi spiral bilan tugaydigan yosh novda. Original chizma.
 */
export function Logo({ size = 36, mono }: { size?: number; mono?: string }) {
  const leaf = mono ?? 'url(#novda-leaf)';
  const line = mono ? '#fff' : brand.ivory;
  return (
    <Svg width={size} height={size} viewBox="0 0 64 64">
      <Defs>
        <LinearGradient id="novda-leaf" x1="0" y1="0" x2="1" y2="1">
          <Stop offset="0" stopColor={brand.turquoise} />
          <Stop offset="1" stopColor={brand.lapis} />
        </LinearGradient>
      </Defs>
      {!mono ? <Circle cx="32" cy="32" r="31" fill={brand.ivory} stroke={brand.turquoise} strokeWidth={1.2} /> : null}
      {/* novda: pastdan ko'tarilib, islimi spiral bilan buriladi */}
      <Path d="M30 56 C 30 48, 28 44, 24 41 C 20 38, 21 33, 25 33 C 28 33, 28 37, 25.5 37"
        stroke={mono ?? brand.lapis} strokeWidth={2.4} fill="none" strokeLinecap="round" />
      {/* asosiy barg (yuqori bo'lagi kattaroq, uchi qayrilgan — rumiy shakli) */}
      <Path d="M30 46 C 26 34, 30 18, 50 10 C 52 20, 50 28, 44 33 C 47 33, 49 35, 50 37 C 44 42, 36 45, 30 46 Z" fill={leaf} />
      {/* barg ichidagi jingalak tomir */}
      <Path d="M31 44 C 35 36, 40 27, 47 15" stroke={line} strokeWidth={1.8} fill="none" strokeLinecap="round" />
      <Path d="M36 37 C 39 37, 41 35, 40.5 33 M 40 30 C 42.5 30, 44 28.5, 43.5 26.5" stroke={line} strokeWidth={1.4} fill="none" strokeLinecap="round" />
      {/* kichik g'uncha — za'faron */}
      {!mono ? <Circle cx="21.5" cy="47" r="3" fill={brand.saffron} /> : null}
      {!mono ? <Path d="M24 47.5 C 26 48.5, 28 49.5, 29.5 52" stroke={brand.lapis} strokeWidth={1.4} fill="none" strokeLinecap="round" /> : null}
    </Svg>
  );
}
