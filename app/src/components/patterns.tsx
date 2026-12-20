/**
 * Milliy naqshlar — Novda uchun chizilgan original SVG motivlar (hech qaysi tayyor rasmdan olinmagan):
 *  - Girih: sakkiz qirrali yulduz (xotam) va ularni bog'lovchi chiziqlar — fon uchun juda och (5–8%).
 *  - Islimi: jingalak novda va ikki bo'lakli barg (rumiy) — kartochka burchaklarida.
 *  - Rishton: feruza-lojuvard kulolchilik rozetkasi — yuklanish animatsiyasi va bo'sh ekran.
 *  - Atlas/ikat: chetlari "yoyilgan" romb to'lqinlari — sarlavha ostidagi ingichka hoshiya.
 * Naqshlar faqat bezak: matn ustiga tushmaydi yoki juda past shaffoflikda (o'qilishga xalaqit bermaydi).
 */
import { useEffect } from 'react';
import { View, type StyleProp, type ViewStyle } from 'react-native';
import Animated, { Easing, useAnimatedStyle, useSharedValue, withRepeat, withTiming, cancelAnimation } from 'react-native-reanimated';
import Svg, { Circle, Defs, G, Path, Pattern, Rect } from 'react-native-svg';

import { brand } from '@/lib/theme';

// ------------------------------------------------------------------ yordamchi geometriya
function starPath(cx: number, cy: number, R: number, r: number, n = 8, rot = 0): string {
  const pts: string[] = [];
  for (let i = 0; i < n * 2; i++) {
    const a = rot + (Math.PI * i) / n;
    const rad = i % 2 === 0 ? R : r;
    pts.push(`${(cx + rad * Math.cos(a)).toFixed(2)},${(cy + rad * Math.sin(a)).toFixed(2)}`);
  }
  return `M${pts.join('L')}Z`;
}

function polar(cx: number, cy: number, rad: number, deg: number): [number, number] {
  const a = (deg * Math.PI) / 180;
  return [cx + rad * Math.cos(a), cy + rad * Math.sin(a)];
}

// ------------------------------------------------------------------ girih (fon)
const T = 72; // plitka o'lchami
const C = T / 2;
const GIRIH_STAR = starPath(C, C, 20, 11.5, 8, -Math.PI / 8);
const GIRIH_INNER = starPath(C, C, 9, 5.2, 8, 0);
// yulduz uchlaridan plitka chetlariga bog'lovchi chiziqlar (qo'shni plitkalar bilan to'r hosil qiladi)
const GIRIH_LINKS = [0, 90, 180, 270]
  .map((d) => {
    const [x1, y1] = polar(C, C, 20, d - 22.5);
    const [x2, y2] = polar(C, C, 20, d + 22.5);
    const [ex, ey] = polar(C, C, C, d);
    return `M${x1.toFixed(2)},${y1.toFixed(2)}L${ex.toFixed(2)},${ey.toFixed(2)}L${x2.toFixed(2)},${y2.toFixed(2)}`;
  })
  .join('');
const GIRIH_CORNERS = `M0,12L12,0M${T - 12},0L${T},12M${T},${T - 12}L${T - 12},${T}M12,${T}L0,${T - 12}`;

/** Girih fon naqshi (absolute, butun maydonni to'ldiradi). opacity 0.05–0.08. */
export function GirihBackground({ color = brand.lapis, opacity = 0.06, style }: {
  color?: string; opacity?: number; style?: StyleProp<ViewStyle>;
}) {
  return (
    <View pointerEvents="none" style={[{ position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, opacity }, style]}>
      <Svg width="100%" height="100%">
        <Defs>
          <Pattern id="novda-girih" patternUnits="userSpaceOnUse" width={T} height={T}>
            <Path d={GIRIH_STAR} stroke={color} strokeWidth={1.3} fill="none" />
            <Path d={GIRIH_INNER} stroke={color} strokeWidth={1} fill="none" />
            <Path d={GIRIH_LINKS} stroke={color} strokeWidth={1.1} fill="none" />
            <Path d={GIRIH_CORNERS} stroke={color} strokeWidth={1.1} fill="none" />
            <Circle cx={C} cy={C} r={2} fill={color} />
          </Pattern>
        </Defs>
        <Rect x={0} y={0} width="100%" height="100%" fill="url(#novda-girih)" />
      </Svg>
    </View>
  );
}

// ------------------------------------------------------------------ atlas / ikat (sarlavha hoshiyasi)
const IW = 36; // bir romb kengligi
const IH = 10;
function ikatDiamond(x: number, w: number, h: number): string {
  // chetlari "yoyilgan" (ikat bo'yog'i oqib ketgandek) romb: tishli konturlar
  const m = x + w / 2;
  const y = h / 2;
  return [
    `M${x},${y}`,
    `L${m - w * 0.28},${y - h * 0.32}L${m - w * 0.22},${y - h * 0.18}L${m - w * 0.12},${y - h * 0.5}`,
    `L${m},${y - h * 0.42}L${m + w * 0.12},${y - h * 0.5}L${m + w * 0.22},${y - h * 0.18}L${m + w * 0.28},${y - h * 0.32}`,
    `L${x + w},${y}`,
    `L${m + w * 0.28},${y + h * 0.32}L${m + w * 0.22},${y + h * 0.18}L${m + w * 0.12},${y + h * 0.5}`,
    `L${m},${y + h * 0.42}L${m - w * 0.12},${y + h * 0.5}L${m - w * 0.22},${y + h * 0.18}L${m - w * 0.28},${y + h * 0.32}Z`,
  ].join('');
}

