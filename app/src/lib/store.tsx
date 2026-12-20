/**
 * Qurilmadagi holat: sozlamalar, kirgan foydalanuvchi (OneID), biznes profili, suhbatlar va har suhbatning pasporti.
 *
 * Maxfiylik:
 *  - OneID ma'lumoti faqat shu qurilmada. To'liq JShShIR AsyncStorage'ga yozilmaydi: telefonda shifrlangan
 *    SecureStore'da, web'da umuman saqlanmaydi. Ekranda faqat niqoblangan ko'rinish.
 *  - Serverga (va Claude'ga) faqat biznes qismi boradi: viloyat, tuman, bosqich — `profilePart()`.
 *  - Chiqish (logout) barcha shaxsiy ma'lumotni o'chiradi: foydalanuvchi, JShShIR, profil, suhbatlar va pasportlar.
 */
import AsyncStorage from '@react-native-async-storage/async-storage';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';

import type { Card, ChatMeta, Credits, ProfilePart, Source } from './api';
import i18n, { deviceLang, type Lang } from './i18n';
import type { Passport } from './passport';
import { deletePin, savePin } from './secure';
import type { ThemeMode } from './theme';

export type Settings = { lang: Lang; theme: ThemeMode; voice: boolean };
export type Stage = 'idea' | 'place' | 'building' | 'license' | 'open';
/** Biznes profili — qo'lda kiritiladi (OneID'da yo'q). */
export type Profile = {
  region?: string | null;
  district_id?: string | null;
  district_name?: string | null;
  stage?: Stage | null;
  budget?: number | null;
};

/** OneID foydalanuvchisi (to'liq JShShIR bu yerda YO'Q — faqat niqoblangan). */
export type User = {
  user_id?: string;
  first_name?: string;
  last_name?: string;
  middle_name?: string;
  full_name?: string;
  birth_date?: string;
  birth_place?: string;
  gender?: string;
  citizenship?: string;
  nationality?: string;
  address?: string;
  phone?: string;
  email?: string;
  tin?: string;
  user_type?: string;
  pin_masked?: string | null;
  source: 'oneid' | 'demo';
  demo: boolean;
  loggedAt: number;
};

export type Message = {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  cards: Card[];
  sources: Source[];
  meta?: ChatMeta | null;
  writer?: string | null;
  error?: { code: string; needed?: number; balance?: number; message?: string } | null;
  pending?: boolean;
  status?: string | null;
  point?: [number, number] | null;
  /** Faqat qurilmada (masalan, «Mening yonimda»): AI'ga tarix sifatida yuborilmaydi. */
  local?: boolean;
  createdAt: number;
};

export type Conversation = {
  id: string;
  title: string;
  messages: Message[];
  passport: Passport;
  createdAt: number;
  updatedAt: number;
};

const K = {
  settings: 'novda.settings.v2', settingsOld: 'novda.settings.v1', profile: 'novda.profile.v1', user: 'novda.user.v1',
  guest: 'novda.guest.v1', convs: 'novda.convs.v2', active: 'novda.active.v2', chatOld: 'novda.chat.v1', device: 'novda.device.v1',
};
const MAX_MESSAGES = 120;
const MAX_CONVS = 30;

function randomId(n = 24): string {
  const chars = 'abcdefghijklmnopqrstuvwxyz0123456789';
  let s = '';
  for (let i = 0; i < n; i++) s += chars[Math.floor(Math.random() * chars.length)];
  return s;
}

export const newId = () => randomId(12);

function emptyConversation(): Conversation {
  const now = Date.now();
  return { id: newId(), title: '', messages: [], passport: {}, createdAt: now, updatedAt: now };
}

function titleOf(messages: Message[]): string {
  const first = messages.find((m) => m.role === 'user')?.text ?? '';
  const t = first.replace(/\s+/g, ' ').trim();
  return t.length > 42 ? t.slice(0, 41) + '…' : t;
}

type Ctx = {
  ready: boolean;
  deviceId: string;
  settings: Settings;
  setSettings: (p: Partial<Settings>) => void;
  user: User | null;
  guest: boolean;
  signIn: (u: Omit<User, 'loggedAt'> & { pin?: string | null }) => Promise<void>;
  continueAsGuest: () => void;
  logout: () => Promise<void>;
  profile: Profile;
  setProfile: (p: Partial<Profile>) => void;
  conversations: Conversation[];
  activeId: string;
  active: Conversation;
  newConversation: () => void;
  /** PDF'dagi QR kod orqali ochilgan pasport nusxasini yangi suhbat sifatida qo'shadi. */
  importPassport: (p: Passport, title: string) => void;
  selectConversation: (id: string) => void;
  deleteConversation: (id: string) => void;
  clearConversations: () => void;
  setMessages: (convId: string, fn: (m: Message[]) => Message[]) => void;
  updatePassport: (convId: string, fn: (p: Passport) => Passport) => void;
  credits: Credits | null;
  setCredits: (c: Credits | null) => void;
  /** Chatga tashqaridan (pasport paneli, xarita) savol yuborish. */
  pendingQuestion: { text: string; point?: [number, number] | null; nonce: number } | null;
  ask: (text: string, point?: [number, number] | null) => void;
  consumeQuestion: () => void;
  profilePart: () => ProfilePart | null;
};

