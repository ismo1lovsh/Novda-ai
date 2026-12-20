/**
 * Kirish: OneID (id.egov.uz) orqali. Kalitlar serverda sozlanmagan bo'lsa — "Demo OneID" rejimi:
 * aniq "DEMO" belgisi va to'qima test foydalanuvchi (haqiqiy shaxs emas).
 *
 * Haqiqiy oqim: ilova serverdan OneID havolasini oladi -> OneID sahifasi -> server kodni almashtiradi ->
 * ilovaga faqat bir martalik chipta qaytadi -> ilova chiptani foydalanuvchi ma'lumotiga almashtiradi.
 */
import { useQuery } from '@tanstack/react-query';
import * as Linking from 'expo-linking';
import { useLocalSearchParams, useRouter } from 'expo-router';
import * as WebBrowser from 'expo-web-browser';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Platform, ScrollView, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { Logo } from '@/components/logo';
import { GirihBackground, IkatBorder, IslimiCorner, PatternLoader } from '@/components/patterns';
import { Badge, Btn, Icon, Row, Txt } from '@/components/ui';
import { api, type OneIdUser } from '@/lib/api';
import { useApp } from '@/lib/store';
import { cardShadow, radius, space } from '@/lib/theme';
import { useColors } from '@/lib/use-colors';