/** Ingichka atlas/ikat hoshiyasi — sarlavha ostida. */
export function IkatBorder({ height = 7, style }: { height?: number; style?: StyleProp<ViewStyle> }) {
  const w = IW * 4;
  return (
    <View pointerEvents="none" style={[{ height, width: '100%', overflow: 'hidden' }, style]}>
      <Svg width="100%" height={height} preserveAspectRatio="none">
        <Defs>
          <Pattern id="novda-ikat" patternUnits="userSpaceOnUse" width={w} height={IH} x={0} y={0}>
            <Rect x={0} y={0} width={w} height={IH} fill={brand.ivory} />
            <Path d={ikatDiamond(0, IW, IH)} fill={brand.turquoise} />
            <Path d={ikatDiamond(IW, IW, IH)} fill={brand.lapis} />
            <Path d={ikatDiamond(IW * 2, IW, IH)} fill={brand.terracotta} />
            <Path d={ikatDiamond(IW * 3, IW, IH)} fill={brand.saffron} />
            <Path d={`M${IW * 0.5 - 2},${IH / 2}h4M${IW * 1.5 - 2},${IH / 2}h4M${IW * 2.5 - 2},${IH / 2}h4M${IW * 3.5 - 2},${IH / 2}h4`}
              stroke={brand.ivory} strokeWidth={1.4} />
          </Pattern>
        </Defs>
        <Rect x={0} y={0} width="100%" height={height} fill="url(#novda-ikat)" />
      </Svg>
    </View>
  );
}

// ------------------------------------------------------------------ islimi (burchak bezagi)
// 40x40 maydonda chap-yuqori burchakdan chiquvchi jingalak novda + ikki bo'lakli barg + kichik g'uncha
const ISLIMI_STEM = 'M3,37 C3,20 12,7 29,4 C36,3 39,8 36,12 C33,16 28,13 30,10';
const ISLIMI_LEAF = 'M10,22 C6,16 9,10 15,10 C14,14 16,17 19,18 C15,19 12,21 10,22 Z';
const ISLIMI_LEAF2 = 'M20,9 C19,5 22,2 26,3 C24,5 24,7 25,9 C23,9 21,9 20,9 Z';
const ISLIMI_BUD = 'M5,31 C1,29 1,25 4,24 C6,26 7,28 5,31 Z';

/** Kartochka burchagidagi kichik islimi. corner: tl | tr | bl | br. */
export function IslimiCorner({ size = 34, color = brand.turquoise, corner = 'tr', opacity = 0.55, style }: {
  size?: number; color?: string; corner?: 'tl' | 'tr' | 'bl' | 'br'; opacity?: number; style?: StyleProp<ViewStyle>;
}) {
  const flipX = corner === 'tr' || corner === 'br';
  const flipY = corner === 'bl' || corner === 'br';
  const pos: ViewStyle = {
    position: 'absolute', width: size, height: size, opacity,
    ...(corner.includes('t') ? { top: 4 } : { bottom: 4 }),
    ...(corner.includes('l') ? { left: 4 } : { right: 4 }),
  };
  return (
    <View pointerEvents="none" style={[pos, style]}>
      <Svg width={size} height={size} viewBox="0 0 40 40">
        <G transform={`translate(${flipX ? 40 : 0},${flipY ? 40 : 0}) scale(${flipX ? -1 : 1},${flipY ? -1 : 1})`}>
          <Path d={ISLIMI_STEM} stroke={color} strokeWidth={1.6} fill="none" strokeLinecap="round" />
          <Path d={ISLIMI_LEAF} fill={color} />
          <Path d={ISLIMI_LEAF2} fill={color} opacity={0.8} />
          <Path d={ISLIMI_BUD} fill={brand.terracotta} opacity={0.8} />
        </G>
      </Svg>
    </View>
  );
}

// ------------------------------------------------------------------ Rishton rozetkasi
const ROSETTE_PETALS = Array.from({ length: 12 }, (_, i) => i * 30);

/** Rishton kulolchiligi uslubidagi rozetka (feruza-lojuvard). */
export function RishtonRosette({ size = 64 }: { size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 100 100">
      <Circle cx={50} cy={50} r={48} fill={brand.ivory} stroke={brand.lapis} strokeWidth={2.5} />
      <Circle cx={50} cy={50} r={42} fill="none" stroke={brand.turquoise} strokeWidth={1.2} strokeDasharray="2 3" />
      {ROSETTE_PETALS.map((d) => (
        <G key={d} transform={`rotate(${d} 50 50)`}>
          <Path d="M50,12 C57,22 57,32 50,40 C43,32 43,22 50,12 Z" fill={d % 60 === 0 ? brand.lapis : brand.turquoise} />
          <Circle cx={50} cy={9} r={1.8} fill={brand.terracotta} />
        </G>
      ))}
      <Path d={starPath(50, 50, 13, 7, 8, -Math.PI / 8)} fill={brand.saffron} />
      <Circle cx={50} cy={50} r={4.5} fill={brand.lapis} />
    </Svg>
  );
}

/** Yuklanish animatsiyasi: aylanuvchi Rishton rozetkasi. */
export function PatternLoader({ size = 40 }: { size?: number }) {
  const rot = useSharedValue(0);
  useEffect(() => {
    rot.value = withRepeat(withTiming(360, { duration: 2400, easing: Easing.linear }), -1, false);
    return () => cancelAnimation(rot);
  }, [rot]);
  const st = useAnimatedStyle(() => ({ transform: [{ rotate: `${rot.value}deg` }] }));
  return (
    <Animated.View style={[{ width: size, height: size }, st]} accessibilityRole="progressbar">
      <RishtonRosette size={size} />
    </Animated.View>
  );
}