const AppCtx = createContext<Ctx | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [deviceId, setDeviceId] = useState('');
  const [settings, setSettingsState] = useState<Settings>({ lang: deviceLang(), theme: 'light', voice: false });
  const [user, setUser] = useState<User | null>(null);
  const [guest, setGuest] = useState(false);
  const [profile, setProfileState] = useState<Profile>({});
  const [convs, setConvs] = useState<Conversation[]>(() => [emptyConversation()]);
  const [activeId, setActiveId] = useState<string>(() => '');
  const [credits, setCredits] = useState<Credits | null>(null);
  const [pendingQuestion, setPending] = useState<Ctx['pendingQuestion']>(null);
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const keys = [K.settings, K.settingsOld, K.profile, K.user, K.guest, K.convs, K.active, K.chatOld, K.device];
        const [s, sOld, p, u, g, cv, act, chatOld, d] = await Promise.all(keys.map((k) => AsyncStorage.getItem(k)));
        if (s) setSettingsState((old) => ({ ...old, ...JSON.parse(s) }));
        else if (sOld) {
          // eski sozlamalardan faqat til va ovoz olinadi: yangi standart mavzu — kunduzgi
          const o = JSON.parse(sOld);
          setSettingsState((old) => ({ ...old, lang: o.lang ?? old.lang, voice: !!o.voice }));
        }
        if (p) {
          const prof = JSON.parse(p);
          delete prof.name; // eski versiyadagi ism — endi OneID'dan
          setProfileState(prof);
        }
        if (u) setUser(JSON.parse(u));
        if (g) setGuest(g === '1');
        let list: Conversation[] = cv ? JSON.parse(cv) : [];
        if (!list.length && chatOld) {
          // eski bitta suhbatni ko'chiramiz
          const msgs = (JSON.parse(chatOld) as Message[]).map((m) => ({ ...m, pending: false, status: null }));
          if (msgs.length) list = [{ ...emptyConversation(), messages: msgs, title: titleOf(msgs) }];
          AsyncStorage.removeItem(K.chatOld).catch(() => {});
        }
        list = list.map((c) => ({ ...c, messages: c.messages.map((m) => ({ ...m, pending: false, status: m.pending ? null : m.status ?? null })) }));
        if (!list.length) list = [emptyConversation()];
        setConvs(list);
        setActiveId(act && list.some((c) => c.id === act) ? act : list[0].id);
        let id = d;
        if (!id) {
          id = 'dev-' + randomId(24);
          await AsyncStorage.setItem(K.device, id);
        }
        setDeviceId(id);
      } catch {
        setDeviceId('dev-' + randomId(24));
      } finally {
        setReady(true);
      }
    })();
  }, []);

  useEffect(() => {
    if (i18n.language !== settings.lang) i18n.changeLanguage(settings.lang);
  }, [settings.lang]);

  const persistConvs = useCallback((list: Conversation[]) => {
    if (saveTimer.current) clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(() => {
      const clean = list
        .map((c) => ({ ...c, messages: c.messages.filter((m) => !m.pending) }))
        .filter((c) => c.messages.length || Object.keys(c.passport).length);
      AsyncStorage.setItem(K.convs, JSON.stringify(clean)).catch(() => {});
    }, 400);
  }, []);

  const setSettings = useCallback((p: Partial<Settings>) => {
    setSettingsState((old) => {
      const next = { ...old, ...p };
      AsyncStorage.setItem(K.settings, JSON.stringify(next)).catch(() => {});
      return next;
    });
  }, []);

  const setProfile = useCallback((p: Partial<Profile>) => {
    setProfileState((old) => {
      const next = { ...old, ...p };
      AsyncStorage.setItem(K.profile, JSON.stringify(next)).catch(() => {});
      return next;
    });
  }, []);

  const signIn = useCallback(async (u: Omit<User, 'loggedAt'> & { pin?: string | null }) => {
    const { pin, ...rest } = u;
    await savePin(pin ?? null);
    const next: User = { ...rest, loggedAt: Date.now() };
    setUser(next);
    setGuest(false);
    AsyncStorage.setItem(K.user, JSON.stringify(next)).catch(() => {});
    AsyncStorage.removeItem(K.guest).catch(() => {});
  }, []);

  const continueAsGuest = useCallback(() => {
    setGuest(true);
    AsyncStorage.setItem(K.guest, '1').catch(() => {});
  }, []);

  const logout = useCallback(async () => {
    await deletePin();
    await AsyncStorage.multiRemove([K.user, K.profile, K.convs, K.active, K.guest, K.chatOld]).catch(() => {});
    const fresh = emptyConversation();
    setUser(null);
    setGuest(false);
    setProfileState({});
    setConvs([fresh]);
    setActiveId(fresh.id);
  }, []);

  const updateConv = useCallback((convId: string, fn: (c: Conversation) => Conversation) => {
    setConvs((all) => {
      const next = all.map((c) => (c.id === convId ? fn(c) : c));
      persistConvs(next);
      return next;
    });
  }, [persistConvs]);

  const setMessages = useCallback((convId: string, fn: (m: Message[]) => Message[]) => {
    updateConv(convId, (c) => {
      const messages = fn(c.messages).slice(-MAX_MESSAGES);
      return { ...c, messages, title: c.title || titleOf(messages), updatedAt: Date.now() };
    });
  }, [updateConv]);

  const updatePassport = useCallback((convId: string, fn: (p: Passport) => Passport) => {
    updateConv(convId, (c) => ({ ...c, passport: fn(c.passport ?? {}), updatedAt: Date.now() }));
  }, [updateConv]);

  const newConversation = useCallback(() => {
    const cur = convs.find((c) => c.id === activeId) ?? convs[0];
    if (cur && !cur.messages.length && !Object.keys(cur.passport).length) {
      setActiveId(cur.id); // bo'sh suhbat allaqachon ochiq
      return;
    }
    const fresh = emptyConversation();
    setConvs((all) => [fresh, ...all].slice(0, MAX_CONVS));
    setActiveId(fresh.id);
    AsyncStorage.setItem(K.active, fresh.id).catch(() => {});
  }, [convs, activeId]);

  const importPassport = useCallback((p: Passport, title: string) => {
    const fresh: Conversation = { ...emptyConversation(), title, passport: { ...p, updatedAt: Date.now() } };
    setConvs((all) => {
      const next = [fresh, ...all].slice(0, MAX_CONVS);
      persistConvs(next);
      return next;
    });
    setActiveId(fresh.id);
    AsyncStorage.setItem(K.active, fresh.id).catch(() => {});
  }, [persistConvs]);

  const selectConversation = useCallback((id: string) => {
    setActiveId(id);
    AsyncStorage.setItem(K.active, id).catch(() => {});
  }, []);

  const deleteConversation = useCallback((id: string) => {
    let next = convs.filter((c) => c.id !== id);
    if (!next.length) next = [emptyConversation()];
    if (id === activeId || !next.some((c) => c.id === activeId)) {
      setActiveId(next[0].id);
      AsyncStorage.setItem(K.active, next[0].id).catch(() => {});
    }
    setConvs(next);
    persistConvs(next);
  }, [convs, activeId, persistConvs]);

  const clearConversations = useCallback(() => {
    const fresh = emptyConversation();
    setConvs([fresh]);
    setActiveId(fresh.id);
    AsyncStorage.multiRemove([K.convs, K.active]).catch(() => {});
  }, []);

  const ask = useCallback((text: string, point?: [number, number] | null) => {
    setPending({ text, point: point ?? null, nonce: Date.now() });
  }, []);
  const consumeQuestion = useCallback(() => setPending(null), []);

  const profilePart = useCallback((): ProfilePart | null => {
    if (!profile.region && !profile.district_id && !profile.stage) return null;
    return { region: profile.region ?? null, district_id: profile.district_id ?? null, stage: profile.stage ?? null };
  }, [profile.region, profile.district_id, profile.stage]);

  const active = useMemo(() => convs.find((c) => c.id === activeId) ?? convs[0], [convs, activeId]);
  const sorted = useMemo(() => [...convs].sort((a, b) => b.updatedAt - a.updatedAt), [convs]);

  const value = useMemo<Ctx>(
    () => ({
      ready, deviceId, settings, setSettings, user, guest, signIn, continueAsGuest, logout, profile, setProfile,
      conversations: sorted, activeId: active.id, active, newConversation, importPassport, selectConversation, deleteConversation,
      clearConversations, setMessages, updatePassport, credits, setCredits, pendingQuestion, ask, consumeQuestion, profilePart,
    }),
    [ready, deviceId, settings, setSettings, user, guest, signIn, continueAsGuest, logout, profile, setProfile, sorted, active,
      newConversation, importPassport, selectConversation, deleteConversation, clearConversations, setMessages, updatePassport, credits, pendingQuestion, ask,
      consumeQuestion, profilePart],
  );

  return <AppCtx.Provider value={value}>{children}</AppCtx.Provider>;
}

export function useApp(): Ctx {
  const c = useContext(AppCtx);
  if (!c) throw new Error('useApp: AppProvider yo\'q');
  return c;
}