export default function Login() {
  const { t } = useTranslation();
  const c = useColors();
  const router = useRouter();
  const params = useLocalSearchParams<{ ticket?: string; error?: string }>();
  const { signIn, continueAsGuest } = useApp();
  const status = useQuery({ queryKey: ['auth-status'], queryFn: api.authStatus, retry: 1 });
  const demo = status.data ? status.data.mode === 'demo' : true;
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(params.error ?? null);
  const [consent, setConsent] = useState(false);
  const handled = useRef<string | null>(null);

  const finish = useCallback(async (ticket: string) => {
    setBusy(true);
    setErr(null);
    try {
      const { user } = await api.authRedeem(ticket);
      await signIn(toUser(user));
      router.replace('/');
    } catch {
      setErr('ticket');
    } finally {
      setBusy(false);
    }
  }, [signIn, router]);

  // web: OneID'dan qaytgandan keyin ?ticket=...
  useEffect(() => {
    if (params.ticket && handled.current !== params.ticket) {
      handled.current = params.ticket;
      finish(params.ticket);
    }
  }, [params.ticket, finish]);

  const startOneId = async () => {
    setErr(null);
    if (demo) {
      setConsent(true);
      return;
    }
    setBusy(true);
    try {
      if (Platform.OS === 'web') {
        const back = `${window.location.origin}/login`;
        const r = await api.authStart(back);
        if (!r.url) throw new Error(r.error ?? 'start');
        window.location.href = r.url;
        return;
      }
      const back = Linking.createURL('login');
      const r = await api.authStart(back);
      if (!r.url) throw new Error(r.error ?? 'start');
      const res = await WebBrowser.openAuthSessionAsync(r.url, back);
      if (res.type === 'success') {
        const q = Linking.parse(res.url).queryParams ?? {};
        if (typeof q.ticket === 'string') await finish(q.ticket);
        else setErr(typeof q.error === 'string' ? q.error : 'cancel');
      }
    } catch (e) {
      setErr((e as Error).message || 'network');
    } finally {
      setBusy(false);
    }
  };

  const allowDemo = async () => {
    setBusy(true);
    try {
      const { ticket } = await api.authDemo();
      await finish(ticket);
    } catch {
      setErr('network');
      setBusy(false);
    }
  };

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: c.bg }}>
      <GirihBackground opacity={0.07} />
      <ScrollView contentContainerStyle={styles.wrap}>
        <View style={[styles.card, { backgroundColor: c.surface, borderColor: c.border }, cardShadow(c) as object]}>
          <IslimiCorner corner="tl" size={40} color={c.accent} opacity={0.5} />
          <IslimiCorner corner="tr" size={40} color={c.accent} opacity={0.5} />
          <View style={{ alignItems: 'center', gap: 6, paddingTop: space.md }}>
            <Logo size={84} />
            <Txt bold size={26} style={{ color: c.lapis, fontWeight: '700', marginTop: 4 }}>Novda AI</Txt>
            <Txt size={15} muted style={{ textAlign: 'center' }}>{t('app.tagline')}</Txt>
          </View>
          <IkatBorder height={6} style={{ marginVertical: space.lg, borderRadius: 3 }} />

          <Txt bold size={19} style={{ textAlign: 'center' }}>{t('login.title')}</Txt>
          <Txt size={14.5} muted style={{ textAlign: 'center', marginTop: 4, marginBottom: space.lg }}>{t('login.subtitle')}</Txt>

          {demo ? (
            <View style={[styles.demo, { backgroundColor: c.surfaceAlt, borderColor: c.terracotta }]}>
              <Row gap={8}>
                <Badge label={t('login.demo')} color={c.terracotta} />
                <Txt bold size={14.5} style={{ color: c.terracotta }}>{t('login.demoMode')}</Txt>
              </Row>
              <Txt size={13.5} style={{ marginTop: 6 }}>{t('login.demoText')}</Txt>
            </View>
          ) : null}

          {!consent ? (
            <Btn icon="finger-print" title={t('login.oneid')} onPress={startOneId} loading={busy && !consent}
              style={{ backgroundColor: c.lapis, borderColor: c.lapis, paddingVertical: 15 }} />
          ) : (
            <View style={[styles.consent, { borderColor: c.lapis, backgroundColor: c.bg }]}>
              <Row gap={8} style={{ marginBottom: 6 }}>
                <Icon name="shield-checkmark" size={20} color={c.lapis} />
                <Txt bold size={15.5} style={{ color: c.lapis, flex: 1 }}>{t('login.consentTitle')}</Txt>
                <Badge label={t('login.demo')} color={c.terracotta} />
              </Row>
              <Txt size={14}>{t('login.consentFields')}</Txt>
              <Row gap={8} style={[styles.testUser, { backgroundColor: c.surface, borderColor: c.border }]}>
                <Icon name="person-circle-outline" size={30} color={c.textMuted} />
                <View style={{ flex: 1 }}>
                  <Txt bold size={14.5}>{t('login.testUser')}</Txt>
                  <Txt size={13} muted>Demo Foydalanuvchi · 3***********00</Txt>
                </View>
              </Row>
              <Row gap={8} wrap style={{ marginTop: space.sm }}>
                <Btn icon="checkmark" title={t('login.allow')} onPress={allowDemo} loading={busy}
                  style={{ backgroundColor: c.lapis, borderColor: c.lapis, flexGrow: 1 }} />
                <Btn kind="ghost" title={t('login.cancel')} onPress={() => setConsent(false)} />
              </Row>
            </View>
          )}

          {busy && !consent ? (
            <Row gap={8} style={{ justifyContent: 'center', marginTop: space.md }}>
              <PatternLoader size={24} />
              <Txt size={13.5} muted>{t('login.redirecting')}</Txt>
            </Row>
          ) : null}
          {err ? <Txt size={13.5} style={{ color: c.danger, textAlign: 'center', marginTop: space.sm }}>{t('login.error', { code: err })}</Txt> : null}

          <Row gap={8} style={{ alignItems: 'flex-start', marginTop: space.lg }}>
            <Icon name="lock-closed-outline" size={16} color={c.primary} />
            <Txt size={12.5} muted style={{ flex: 1 }}>{t('login.privacy')}</Txt>
          </Row>
          <Btn kind="ghost" title={t('login.guest')} onPress={() => { continueAsGuest(); router.replace('/'); }}
            style={{ marginTop: space.md, borderColor: 'transparent' }} />
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

function toUser(u: OneIdUser) {
  return {
    user_id: u.user_id, first_name: u.first_name, last_name: u.last_name, middle_name: u.middle_name, full_name: u.full_name,
    birth_date: u.birth_date, birth_place: u.birth_place, gender: u.gender, citizenship: u.citizenship, nationality: u.nationality,
    address: u.address, phone: u.phone, email: u.email, tin: u.tin, user_type: u.user_type, pin_masked: u.pin_masked ?? null,
    pin: u.pin ?? null, source: u.source, demo: u.demo,
  };
}

const styles = StyleSheet.create({
  wrap: { flexGrow: 1, alignItems: 'center', justifyContent: 'center', padding: space.lg },
  card: { width: '100%', maxWidth: 480, borderRadius: radius.xl, borderWidth: StyleSheet.hairlineWidth, padding: space.xl, overflow: 'hidden' },
  demo: { borderWidth: 1, borderStyle: 'dashed', borderRadius: radius.md, padding: space.md, marginBottom: space.md },
  consent: { borderWidth: 1.5, borderRadius: radius.lg, padding: space.md },
  testUser: { borderWidth: StyleSheet.hairlineWidth, borderRadius: radius.md, padding: space.sm, marginTop: space.sm },
});
