import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { alertApi } from "@/services/api";
import type { Alert } from "@/types";
import { useAuth } from "./AuthContext";

interface AlertsContextValue {
  unread: number;
  alerts: Alert[];
  refresh: () => Promise<void>;
}

const AlertsContext = createContext<AlertsContextValue>({ unread: 0, alerts: [], refresh: async () => {} });

export function AlertsProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [unread, setUnread] = useState(0);

  const refresh = useCallback(async () => {
    if (!user) return;
    try {
      const { data } = await alertApi.list();
      setAlerts(data.items);
      setUnread(data.unread);
    } catch {
      // không chặn giao diện nếu API cảnh báo lỗi
    }
  }, [user]);

  useEffect(() => {
    if (user) {
      void refresh();
    } else {
      setAlerts([]);
      setUnread(0);
    }
  }, [user, refresh]);

  const value = useMemo(() => ({ unread, alerts, refresh }), [unread, alerts, refresh]);
  return <AlertsContext.Provider value={value}>{children}</AlertsContext.Provider>;
}

export function useAlerts(): AlertsContextValue {
  return useContext(AlertsContext);
}
