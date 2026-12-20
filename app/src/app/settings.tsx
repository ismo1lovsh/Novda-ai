import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Switch, View } from 'react-native';

import { useVoiceStatus } from '@/components/voice';
import { Box, Btn, H, Row, Screen, Segmented, Txt } from '@/components/ui';
import { api, apiBase } from '@/lib/api';
import type { Lang } from '@/lib/i18n';
import { useApp } from '@/lib/store';
import type { ThemeMode } from '@/lib/theme';
import { space } from '@/lib/theme';
import { useColors } from '@/lib/use-colors';

export default function Settings() {
  const { t } = useTranslation();
  const c = useColors();
  const { settings, setSettings, clearConversations } = useApp();
  const health = useQuery({ queryKey: ['health'], queryFn: api.health });
  const voice = useVoiceStatus();
  const [cleared, setCleared] = useState(false);

  return (
    <Screen edges={['left', 'right', 'bottom']}>
      <Box>
        <H size={16}>{t('settings.lang')}</H>
        <Segmented<Lang> value={settings.lang} onChange={(v) => setSettings({ lang: v })}
          options={[{ value: 'uz', label: "O'zbekcha" }, { value: 'ru', label: 'Русский' }]} />
      </Box>
      <Box>
        <H size={16}>{t('settings.theme')}</H>
        <Segmented<ThemeMode> value={settings.theme} onChange={(v) => setSettings({ theme: v })}
          options={[{ value: 'light', label: t('settings.light') }, { value: 'dark', label: t('settings.dark') }, { value: 'auto', label: t('settings.auto') }]} />
      </Box>
      <Box>
        <Row style={{ justifyContent: 'space-between' }}>
          <View style={{ flex: 1 }}>
            <Txt bold>{t('settings.voice')}</Txt>
            <Txt size={12.5} muted>{t('settings.voiceHint')}</Txt>
            {!voice.data?.available ? <Txt size={12} style={{ color: c.warn }}>{t('chat.voiceOff')}{voice.data?.reason ? `: ${voice.data.reason}` : ''}</Txt> : null}
          </View>
          <Switch value={settings.voice} onValueChange={(v) => setSettings({ voice: v })} disabled={!voice.data?.available}
            trackColor={{ true: c.primary, false: c.border }} />
        </Row>
      </Box>
      <Box>
        <Btn kind="ghost" icon="trash-outline" title={cleared ? t('settings.cleared') : t('settings.clear')}
          onPress={() => { clearConversations(); setCleared(true); }} />
        <Txt size={12.5} muted style={{ marginTop: 6 }}>{t('settings.clearHint')}</Txt>
      </Box>
      <Box>
        <H size={16}>{t('settings.server')}</H>
        <Txt size={13} muted>{apiBase()}</Txt>
        {health.data ? (
          <View style={{ marginTop: space.sm, gap: 2 }}>
            <Txt size={13.5}>{t('settings.model')}: {health.data.model}</Txt>
            <Txt size={13.5} style={{ color: health.data.llm_active ?? health.data.llm ? c.primary : c.warn }}>{(health.data.llm_active ?? health.data.llm) ? t('settings.llmOn') : t('settings.llmOff')}</Txt>
            {health.data.auth ? <Txt size={13.5}>OneID: {health.data.auth === 'demo' ? t('login.demoMode') : 'OneID'}</Txt> : null}
            <Txt size={13.5}>{t('settings.dataMode')}: {health.data.data_mode}</Txt>
          </View>
        ) : health.isError ? <Txt style={{ color: c.danger }}>{t('common.offline')}</Txt> : null}
      </Box>
      <Txt size={12} muted style={{ textAlign: 'center' }}>Novda AI · Open Data Challenge 2026 · © OpenStreetMap contributors</Txt>
    </Screen>
  );
}
