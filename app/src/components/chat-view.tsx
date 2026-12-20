/**
 * Suhbat: xabarlar, kartochkalar (narx, qonun, joy + xarita, xarajat), kiritish paneli.
 * Har xabarga oxirgi 20 ta xabar (tarix), profilning biznes qismi va pasport qisqachasi qo'shib yuboriladi.
 * "shablon" belgisi faqat haqiqatan shablon ishlaganda (writer === 'template') ko'rsatiladi.
 */
import { useRouter } from 'expo-router';
import { useCallback, useEffect, useRef, useState, type ComponentRef } from 'react';
import { useTranslation } from 'react-i18next';
import { ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, TextInput, View } from 'react-native';
import Animated, { FadeInUp } from 'react-native-reanimated';

import { api, type ChatEvent, type HistoryItem, type NearCard } from '@/lib/api';
import { getDeviceLocation } from '@/lib/geo';
import { impact, success } from '@/lib/haptics';
import { isNearMe } from '@/lib/near';
import { applyPatch, passportForServer } from '@/lib/passport';
import { streamChat } from '@/lib/sse';
import { newId, useApp, type Message } from '@/lib/store';
import { radius, space } from '@/lib/theme';
import { useColors } from '@/lib/use-colors';
import { useCredits } from '@/lib/use-credits';

import { CardView } from './cards';
import { MessageText } from './message-text';
import { GirihBackground, PatternLoader } from './patterns';
import { usePassportProgress } from './passport-panel';
import { Seedling } from './seedling';
import { SourcesSheet } from './sources-panel';
import { Badge, Btn, Chip, fontStyle, Icon, Row, Txt } from './ui';
import { VoiceButton, useSpeaker } from './voice';

const HISTORY = 20;

function historyOf(messages: Message[]): HistoryItem[] {
  return messages
    .filter((m) => !m.pending && !m.error && !m.local && m.text.trim())
    .slice(-HISTORY)
    .map((m) => ({ role: m.role, text: m.text }));
}

