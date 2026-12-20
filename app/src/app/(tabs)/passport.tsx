/** "Mening dorixonam" — joriy suhbatning dorixona pasporti (to'liq ekran). */
import { ScrollView, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { AppHeader } from '@/components/header';
import { PassportPanel } from '@/components/passport-panel';
import { space } from '@/lib/theme';
import { useColors } from '@/lib/use-colors';

export default function PassportScreen() {
  const c = useColors();
  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: c.bg }}>
      <AppHeader compact />
      <ScrollView contentContainerStyle={styles.pad} keyboardShouldPersistTaps="handled">
        <View style={styles.maxW}>
          <PassportPanel />
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  pad: { padding: space.md, paddingBottom: 48, alignItems: 'center' },
  maxW: { width: '100%', maxWidth: 720 },
});
