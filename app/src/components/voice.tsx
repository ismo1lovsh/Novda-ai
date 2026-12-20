import { useQuery } from '@tanstack/react-query';
import {
  RecordingPresets, createAudioPlayer, requestRecordingPermissionsAsync, setAudioModeAsync, useAudioRecorder,
  useAudioRecorderState, type AudioPlayer,
} from 'expo-audio';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ActivityIndicator, Alert, Platform, Pressable, StyleSheet } from 'react-native';

import { api } from '@/lib/api';
import { fetchSpeech, uploadRecording } from '@/lib/audio-io';
import { impact } from '@/lib/haptics';
import { useColors } from '@/lib/use-colors';

import { Icon } from './ui';

export function useVoiceStatus() {
  return useQuery({ queryKey: ['voice'], queryFn: api.voiceStatus, staleTime: 60_000 });
}

/** VoiceLab qabul qiladigan formatlar: mp3, wav, ogg, m4a. Brauzer odatda webm yozadi — mos formatni tanlaymiz. */
function webMime(): string {
  const MR = typeof window !== 'undefined' ? (window as unknown as { MediaRecorder?: { isTypeSupported?: (t: string) => boolean } }).MediaRecorder : undefined;
  for (const m of ['audio/mp4', 'audio/ogg;codecs=opus', 'audio/ogg', 'audio/wav']) {
    if (MR?.isTypeSupported?.(m)) return m;
  }
  return 'audio/webm';
}

const RECORDING = Platform.OS === 'web'
  ? { ...RecordingPresets.HIGH_QUALITY, web: { mimeType: webMime(), bitsPerSecond: 128000 } }
  : RecordingPresets.HIGH_QUALITY;

function notify(msg: string) {
  if (Platform.OS === 'web') window.alert(msg);
  else Alert.alert('Novda AI', msg);
}

/** Mikrofon tugmasi: bosib gapiring, yana bosing — matn savol sifatida yuboriladi. */
export function VoiceButton({ onText, disabled }: { onText: (text: string) => void; disabled?: boolean }) {
  const { t, i18n } = useTranslation();
  const c = useColors();
  const status = useVoiceStatus();
  const recorder = useAudioRecorder(RECORDING);
  const rs = useAudioRecorderState(recorder);
  const [busy, setBusy] = useState(false);
  const available = !!status.data?.available;

  const toggle = async () => {
    if (!available) {
      notify(`${t('chat.voiceOff')}${status.data?.reason ? `: ${status.data.reason}` : ''}`);
      return;
    }
    impact();
    try {
      if (rs.isRecording) {
        await recorder.stop();
        const uri = recorder.uri;
        if (!uri) return;
        setBusy(true);
        const text = await uploadRecording(uri, i18n.language);
        onText(text);
      } else {
        const perm = await requestRecordingPermissionsAsync();
        if (!perm.granted) return;
        await setAudioModeAsync({ playsInSilentMode: true, allowsRecording: true });
        await recorder.prepareToRecordAsync();
        recorder.record();
      }
    } catch (e) {
      notify(String((e as Error).message || e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Pressable
      onPress={toggle}
      disabled={disabled || busy}
      accessibilityLabel={rs.isRecording ? t('chat.recording') : t('chat.record')}
      style={[styles.btn, { borderColor: rs.isRecording ? c.danger : c.border, backgroundColor: rs.isRecording ? c.danger : 'transparent', opacity: available ? 1 : 0.55 }]}>
      {busy ? <ActivityIndicator size="small" color={c.primary} /> : (
        <Icon name={available ? (rs.isRecording ? 'stop' : 'mic-outline') : 'mic-off-outline'} size={20}
          color={rs.isRecording ? '#fff' : c.primary} />
      )}
    </Pressable>
  );
}

/** Javobni ovoz bilan o'qish (TTS). VoiceLab ulanmagan bo'lsa available=false. */
export function useSpeaker() {
  const { i18n } = useTranslation();
  const status = useVoiceStatus();
  const player = useRef<AudioPlayer | null>(null);
  useEffect(() => () => player.current?.release(), []);
  const speak = useCallback(async (text: string) => {
    if (!status.data?.available || !text) return;
    try {
      const plain = text.replace(/\*\*/g, '').slice(0, 1200);
      const uri = await fetchSpeech(plain, i18n.language);
      player.current?.release();
      player.current = createAudioPlayer(uri);
      player.current.play();
    } catch {
      // ovoz ishlamasa — matn baribir ko'rinadi
    }
  }, [status.data?.available, i18n.language]);
  return { available: !!status.data?.available, speak };
}

const styles = StyleSheet.create({
  btn: { width: 44, height: 44, borderRadius: 22, borderWidth: 1, alignItems: 'center', justifyContent: 'center' },
});
