import { View } from 'react-native';
import Svg, { G, Line, Rect, Text as SvgText } from 'react-native-svg';

import { fmtNum } from '@/lib/format';
import { useColors } from '@/lib/use-colors';

export type Bar = { label: string; value: number | null | undefined; highlight?: boolean };

/** Gorizontal ustunli diagramma (10 ming aholiga dorixonalar) + o'rtacha chiziq. */
export function BarChart({ bars, reference, referenceLabel, width = 320 }: {
  bars: Bar[]; reference?: number | null; referenceLabel?: string; width?: number;
}) {
  const c = useColors();
  const rowH = 26;
  const labelW = 118;
  const valueW = 44;
  const plotW = Math.max(80, width - labelW - valueW - 8);
  const vals = bars.map((b) => b.value ?? 0).concat(reference ? [reference] : []);
  const max = Math.max(0.01, ...vals) * 1.08;
  const h = bars.length * rowH + (reference ? 22 : 6);
  const x = (v: number) => labelW + (v / max) * plotW;
  return (
    <View>
      <Svg width={width} height={h}>
        {bars.map((b, i) => {
          const y = i * rowH + 4;
          const v = b.value ?? 0;
          return (
            <G key={`b${i}`}>
              <SvgText x={labelW - 6} y={y + 14} fontSize={12} fill={b.highlight ? c.text : c.textMuted}
                fontWeight={b.highlight ? '700' : '400'} textAnchor="end">
                {b.label.length > 17 ? b.label.slice(0, 16) + '…' : b.label}
              </SvgText>
              <Rect x={labelW} y={y + 2} width={Math.max(2, x(v) - labelW)} height={rowH - 10} rx={4}
                fill={b.highlight ? c.primary : c.accent} opacity={b.highlight ? 1 : 0.55} />
              <SvgText x={x(v) + 5} y={y + 14} fontSize={12} fill={c.text}>{fmtNum(b.value, 2)}</SvgText>
            </G>
          );
        })}
        {reference ? (
          <G>
            <Line x1={x(reference)} x2={x(reference)} y1={0} y2={bars.length * rowH + 2} stroke={c.warn} strokeWidth={1.5} strokeDasharray="4 3" />
            <SvgText x={Math.min(x(reference), width - 4)} y={bars.length * rowH + 16} fontSize={11} fill={c.warn}
              textAnchor={x(reference) > width - 90 ? 'end' : 'middle'}>
              {(referenceLabel ?? '') + ' ' + fmtNum(reference, 2)}
            </SvgText>
          </G>
        ) : null}
      </Svg>
    </View>
  );
}
