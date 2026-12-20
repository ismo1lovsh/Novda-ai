import Ionicons from '@expo/vector-icons/Ionicons';
import type { ComponentProps, ReactNode } from 'react';
import { ActivityIndicator, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View, type StyleProp, type TextStyle, type ViewStyle } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { tap } from '@/lib/haptics';
import { cardShadow, fontFor, radius, space } from '@/lib/theme';
import { useColors } from '@/lib/use-colors';

import { IslimiCorner, PatternLoader } from './patterns';

type Weight = '400' | '500' | '600' | '700';

/** Shrift oilasi og'irlikka qarab (Noto Sans). Telefonda fontWeight qo'yilmaydi — shrift faylining o'zi qalin. */
export function fontStyle(weight: Weight = '400'): TextStyle {
  return Platform.OS === 'web' ? { fontFamily: fontFor(weight), fontWeight: weight } : { fontFamily: fontFor(weight) };
}

export type IconName = ComponentProps<typeof Ionicons>['name'];

export function Icon({ name, size = 20, color }: { name: IconName; size?: number; color?: string }) {
  const c = useColors();
  return <Ionicons name={name} size={size} color={color ?? c.text} />;
}

export function Screen({ children, scroll = true, style, edges }: {
  children: ReactNode; scroll?: boolean; style?: StyleProp<ViewStyle>; edges?: ('top' | 'bottom' | 'left' | 'right')[];
}) {
  const c = useColors();
  return (
    <SafeAreaView edges={edges ?? ['top', 'left', 'right']} style={{ flex: 1, backgroundColor: c.bg }}>
      {scroll ? (
        <ScrollView contentContainerStyle={[styles.screenPad, style]} keyboardShouldPersistTaps="handled">
          <View style={styles.maxW}>{children}</View>
        </ScrollView>
      ) : (
        <View style={[{ flex: 1 }, style]}>{children}</View>
      )}
    </SafeAreaView>
  );
}

export function Txt({ children, style, muted, size = 16, bold, numberOfLines, selectable }: {
  children: ReactNode; style?: StyleProp<TextStyle>; muted?: boolean; size?: number; bold?: boolean; numberOfLines?: number; selectable?: boolean;
}) {
  const c = useColors();
  const flat = StyleSheet.flatten(style) ?? {};
  const fw = flat.fontWeight;
  const weight: Weight = fw === '700' || fw === 'bold' || fw === '800' || fw === '900' ? '700'
    : fw === '600' ? '600' : fw === '500' ? '500' : bold ? '600' : '400';
  return (
    <Text
      selectable={selectable}
      numberOfLines={numberOfLines}
      style={[{ color: muted ? c.textMuted : c.text, fontSize: size, lineHeight: Math.round(size * 1.5) }, style, fontStyle(weight)]}>
      {children}
    </Text>
  );
}

export function H({ children, size = 21, style }: { children: ReactNode; size?: number; style?: StyleProp<TextStyle> }) {
  const c = useColors();
  return <Txt size={size} bold style={[{ fontWeight: '700', marginBottom: space.sm, color: c.lapis }, style]}>{children}</Txt>;
}

export function Box({ children, style, tint, ornament }: {
  children: ReactNode; style?: StyleProp<ViewStyle>; tint?: boolean; ornament?: boolean;
}) {
  const c = useColors();
  return (
    <View style={[styles.box, { backgroundColor: tint ? c.surfaceAlt : c.surface, borderColor: c.border }, cardShadow(c) as ViewStyle, style]}>
      {ornament ? <IslimiCorner corner="tr" size={30} color={c.accent} opacity={0.5} /> : null}
      {children}
    </View>
  );
}

export function Btn({ title, onPress, icon, kind = 'primary', small, disabled, loading, style }: {
  title: string; onPress?: () => void; icon?: IconName; kind?: 'primary' | 'ghost' | 'soft'; small?: boolean; disabled?: boolean;
  loading?: boolean; style?: StyleProp<ViewStyle>;
}) {
  const c = useColors();
  const bg = kind === 'primary' ? c.primary : kind === 'soft' ? c.mint : 'transparent';
  const fg = kind === 'primary' ? c.primaryText : c.primary;
  return (
    <Pressable
      accessibilityRole="button"
      disabled={disabled || loading}
      onPress={() => {
        tap();
        onPress?.();
      }}
      style={({ pressed }) => [
        styles.btn,
        small && styles.btnSmall,
        { backgroundColor: bg, borderColor: kind === 'ghost' ? c.border : bg, opacity: disabled ? 0.5 : pressed ? 0.8 : 1 },
        style,
      ]}>
      {loading ? <ActivityIndicator size="small" color={fg} /> : icon ? <Ionicons name={icon} size={small ? 16 : 19} color={fg} /> : null}
      <Text style={[{ color: fg, fontSize: small ? 14 : 16 }, fontStyle('600')]}>{title}</Text>
    </Pressable>
  );
}

export function Chip({ label, onPress, active, icon }: { label: string; onPress?: () => void; active?: boolean; icon?: IconName }) {
  const c = useColors();
  return (
    <Pressable
      onPress={() => {
        tap();
        onPress?.();
      }}
      style={({ pressed }) => [
        styles.chip,
        { backgroundColor: active ? c.primary : c.surface, borderColor: active ? c.primary : c.border, opacity: pressed ? 0.8 : 1 },
      ]}>
      {icon ? <Ionicons name={icon} size={15} color={active ? c.primaryText : c.primary} /> : null}
      <Text style={[{ color: active ? c.primaryText : c.text, fontSize: 14.5 }, fontStyle('400')]}>{label}</Text>
    </Pressable>
  );
}

