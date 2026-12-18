"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  ApiError,
  clearAuth,
  errorDetail,
  loadAuth,
  saveAuth,
  WS_URL,
  type StoredAuth,
} from "@/lib/api";
import { LANG_STORAGE_KEY, translate, type Lang } from "@/lib/i18n";
import {
  applyThemeToDocument,
  importThemeJson,
  loadThemeSettings,
  makeCustomTheme,
  saveThemeSettings,
} from "@/lib/themes";
import type {
  CommandResult,
  Device,
  NotificationItem,
  Telemetry,
  Theme,
  ThemeSettings,
  Tokens,
  User,
} from "@/lib/types";

/* ------------------------------ Auth ------------------------------ */

type AuthContextValue = {
  auth: StoredAuth | null;
  user: User | null;
  ready: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, displayName: string) => Promise<void>;
  botLogin: (code: string) => Promise<void>;
  logout: () => Promise<void>;
  patchAccount: (patch: Partial<Pick<User, "display_name" | "locale" | "notify_telegram" | "notify_email">>) => Promise<User>;
  refreshUser: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside Providers");
  return ctx;
}

function AuthProvider({ children }: { children: React.ReactNode }) {
  const [auth, setAuth] = useState<StoredAuth | null>(null);
  const [ready, setReady] = useState(false);

  const completeLogin = useCallback(async (tokens: Tokens) => {
    saveAuth({ tokens, user: null });
    const user = await api.get<User>("/api/auth/me");
    const next = { tokens, user };
    saveAuth(next);
    setAuth(next);
  }, []);

  useEffect(() => {
    let cancelled = false;
    const stored = loadAuth();
    if (!stored) {
      setReady(true);
      return;
    }
    setAuth(stored);
    if (stored.user) {
      setReady(true);
    }
    api
      .get<User>("/api/auth/me")
      .then((user) => {
        if (cancelled) return;
        const next = { tokens: stored.tokens, user };
        saveAuth(next);
        setAuth(next);
      })
      .catch(() => {
        /* apiFetch clears auth on refresh failure */
      })
      .finally(() => {
        if (!cancelled) setReady(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const onAuthEvent = () => {
      const stored = loadAuth();
      setAuth((prev) => {
        if (!stored) return null;
        if (prev && prev.tokens.access_token === stored.tokens.access_token && prev.tokens.refresh_token === stored.tokens.refresh_token) {
          return stored.user ? stored : prev;
        }
        return stored;
      });
    };
    window.addEventListener("pcly:auth", onAuthEvent);
    window.addEventListener("storage", onAuthEvent);
    return () => {
      window.removeEventListener("pcly:auth", onAuthEvent);
      window.removeEventListener("storage", onAuthEvent);
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const tokens = await api.publicPost<Tokens>("/api/auth/login", { email, password });
    await completeLogin(tokens);
  }, [completeLogin]);

  const register = useCallback(async (email: string, password: string, displayName: string) => {
    const tokens = await api.publicPost<Tokens>("/api/auth/register", {
      email,
      password,
      display_name: displayName || "PCly user",
    });
    await completeLogin(tokens);
  }, [completeLogin]);

  const botLogin = useCallback(async (code: string) => {
    const tokens = await api.publicPost<Tokens>("/api/auth/bot-login", { code });
    await completeLogin(tokens);
  }, [completeLogin]);

  const logout = useCallback(async () => {
    try {
      await api.post("/api/auth/logout");
    } catch {
      /* ignore network errors on logout */
    }
    clearAuth();
    setAuth(null);
  }, []);

  const patchAccount = useCallback(async (patch: Partial<Pick<User, "display_name" | "locale" | "notify_telegram" | "notify_email">>) => {
    const user = await api.patch<User>("/api/account", patch);
    const stored = loadAuth();
    if (stored) {
      const next = { ...stored, user };
      saveAuth(next);
      setAuth(next);
    }
    return user;
  }, []);

  const refreshUser = useCallback(async () => {
    const stored = loadAuth();
    if (!stored) return;
    const user = await api.get<User>("/api/auth/me");
    const next = { ...stored, user };
    saveAuth(next);
    setAuth(next);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ auth, user: auth?.user ?? null, ready, login, register, botLogin, logout, patchAccount, refreshUser }),
    [auth, ready, login, register, botLogin, logout, patchAccount, refreshUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

/* ------------------------------ i18n ------------------------------ */

type I18nContextValue = {
  lang: Lang;
  dir: "ltr" | "rtl";
  setLang: (lang: Lang) => void;
  t: (key: string, vars?: Record<string, string | number>) => string;
};

const I18nContext = createContext<I18nContextValue | null>(null);

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used inside Providers");
  return ctx;
}

function I18nProvider({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  const [lang, setLangState] = useState<Lang>("en");

  useEffect(() => {
    const stored = window.localStorage.getItem(LANG_STORAGE_KEY);
    if (stored === "fa" || stored === "en") setLangState(stored);
    else if (user?.locale === "fa" || user?.locale === "en") setLangState(user.locale);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "fa" ? "rtl" : "ltr";
  }, [lang]);

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    window.localStorage.setItem(LANG_STORAGE_KEY, next);
  }, []);

  const value = useMemo<I18nContextValue>(() => ({
    lang,
    dir: lang === "fa" ? "rtl" : "ltr",
    setLang,
    t: (key: string, vars?: Record<string, string | number>) => translate(lang, key, vars),
  }), [lang, setLang]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

/* ------------------------------ Theme ------------------------------ */

type ThemeContextValue = {
  settings: ThemeSettings;
  update: (patch: Partial<ThemeSettings>) => void;
  selectTheme: (id: string) => void;
  createCustom: (name: string) => Theme;
  deleteCustom: (id: string) => void;
  importTheme: (text: string) => void;
  exportTheme: () => string;
  resetColors: () => void;
};

const ThemeContext = createContext<ThemeContextValue | null>(null);

export function useThemeSettings(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useThemeSettings must be used inside Providers");
  return ctx;
}

function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [settings, setSettings] = useState<ThemeSettings>(() => loadThemeSettings());

  useEffect(() => {
    applyThemeToDocument(settings);
    saveThemeSettings(settings);
  }, [settings]);

  const update = useCallback((patch: Partial<ThemeSettings>) => {
    setSettings((prev) => ({ ...prev, ...patch }));
  }, []);

  const selectTheme = useCallback((id: string) => {
    setSettings((prev) => ({ ...prev, theme_id: id }));
  }, []);

  const createCustom = useCallback((name: string): Theme => {
    let created: Theme | null = null;
    setSettings((prev) => {
      created = makeCustomTheme(name || "Custom", prev);
      return { ...prev, custom_themes: [...prev.custom_themes, created], theme_id: created.id };
    });
    if (!created) throw new Error("custom_theme_failed");
    return created;
  }, []);

  const deleteCustom = useCallback((id: string) => {
    setSettings((prev) => ({
      ...prev,
      custom_themes: prev.custom_themes.filter((theme) => theme.id !== id),
      theme_id: prev.theme_id === id ? "midnight-glass" : prev.theme_id,
    }));
  }, []);

  const importTheme = useCallback((text: string) => {
    const theme = importThemeJson(text);
    setSettings((prev) => ({
      ...prev,
      custom_themes: [...prev.custom_themes.filter((item) => item.id !== theme.id), theme],
      theme_id: theme.id,
    }));
  }, []);

  const exportTheme = useCallback((): string => {
    const theme = makeCustomTheme("export", settings);
    theme.id = settings.theme_id;
    return JSON.stringify(theme, null, 2);
  }, [settings]);

  const resetColors = useCallback(() => {
    setSettings((prev) => ({ ...prev, primary: null, accent: null }));
  }, []);

  const value = useMemo<ThemeContextValue>(() => ({
    settings,
    update,
    selectTheme,
    createCustom,
    deleteCustom,
    importTheme,
    exportTheme,
    resetColors,
  }), [settings, update, selectTheme, createCustom, deleteCustom, importTheme, exportTheme, resetColors]);

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

/* ------------------------------ Realtime ------------------------------ */

type RealtimeContextValue = {
  devices: Device[];
  telemetry: Record<string, Telemetry>;
  online: Record<string, boolean>;
  selectedId: string | null;
  selectedDevice: Device | null;
  setSelectedId: (id: string | null) => void;
  wsConnected: boolean;
  refreshDevices: () => Promise<void>;
  sendCommand: <T = unknown>(action: string, payload?: Record<string, unknown>, deviceId?: string) => Promise<CommandResult<T>>;
  liveNotifications: NotificationItem[];
  clearLiveNotifications: () => void;
};

const RealtimeContext = createContext<RealtimeContextValue | null>(null);

export function useRealtime(): RealtimeContextValue {
  const ctx = useContext(RealtimeContext);
  if (!ctx) throw new Error("useRealtime must be used inside Providers");
  return ctx;
}

function RealtimeProvider({ children }: { children: React.ReactNode }) {
  const { auth, ready } = useAuth();
  const token = auth?.tokens.access_token ?? null;
  const [devices, setDevices] = useState<Device[]>([]);
  const [telemetry, setTelemetry] = useState<Record<string, Telemetry>>({});
  const [online, setOnline] = useState<Record<string, boolean>>({});
  const [selectedId, setSelectedIdState] = useState<string | null>(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [liveNotifications, setLiveNotifications] = useState<NotificationItem[]>([]);
  const selectedRef = useRef<string | null>(null);

  useEffect(() => {
    selectedRef.current = selectedId;
  }, [selectedId]);

  const refreshDevices = useCallback(async () => {
    if (!token) {
      setDevices([]);
      return;
    }
    try {
      const list = await api.get<Device[]>("/api/devices");
      setDevices(list);
      setOnline((prev) => {
        const next = { ...prev };
        for (const device of list) next[device.id] = device.online;
        return next;
      });
    } catch {
      /* keep previous list when the server is unreachable */
    }
  }, [token]);

  useEffect(() => {
    if (!ready) return;
    if (!token) {
      setDevices([]);
      setTelemetry({});
      setOnline({});
      setWsConnected(false);
      setLiveNotifications([]);
      return;
    }
    void refreshDevices();
  }, [ready, token, refreshDevices]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const saved = window.localStorage.getItem("pcly.device");
    if (saved) {
      setSelectedIdState(saved);
      selectedRef.current = saved;
    }
  }, []);

  useEffect(() => {
    if (devices.length === 0) return;
    if (!selectedId || !devices.some((device) => device.id === selectedId)) {
      const preferred = devices.find((device) => online[device.id]) || devices[0];
      setSelectedIdState(preferred.id);
      selectedRef.current = preferred.id;
      window.localStorage.setItem("pcly.device", preferred.id);
    }
  }, [devices, selectedId, online]);

  useEffect(() => {
    if (!token) return;
    let stopped = false;
    let socket: WebSocket | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let pingTimer: ReturnType<typeof setInterval> | null = null;

    const connect = () => {
      if (stopped) return;
      try {
        socket = new WebSocket(`${WS_URL}/ws/control?token=${encodeURIComponent(token)}`);
      } catch {
        retryTimer = setTimeout(connect, 4000);
        return;
      }
      socket.onopen = () => {
        if (!stopped) setWsConnected(true);
      };
      socket.onmessage = (event) => {
        let msg: Record<string, unknown>;
        try {
          msg = JSON.parse(String(event.data)) as Record<string, unknown>;
        } catch {
          return;
        }
        if (msg.type === "snapshot") {
          const list = Array.isArray(msg.devices) ? (msg.devices as { device_id: string; online: boolean; telemetry: Telemetry | null }[]) : [];
          const onlineMap: Record<string, boolean> = {};
          const telemetryMap: Record<string, Telemetry> = {};
          for (const item of list) {
            onlineMap[item.device_id] = Boolean(item.online);
            if (item.telemetry) telemetryMap[item.device_id] = item.telemetry;
          }
          setOnline(onlineMap);
          setTelemetry((prev) => ({ ...prev, ...telemetryMap }));
          void refreshDevices();
        } else if (msg.type === "device_status" && typeof msg.device_id === "string") {
          const deviceId = msg.device_id;
          setOnline((prev) => ({ ...prev, [deviceId]: Boolean(msg.online) }));
          if (msg.online) void refreshDevices();
        } else if (msg.type === "telemetry" && typeof msg.device_id === "string" && msg.data && typeof msg.data === "object") {
          const deviceId = msg.device_id;
          setTelemetry((prev) => ({ ...prev, [deviceId]: msg.data as Telemetry }));
        } else if (msg.type === "notification" && msg.notification && typeof msg.notification === "object") {
          const note = msg.notification as NotificationItem;
          setLiveNotifications((prev) => [note, ...prev.filter((item) => item.id !== note.id)].slice(0, 100));
        }
      };
      socket.onclose = () => {
        if (stopped) return;
        setWsConnected(false);
        retryTimer = setTimeout(connect, 3000);
      };
      socket.onerror = () => {
        socket?.close();
      };
    };

    connect();
    pingTimer = setInterval(() => {
      if (socket && socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: "ping" }));
    }, 25000);

    return () => {
      stopped = true;
      if (retryTimer) clearTimeout(retryTimer);
      if (pingTimer) clearInterval(pingTimer);
      socket?.close();
      setWsConnected(false);
    };
  }, [token, refreshDevices]);

  const setSelectedId = useCallback((id: string | null) => {
    setSelectedIdState(id);
    selectedRef.current = id;
    if (typeof window !== "undefined") {
      if (id) window.localStorage.setItem("pcly.device", id);
      else window.localStorage.removeItem("pcly.device");
    }
  }, []);

  const sendCommand = useCallback(
    async <T = unknown,>(action: string, payload: Record<string, unknown> = {}, deviceId?: string): Promise<CommandResult<T>> => {
      const target = deviceId || selectedRef.current;
      if (!target) return { ok: false, error: "no_device_selected" };
      try {
        const response = await api.post<CommandResult<T>>(`/api/devices/${target}/commands`, { action, payload });
        return response;
      } catch (error) {
        if (error instanceof ApiError) return { ok: false, error: error.detail };
        return { ok: false, error: errorDetail(error) };
      }
    },
    [],
  );

  const clearLiveNotifications = useCallback(() => setLiveNotifications([]), []);

  const selectedDevice = useMemo(
    () => devices.find((device) => device.id === selectedId) || null,
    [devices, selectedId],
  );

  const value = useMemo<RealtimeContextValue>(
    () => ({
      devices,
      telemetry,
      online,
      selectedId,
      selectedDevice,
      setSelectedId,
      wsConnected,
      refreshDevices,
      sendCommand,
      liveNotifications,
      clearLiveNotifications,
    }),
    [devices, telemetry, online, selectedId, selectedDevice, setSelectedId, wsConnected, refreshDevices, sendCommand, liveNotifications, clearLiveNotifications],
  );

  return <RealtimeContext.Provider value={value}>{children}</RealtimeContext.Provider>;
}

/* ------------------------------ Root ------------------------------ */

export default function Providers({ children }: { children: React.ReactNode }) {
  return (
    <AuthProvider>
      <I18nProvider>
        <ThemeProvider>
          <RealtimeProvider>{children}</RealtimeProvider>
        </ThemeProvider>
      </I18nProvider>
    </AuthProvider>
  );
}