export function ChatView() {
  const { t, i18n } = useTranslation();
  const c = useColors();
  const router = useRouter();
  const { deviceId, active, setMessages, updatePassport, pendingQuestion, consumeQuestion, profilePart, settings } = useApp();
  const { setCredits } = useCredits();
  const [input, setInput] = useState('');
  const [deep, setDeep] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sheet, setSheet] = useState<{ msgId: string; highlight?: string | null } | null>(null);
  const scrollRef = useRef<ComponentRef<typeof ScrollView>>(null);
  const abortRef = useRef<AbortController | null>(null);
  const { speak, available: canSpeak } = useSpeaker();
  const messages = active.messages;
  const convId = active.id;

  /**
   * «Mening yonimda»: qurilma joylashuvi -> 1 km ichidagi dorixonalar (baza qidiruvi, radar bilan).
   * AI chaqirilmaydi; koordinata faqat /api/nearby so'rovi tanasida ketadi va hech qayerda saqlanmaydi.
   */
  const runNear = useCallback(async (q: string) => {
    impact();
    setInput('');
    setBusy(true);
    const cid = convId;
    const uid = newId();
    const aid = newId();
    const now = Date.now();
    const card0: NearCard = { type: 'near', status: 'locating', at: now };
    setMessages(cid, (m) => [
      ...m,
      { id: uid, role: 'user', text: q, cards: [], sources: [], createdAt: now, local: true },
      { id: aid, role: 'assistant', text: '', cards: [card0], sources: [], createdAt: now + 1, local: true },
    ]);
    const setCard = (patch: Partial<NearCard>) => setMessages(cid, (all) => all.map((m) => (m.id === aid
      ? { ...m, cards: m.cards.map((cd) => (cd.type === 'near' ? { ...cd, ...patch } : cd)) } : m)));
    try {
      const g = await getDeviceLocation();
      if (!g.ok) {
        setCard({ status: g.reason });
        return;
      }
      const point: [number, number] = [Math.round(g.lat * 1e5) / 1e5, Math.round(g.lon * 1e5) / 1e5];
      setCard({ status: 'searching', point, at: Date.now() });
      try {
        setCard({ status: 'done', result: await api.nearby(point[0], point[1]) });
        success();
      } catch {
        setCard({ status: 'error' });
      }
    } finally {
      setBusy(false);
    }
  }, [convId, setMessages]);

  const send = useCallback(async (text: string, point?: [number, number] | null, viaVoice = false) => {
    const q = text.trim();
    if (!q || busy || !deviceId) return;
    if (!point && isNearMe(q)) {
      void runNear(q);
      return;
    }
    impact();
    setInput('');
    setBusy(true);
    const cid = convId;
    const history = historyOf(messages);
    const uid = newId();
    const aid = newId();
    const now = Date.now();
    setMessages(cid, (m) => [
      ...m,
      { id: uid, role: 'user', text: q, cards: [], sources: [], createdAt: now, point: point ?? null },
      { id: aid, role: 'assistant', text: '', cards: [], sources: [], pending: true, status: 'tool', createdAt: now + 1 },
    ]);
    const update = (fn: (m: Message) => Message) => setMessages(cid, (all) => all.map((m) => (m.id === aid ? fn(m) : m)));
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    let finalText = '';
    const onEvent = (e: ChatEvent) => {
      switch (e.type) {
        case 'meta':
          update((m) => ({ ...m, meta: e, writer: e.mode === 'template' ? 'template' : m.writer }));
          break;
        case 'mode':
          if (e.mode === 'template') update((m) => ({ ...m, writer: 'template' }));
          break;
        case 'status':
          update((m) => ({ ...m, status: e.stage }));
          break;
        case 'card':
          update((m) => ({ ...m, cards: [...m.cards, e.card] }));
          break;
        case 'project':
          updatePassport(cid, (p) => applyPatch(p, e.patch));
          break;
        case 'delta':
          finalText += e.text;
          update((m) => ({ ...m, text: m.text + e.text, status: null }));
          break;
        case 'reset':
          finalText = '';
          update((m) => ({ ...m, text: '', status: 'rewrite' }));
          break;
        case 'sources':
          update((m) => ({ ...m, sources: e.sources }));
          break;
        case 'done':
          update((m) => ({ ...m, pending: false, status: null, writer: e.writer }));
          if (e.credits) setCredits(e.credits);
          success();
          break;
        case 'error':
          update((m) => ({ ...m, pending: false, status: null, error: { code: e.code, needed: e.needed, balance: e.balance, message: e.message } }));
          break;
      }
    };
    try {
      await streamChat(
        {
          message: q, lang: i18n.language, device_id: deviceId, profile: profilePart(), history,
          passport: passportForServer(active.passport), point: point ?? null, deep, voice: viaVoice,
        },
        onEvent,
        ctrl.signal,
      );
      if ((viaVoice || settings.voice) && finalText) speak(finalText);
    } catch {
      update((m) => (m.pending ? { ...m, pending: false, status: null, error: { code: 'network' } } : m));
    } finally {
      update((m) => (m.pending ? { ...m, pending: false, status: null } : m));
      setBusy(false);
      abortRef.current = null;
    }
  }, [busy, deviceId, convId, messages, setMessages, updatePassport, i18n.language, profilePart, active.passport, deep, setCredits,
    settings.voice, speak, runNear]);

  // pasport paneli / xarita / kartochkalardan kelgan savol
  useEffect(() => {
    if (!pendingQuestion || !deviceId || busy) return;
    const { text, point } = pendingQuestion;
    const id = setTimeout(() => {
      consumeQuestion();
      send(text, point);
    }, 0);
    return () => clearTimeout(id);
  }, [pendingQuestion, deviceId, busy, consumeQuestion, send]);

  useEffect(() => {
    const id = setTimeout(() => scrollRef.current?.scrollToEnd({ animated: true }), 60);
    return () => clearTimeout(id);
  }, [messages]);

  // suhbat almashsa — eski oqim to'xtatiladi
  useEffect(() => () => abortRef.current?.abort(), [convId]);

  const sheetMsg = sheet ? messages.find((m) => m.id === sheet.msgId) : null;

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined} keyboardVerticalOffset={0}>
      <View style={{ flex: 1 }}>
        {!messages.length ? <GirihBackground opacity={0.06} /> : null}
        <ScrollView ref={scrollRef} contentContainerStyle={styles.list} keyboardShouldPersistTaps="handled">
          <View style={styles.maxW}>
            {!messages.length ? <EmptyState onStart={() => send(t('start.beginMsg'))} /> : null}
            {messages.map((m) => (
              <Bubble key={m.id} m={m} onSources={(h) => setSheet({ msgId: m.id, highlight: h })} onTariffs={() => router.push('/tariffs')}
                onRetry={() => {
                  const idx = messages.findIndex((x) => x.id === m.id);
                  const prev = messages[idx - 1];
                  if (prev?.role === 'user') send(prev.text, prev.point);
                }}
                onListen={canSpeak ? () => speak(m.text) : undefined}
              />
            ))}
          </View>
        </ScrollView>
        <View style={[styles.inputBar, { borderColor: c.border, backgroundColor: c.surface }]}>
          <View style={[styles.maxW, { gap: 6 }]}>
            <Row gap={6}>
              <Pressable onPress={() => setDeep(!deep)} style={[styles.deep, { borderColor: deep ? c.primary : c.border, backgroundColor: deep ? c.mint : 'transparent' }]}>
                <Icon name={deep ? 'layers' : 'layers-outline'} size={15} color={deep ? c.primary : c.textMuted} />
                <Txt size={13} style={{ color: deep ? c.primary : c.textMuted }}>{t('chat.deep')}</Txt>
              </Pressable>
              {deep ? <Txt size={12.5} muted>{t('chat.deepHint')}</Txt> : null}
            </Row>
            <Row gap={8} style={{ alignItems: 'flex-end' }}>
              <TextInput
                value={input}
                onChangeText={setInput}
                placeholder={t('chat.placeholder')}
                placeholderTextColor={c.textMuted}
                multiline
                maxLength={2000}
                onKeyPress={(e) => {
                  const ne = e.nativeEvent as unknown as { key: string; shiftKey?: boolean };
                  if (Platform.OS === 'web' && ne.key === 'Enter' && !ne.shiftKey) {
                    (e as unknown as { preventDefault: () => void }).preventDefault();
                    send(input);
                  }
                }}
                style={[styles.input, { color: c.text, borderColor: c.border, backgroundColor: c.bg }, fontStyle('400'),
                  Platform.OS === 'web' && styles.noOutline]}
              />
              <VoiceButton disabled={busy} onText={(txt) => send(txt, null, true)} />
              <Pressable
                onPress={() => send(input)}
                disabled={busy || !input.trim()}
                accessibilityLabel={t('common.send')}
                style={[styles.send, { backgroundColor: input.trim() && !busy ? c.primary : c.border }]}>
                {busy ? <ActivityIndicator color={c.primaryText} size="small" /> : <Icon name="arrow-up" size={21} color={c.primaryText} />}
              </Pressable>
            </Row>
          </View>
        </View>
      </View>
      <SourcesSheet visible={!!sheet} onClose={() => setSheet(null)} sources={sheetMsg?.sources ?? []} highlight={sheet?.highlight} />
    </KeyboardAvoidingView>
  );
}