export function Badge({ label, color }: { label: string; color?: string }) {
  const c = useColors();
  const col = color ?? c.primary;
  return (
    <View style={[styles.badge, { borderColor: col }]}>
      <Text style={[{ color: col, fontSize: 12 }, fontStyle('600')]}>{label}</Text>
    </View>
  );
}

export function Row({ children, style, gap = space.sm, wrap }: { children: ReactNode; style?: StyleProp<ViewStyle>; gap?: number; wrap?: boolean }) {
  return <View style={[{ flexDirection: 'row', alignItems: 'center', gap, flexWrap: wrap ? 'wrap' : 'nowrap' }, style]}>{children}</View>;
}

export function Divider() {
  const c = useColors();
  return <View style={{ height: StyleSheet.hairlineWidth, backgroundColor: c.border, marginVertical: space.sm }} />;
}

export function Segmented<T extends string>({ value, options, onChange }: {
  value: T; options: { value: T; label: string }[]; onChange: (v: T) => void;
}) {
  const c = useColors();
  return (
    <View style={[styles.seg, { backgroundColor: c.surfaceAlt, borderColor: c.border }]}>
      {options.map((o) => {
        const on = o.value === value;
        return (
          <Pressable
            key={o.value}
            onPress={() => {
              tap();
              onChange(o.value);
            }}
            style={[styles.segItem, on && { backgroundColor: c.surface, borderColor: c.border }]}>
            <Text style={[{ color: on ? c.primary : c.textMuted, fontSize: 14.5, textAlign: 'center' }, fontStyle(on ? '700' : '400')]}>{o.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

export function Field({ label, value, onChangeText, placeholder, numeric, hint }: {
  label: string; value: string; onChangeText: (s: string) => void; placeholder?: string; numeric?: boolean; hint?: string;
}) {
  const c = useColors();
  return (
    <View style={{ marginBottom: space.md }}>
      <Txt size={14} muted style={{ marginBottom: 4 }}>{label}</Txt>
      <TextInput
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={c.textMuted}
        keyboardType={numeric ? 'numeric' : 'default'}
        style={[styles.input, { color: c.text, borderColor: c.border, backgroundColor: c.surface }, fontStyle('400'), Platform.OS === 'web' && { outlineWidth: 0 }]}
      />
      {hint ? <Txt size={12} muted style={{ marginTop: 3 }}>{hint}</Txt> : null}
    </View>
  );
}

export function ListItem({ title, subtitle, icon, onPress, right }: {
  title: string; subtitle?: string; icon?: IconName; onPress?: () => void; right?: ReactNode;
}) {
  const c = useColors();
  return (
    <Pressable onPress={onPress} style={({ pressed }) => [styles.li, { borderColor: c.border, opacity: pressed ? 0.75 : 1 }]}>
      {icon ? (
        <View style={[styles.liIcon, { backgroundColor: c.mint }]}>
          <Ionicons name={icon} size={18} color={c.primary} />
        </View>
      ) : null}
      <View style={{ flex: 1 }}>
        <Txt bold>{title}</Txt>
        {subtitle ? <Txt size={13} muted>{subtitle}</Txt> : null}
      </View>
      {right ?? (onPress ? <Ionicons name="chevron-forward" size={18} color={c.textMuted} /> : null)}
    </Pressable>
  );
}

export function Loading({ label }: { label?: string }) {
  return (
    <View style={{ padding: space.xl, alignItems: 'center', gap: space.sm }}>
      <PatternLoader size={40} />
      {label ? <Txt muted>{label}</Txt> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  screenPad: { padding: space.lg, paddingBottom: 48, alignItems: 'center' },
  maxW: { width: '100%', maxWidth: 860 },
  box: { borderRadius: radius.lg, borderWidth: StyleSheet.hairlineWidth, padding: space.lg, marginBottom: space.md },
  btn: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, paddingVertical: 12, paddingHorizontal: 18,
    borderRadius: radius.md, borderWidth: 1,
  },
  btnSmall: { paddingVertical: 7, paddingHorizontal: 12, borderRadius: radius.sm },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: 8, paddingHorizontal: 12, borderRadius: radius.pill, borderWidth: 1 },
  badge: { borderWidth: 1, borderRadius: radius.pill, paddingHorizontal: 8, paddingVertical: 2, alignSelf: 'flex-start' },
  seg: { flexDirection: 'row', borderRadius: radius.md, borderWidth: StyleSheet.hairlineWidth, padding: 3 },
  segItem: { flex: 1, paddingVertical: 8, paddingHorizontal: 6, borderRadius: radius.sm, borderWidth: StyleSheet.hairlineWidth, borderColor: 'transparent' },
  input: { borderWidth: 1, borderRadius: radius.md, paddingHorizontal: 12, paddingVertical: 10, fontSize: 16 },
  li: { flexDirection: 'row', alignItems: 'center', gap: space.md, paddingVertical: space.md, borderBottomWidth: StyleSheet.hairlineWidth },
  liIcon: { width: 34, height: 34, borderRadius: 10, alignItems: 'center', justifyContent: 'center' },
});
