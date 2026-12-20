import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { App as AntApp, ConfigProvider, theme as antdTheme } from "antd";
import viVN from "antd/locale/vi_VN";
import { authApi, userApi } from "@/services/api";
import { getToken, setToken } from "@/services/http";
import type { User, UserSettings } from "@/types";

interface AuthContextValue {
  user: User | null;
  settings: UserSettings | null;
  loading: boolean;
  themeMode: "light" | "dark";
  login: (email: string, password: string) => Promise<void>;
  register: (fullName: string, email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  refreshSettings: () => Promise<void>;
  setThemeMode: (mode: "light" | "dark") => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const THEME_KEY = "smartspend_theme";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [settings, setSettings] = useState<UserSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [themeMode, setThemeModeState] = useState<"light" | "dark">(() => {
    const saved = localStorage.getItem(THEME_KEY);
    return saved === "dark" ? "dark" : "light";
  });

  const setThemeMode = useCallback((mode: "light" | "dark") => {
    setThemeModeState(mode);
    localStorage.setItem(THEME_KEY, mode);
  }, []);

  const refreshSettings = useCallback(async () => {
    const { data } = await userApi.getSettings();
    setSettings(data);
    if (data.theme === "dark" || data.theme === "light") setThemeMode(data.theme);
  }, [setThemeMode]);

  const refreshUser = useCallback(async () => {
    const { data } = await authApi.me();
    setUser(data);
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (!getToken()) {
        setLoading(false);
        return;
      }
      try {
        const { data } = await authApi.me();
        if (cancelled) return;
        setUser(data);
        await refreshSettings();
      } catch {
        setToken(null);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [refreshSettings]);

  const login = useCallback(
    async (email: string, password: string) => {
      const { data } = await authApi.login(email, password);
      setToken(data.access_token);
      await refreshUser();
      await refreshSettings();
    },
    [refreshSettings, refreshUser]
  );

  const register = useCallback(
    async (fullName: string, email: string, password: string) => {
      const { data } = await authApi.register(fullName, email, password);
      setToken(data.access_token);
      await refreshUser();
      await refreshSettings();
    },
    [refreshSettings, refreshUser]
  );

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } catch {
      // bỏ qua lỗi khi đăng xuất
    }
    setToken(null);
    setUser(null);
    setSettings(null);
  }, []);

  const value = useMemo(
    () => ({
      user,
      settings,
      loading,
      themeMode,
      login,
      register,
      logout,
      refreshUser,
      refreshSettings,
      setThemeMode,
    }),
    [user, settings, loading, themeMode, login, register, logout, refreshUser, refreshSettings, setThemeMode]
  );

  return (
    <AuthContext.Provider value={value}>
      <ConfigProvider
        locale={viVN}
        theme={{
          algorithm: themeMode === "dark" ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
          token: {
            colorPrimary: "#6366f1",
            borderRadius: 10,
            fontFamily: "'Inter', 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif",
          },
          components: {
            Layout: { siderBg: themeMode === "dark" ? "#0f172a" : "#ffffff", headerBg: themeMode === "dark" ? "#0f172a" : "#ffffff" },
            Menu: { itemBorderRadius: 8, itemMarginInline: 8 },
            Card: { borderRadiusLG: 14 },
          },
        }}
      >
        <AntApp>{children}</AntApp>
      </ConfigProvider>
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth phải được dùng bên trong AuthProvider");
  return ctx;
}