function EmptyState({ onStart }: { onStart: () => void }) {
  const { t } = useTranslation();
  const c = useColors();
  const { user, active, ask } = useApp();
  const { arr } = usePassportProgress(active.passport);
  const keys = ['q1', 'q3', 'q6', 'q5', 'q2', 'q4'] as const;
  return (
    <View style={styles.empty}>
      <Seedling filled={arr} size={120} />
      <Txt bold size={28} style={{ color: c.lapis, fontWeight: '700', textAlign: 'center', marginTop: space.sm, lineHeight: 36 }}>
        {user?.first_name ? t('start.helloName', { name: user.first_name }) : t('start.hello')}
      </Txt>
      <Txt size={16.5} muted style={{ textAlign: 'center', marginTop: space.sm, maxWidth: 560 }}>{t('start.intro')}</Txt>
      <Btn icon="leaf" title={t('start.begin')} onPress={onStart} style={{ marginTop: space.lg, paddingHorizontal: 26, paddingVertical: 14 }} />
      <Txt size={14} muted style={{ marginTop: space.lg, marginBottom: space.sm }}>{t('start.or')}</Txt>
      <Row wrap style={{ justifyContent: 'center', maxWidth: 640 }}>
        {keys.map((k) => <Chip key={k} label={t(`home.q.${k}`)} onPress={() => ask(t(`home.q.${k}`))} />)}
      </Row>
    </View>
  );
}

