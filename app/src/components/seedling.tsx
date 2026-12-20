/**
 * O'sib boruvchi novda: "Mening dorixonam" pasportining har bir to'ldirilgan bo'limi uchun bitta barg yashil bo'ladi
 * (Joy, Bino, Litsenziya, Xarajat, Assortiment). Hammasi to'lsa — tepada za'faron g'uncha ochiladi.
 * Tuvak — Rishton kulolchiligi uslubida (terrakota, feruza hoshiya).
 */
import { useEffect } from 'react';
import Animated, { useAnimatedStyle, useSharedValue, withSequence, withSpring, withTiming } from 'react-native-reanimated';
import Svg, { Circle, G, Path } from 'react-native-svg';

import { brand } from '@/lib/theme';
import { useColors } from '@/lib/use-colors';

// barglar joyi (poyaning chap/o'ng tomonida, pastdan yuqoriga)
const LEAVES: { x: number; y: number; flip: boolean; rot: number }[] = [
  { x: 50, y: 82, flip: true, rot: -18 },
  { x: 50, y: 70, flip: false, rot: 18 },
  { x: 50, y: 58, flip: true, rot: -24 },
  { x: 50, y: 46, flip: false, rot: 24 },
  { x: 50, y: 35, flip: true, rot: -30 },
];
// bitta barg: poyadan chiqib, uchi qayrilgan (islimi shakli)
const LEAF = 'M0,0 C6,-8 18,-10 26,-4 C20,2 10,5 0,0 Z';
const VEIN = 'M1,-0.5 C8,-3 15,-4.5 22,-4';

export function Seedling({ filled, size = 120 }: { filled: boolean[]; size?: number }) {
  const c = useColors();
  const count = filled.filter(Boolean).length;
  const all = count === LEAVES.length;
  const scale = useSharedValue(1);
  useEffect(() => {
    scale.value = withSequence(withTiming(1.08, { duration: 160 }), withSpring(1));
  }, [count, scale]);
  const st = useAnimatedStyle(() => ({ transform: [{ scale: scale.value }] }));
  return (
    <Animated.View style={[{ width: size, height: size }, st]} accessibilityLabel={`novda ${count}/5`}>
      <Svg width={size} height={size} viewBox="0 0 100 110">
        {/* poya */}
        <Path d="M50 94 C 49 80, 52 66, 49 52 C 47 42, 51 32, 50 24" stroke={brand.lapis} strokeWidth={2.6} fill="none" strokeLinecap="round" />
        {LEAVES.map((l, i) => {
          const on = !!filled[i];
          return (
            <G key={i} transform={`translate(${l.x} ${l.y}) scale(${l.flip ? -1 : 1} 1) rotate(${l.rot})`}>
              <Path d={LEAF} fill={on ? c.leafOn : 'none'} stroke={on ? c.leafOn : c.leafOff} strokeWidth={1.6} />
              {on ? <Path d={VEIN} stroke={brand.ivory} strokeWidth={1} fill="none" strokeLinecap="round" /> : null}
            </G>
          );
        })}
        {/* tepada islimi jingalak yoki g'uncha */}
        {all ? (
          <G>
            {[0, 72, 144, 216, 288].map((d) => (
              <Path key={d} d="M50 22 C 46 16, 47 11, 50 9 C 53 11, 54 16, 50 22 Z" fill={brand.saffron} transform={`rotate(${d} 50 22)`} />
            ))}
            <Circle cx={50} cy={22} r={3} fill={brand.terracotta} />
          </G>
        ) : (
          <Path d="M50 24 C 50 19, 54 17, 56 19 C 58 21, 56 24, 54 23" stroke={brand.lapis} strokeWidth={2} fill="none" strokeLinecap="round" />
        )}
        {/* Rishton tuvagi */}
        <Path d="M30 92 L70 92 L65 108 L35 108 Z" fill={brand.terracotta} />
        <Path d="M28 90 L72 90 L72 95 L28 95 Z" fill={brand.lapis} />
        <Path d="M38 100 L42 97 L46 100 L50 97 L54 100 L58 97 L62 100" stroke={brand.turquoise} strokeWidth={1.4} fill="none" />
      </Svg>
    </Animated.View>
  );
}
