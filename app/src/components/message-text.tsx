import { Text, View } from 'react-native';

import { useColors } from '@/lib/use-colors';

import { fontStyle } from './ui';

/** Oddiy belgilash: **qalin**, «iqtibos», "1." va "-" ro'yxatlari. */
export function MessageText({ text, color, size = 16 }: { text: string; color?: string; size?: number }) {
  const c = useColors();
  const col = color ?? c.text;
  const lines = text.split('\n');
  return (
    <View style={{ gap: 4 }}>
      {lines.map((line, i) => {
        if (!line.trim()) return <View key={i} style={{ height: 4 }} />;
        const list = /^(\s*)(\d+[.)]|[-•*])\s+(.*)$/.exec(line);
        const body = list ? list[3] : line;
        return (
          <View key={i} style={{ flexDirection: 'row', gap: 6 }}>
            {list ? (
              <Text style={[{ color: c.primary, fontSize: size, lineHeight: size * 1.5 }, fontStyle('700')]}>
                {/\d/.test(list[2]) ? list[2] : '•'}
              </Text>
            ) : null}
            <Text selectable style={[{ color: col, fontSize: size, lineHeight: size * 1.5, flex: 1 }, fontStyle('400')]}>
              {renderInline(body, col)}
            </Text>
          </View>
        );
      })}
    </View>
  );
}

function renderInline(s: string, col: string) {
  const parts = s.split(/(\*\*[^*]+\*\*|«[^»]{1,1200}»)/g);
  return parts.map((p, i) => {
    if (p.startsWith('**') && p.endsWith('**')) return <Text key={i} style={[{ color: col }, fontStyle('700')]}>{p.slice(2, -2)}</Text>;
    if (p.startsWith('«')) return <Text key={i} style={{ fontStyle: 'italic', color: col }}>{p}</Text>;
    return <Text key={i}>{p}</Text>;
  });
}
