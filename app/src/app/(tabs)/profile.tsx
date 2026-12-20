/**
 * Profil: OneID'dan kelgan shaxsiy ma'lumot (JShShIR faqat niqoblangan) va qo'lda kiritiladigan biznes ma'lumotlari
 * (viloyat, tuman, bosqich, byudjet). Chiqish — qurilmadagi barcha shaxsiy ma'lumotni o'chiradi.
 */
import { useQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Alert, Platform, ScrollView, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { AppHeader } from '@/components/header';
import { Badge, Box, Btn, Chip, Field, H, Icon, ListItem, Row, Txt } from '@/components/ui';
import { api } from '@/lib/api';
import { parseNum } from '@/lib/format';
import { useApp, type Stage } from '@/lib/store';
import { space } from '@/lib/theme';
import { useColors } from '@/lib/use-colors';
import { useCredits } from '@/lib/use-credits';

const STAGES: Stage[] = ['idea', 'place', 'building', 'license', 'open'];

function Line({ label, value, icon }: { label: string; value?: string | null; icon?: Parameters<typeof Icon>[0]['name'] }) {
  const c = useColors();
  if (!value) return null;
  return (
    <Row style={[styles.line, { borderColor: c.border }]} gap={10}>
      {icon ? <Icon name={icon} size={17} color={c.primary} /> : null}
      <Txt size={14} muted style={{ width: 120 }}>{label}</Txt>
      <Txt size={15} style={{ flex: 1 }} selectable={label !== 'pin'}>{value}</Txt>
    </Row>
  );
}

export default function ProfileScreen() {
  const { t } = useTranslation();
  const c = useColors();
  const router = useRouter();
  const { profile, setProfile, user, guest, logout } = useApp();
  const { credits } = useCredits();
  const regions = useQuery({ queryKey: ['regions'], queryFn: api.regions, staleTime: 3_600_000 });
  const [budget, setBudget] = useState(profile.budget ? String(profile.budget) : '');
  const districts = useMemo(
    () => regions.data?.regions.find((r) => r.region === profile.region)?.districts ?? [],
    [regions.data, profile.region],
  );

  const doLogout = async () => {
    await logout();
    api.authLogout().catch(() => {});
    router.replace('/login');
  };
  const askLogout = () => {
    if (Platform.OS === 'web') {
      if (typeof window !== 'undefined' && window.confirm(t('profile.logoutConfirm'))) doLogout();
      return;
    }
    Alert.alert(t('profile.logout'), t('profile.logoutConfirm'), [
      { text: t('common.cancel'), style: 'cancel' },
      { text: t('profile.logout'), style: 'destructive', onPress: doLogout },
    ]);
  };

  const fullName = user ? [user.last_name, user.first_name, user.middle_name].filter(Boolean).join(' ') || user.full_name : null;

  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: c.bg }}>
      <AppHeader compact />
      <ScrollView contentContainerStyle={styles.pad} keyboardShouldPersistTaps="handled">
        <View style={styles.maxW}>
          <H size={22}>{t('profile.title')}</H>

          {/* OneID ma'lumotlari */}
          <Box ornament>
            <Row style={{ justifyContent: 'space-between', marginBottom: space.sm }} wrap>
              <Row gap={8}>
                <Icon name="finger-print-outline" size={20} color={c.lapis} />
                <Txt bold size={16.5} style={{ color: c.lapis }}>{t('profile.oneid')}</Txt>
              </Row>
              {user ? <Badge label={user.demo ? t('login.demo') : t('profile.fromOneid')} color={user.demo ? c.terracotta : c.lapis} /> : null}
            </Row>
            {user ? (
              <>
                <Line label={t('profile.fullName')} value={fullName} icon="person-outline" />
                <Line label={t('profile.pin')} value={user.pin_masked ?? undefined} icon="lock-closed-outline" />
                <Line label={t('profile.birth')} value={user.birth_date} icon="calendar-outline" />
                <Line label={t('profile.phone')} value={user.phone} icon="call-outline" />
                <Line label={t('profile.email')} value={user.email} icon="mail-outline" />
                <Line label={t('profile.address')} value={user.address} icon="home-outline" />
                <Txt size={12.5} muted style={{ marginTop: 6 }}>
                  {t('profile.source')}: {user.demo ? t('profile.fromDemo') : t('profile.fromOneid')} · {t('profile.pinNote')}
                </Txt>
              </>
            ) : (
              <View style={{ gap: 8 }}>
                <Txt size={14} muted>{guest ? t('profile.guest') : ''}</Txt>
                <Btn icon="finger-print-outline" title={t('profile.login')} onPress={() => router.push('/login')} style={{ alignSelf: 'flex-start' }} />
              </View>
            )}
          </Box>

          {/* Biznes ma'lumotlari */}
          <Box>
            <Txt bold size={16.5} style={{ color: c.lapis }}>{t('profile.business')}</Txt>
            <Txt size={13.5} muted style={{ marginBottom: space.md }}>{t('profile.businessHint')}</Txt>
            <Txt size={14} muted style={{ marginBottom: 4 }}>{t('profile.region')}</Txt>
            <Row wrap style={{ marginBottom: space.md }}>
              {(regions.data?.regions ?? []).map((r) => (
                <Chip key={r.region} label={r.region} active={profile.region === r.region}
                  onPress={() => setProfile({ region: r.region, district_id: null, district_name: null })} />
              ))}
            </Row>
            {profile.region ? (
              <>
                <Txt size={14} muted style={{ marginBottom: 4 }}>{t('profile.district')}</Txt>
                <Row wrap style={{ marginBottom: space.md }}>
                  {districts.map((d) => (
                    <Chip key={d.district_id} label={d.name} active={profile.district_id === d.district_id}
                      onPress={() => setProfile({ district_id: d.district_id, district_name: d.name })} />
                  ))}
                </Row>
              </>
            ) : null}
            <Txt size={14} muted style={{ marginBottom: 4 }}>{t('profile.stage')}</Txt>
            <Row wrap style={{ marginBottom: space.md }}>
              {STAGES.map((s) => (
                <Chip key={s} label={t(`profile.st_${s}`)} active={profile.stage === s} onPress={() => setProfile({ stage: s })} />
              ))}
            </Row>
            <Field numeric label={t('profile.budget')} value={budget}
              onChangeText={(s) => { setBudget(s); setProfile({ budget: parseNum(s) }); }} />
            <Row style={{ alignItems: 'flex-start' }} gap={8}>
              <Icon name="shield-checkmark-outline" size={17} color={c.primary} />
              <Txt size={13} muted style={{ flex: 1 }}>{t('profile.private')}</Txt>
            </Row>
          </Box>

          <Box>
            <ListItem icon="leaf-outline" title={t('profile.tariffs')}
              subtitle={credits ? `${t('profile.tariff')}: ${credits.tariff} · ${t('profile.balance')}: ${credits.balance}` : undefined}
              onPress={() => router.push('/tariffs')} />
            <ListItem icon="settings-outline" title={t('profile.settings')} onPress={() => router.push('/settings')} />
            <ListItem icon="server-outline" title={t('profile.sources')} onPress={() => router.push('/sources')} />
          </Box>

          {user || guest ? (
            <Btn kind="ghost" icon="log-out-outline" title={t('profile.logout')} onPress={askLogout} style={{ borderColor: c.danger }} />
          ) : null}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  pad: { padding: space.lg, paddingBottom: 48, alignItems: 'center' },
  maxW: { width: '100%', maxWidth: 760 },
  line: { paddingVertical: 8, borderBottomWidth: StyleSheet.hairlineWidth },
});