function Bubble({ m, onSources, onTariffs, onRetry, onListen }: {
  m: Message; onSources: (highlight?: string | null) => void; onTariffs: () => void; onRetry: () => void; onListen?: () => void;
}) {
  const { t } = useTranslation();
  const c = useColors();
  if (m.role === 'user') {
    return (
      <Animated.View entering={FadeInUp.duration(220)} style={[styles.user, { backgroundColor: c.userBubble }]}>
        <Txt style={{ color: c.userText }} selectable>{m.text}</Txt>
        {m.point ? <Txt size={12.5} style={{ color: c.userText, opacity: 0.85 }}>{t('chat.pointAt', { lat: m.point[0].toFixed(5), lon: m.point[1].toFixed(5) })}</Txt> : null}
      </Animated.View>
    );
  }
  const status = m.pending
    ? m.status === 'rewrite' ? t('chat.rewrite') : m.status ? t(`status.${m.status}`, { defaultValue: t('status.tool') }) : !m.text ? t('chat.writing') : null
    : null;
  const template = m.writer === 'template';
  return (
    <Animated.View entering={FadeInUp.duration(220)} style={[styles.bot, { backgroundColor: c.surface, borderColor: c.border }]}>
      {m.error ? (
        m.error.code === 'no_credits' ? (
          <View style={{ gap: 8 }}>
            <Txt>{t('chat.noCredits', { needed: m.error.needed, balance: m.error.balance })}</Txt>
            <Btn small title={t('chat.toTariffs')} icon="leaf" onPress={onTariffs} style={{ alignSelf: 'flex-start' }} />
          </View>
        ) : (
          <View style={{ gap: 8 }}>
            <Txt style={{ color: c.danger }}>{t('common.offline')}</Txt>
            <Btn small kind="ghost" title={t('common.retry')} icon="refresh" onPress={onRetry} style={{ alignSelf: 'flex-start' }} />
          </View>
        )
      ) : null}
      {m.text ? <MessageText text={m.text} /> : null}
      {status ? (
        <Row gap={10} style={{ marginTop: m.text ? 8 : 0 }}>
          <PatternLoader size={26} />
          <Txt size={14} muted>{status}</Txt>
        </Row>
      ) : null}
      {m.cards.filter((card) => !(card.type === 'notice' && card.kind === 'no_ai')).map((card, i) => (
        <CardView key={i} card={card} sources={m.sources} onSource={(id) => onSources(id)} />
      ))}
      {!m.pending && !m.error ? (
        <Row style={{ marginTop: space.sm, justifyContent: 'space-between' }} wrap>
          {m.sources.length ? (
            <Pressable onPress={() => onSources(null)} style={[styles.srcBtn, { backgroundColor: c.mint }]}>
              <Icon name="document-text-outline" size={15} color={c.primary} />
              <Txt size={13} bold style={{ color: c.primary }}>{t('chat.sourcesBtn', { n: m.sources.length })}</Txt>
            </Pressable>
          ) : <View />}
          <Row gap={10}>
            {onListen && m.text ? (
              <Pressable onPress={onListen} hitSlop={8} accessibilityLabel={t('chat.listen')}>
                <Icon name="volume-high-outline" size={19} color={c.primary} />
              </Pressable>
            ) : null}
            {template ? <Badge label={t('chat.writerTemplate')} color={c.terracotta} /> : null}
          </Row>
        </Row>
      ) : null}
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  list: { padding: space.lg, paddingBottom: space.xl, alignItems: 'center', flexGrow: 1 },
  maxW: { width: '100%', maxWidth: 860 },
  empty: { alignItems: 'center', paddingVertical: space.xl },
  user: { alignSelf: 'flex-end', maxWidth: '85%', borderRadius: radius.lg, borderBottomRightRadius: 6, paddingVertical: 10, paddingHorizontal: 14, marginVertical: 6 },
  bot: { alignSelf: 'stretch', borderRadius: radius.lg, borderTopLeftRadius: 6, borderWidth: StyleSheet.hairlineWidth, padding: space.md, marginVertical: 6 },
  inputBar: { borderTopWidth: StyleSheet.hairlineWidth, paddingHorizontal: space.md, paddingVertical: 8, alignItems: 'center' },
  input: { flex: 1, minHeight: 46, maxHeight: 140, borderWidth: 1, borderRadius: radius.lg, paddingHorizontal: 14, paddingTop: 11, paddingBottom: 11, fontSize: 16 },
  noOutline: { outlineWidth: 0 },
  send: { width: 46, height: 46, borderRadius: 23, alignItems: 'center', justifyContent: 'center' },
  deep: { flexDirection: 'row', alignItems: 'center', gap: 4, borderWidth: 1, borderRadius: radius.pill, paddingHorizontal: 10, paddingVertical: 4 },
  srcBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingHorizontal: 10, paddingVertical: 5, borderRadius: radius.pill },
});
