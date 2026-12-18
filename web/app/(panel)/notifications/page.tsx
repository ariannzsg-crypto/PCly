"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useI18n, useRealtime } from "@/components/Providers";
import { Badge, ErrorBanner, GlassCard, PageHeader, Spinner, errorLabel } from "@/components/ui";
import { api, errorDetail } from "@/lib/api";
import { formatTime } from "@/lib/format";
import type { NotificationItem } from "@/lib/types";

export default function NotificationsPage() {
  const { t } = useI18n();
  const { liveNotifications, clearLiveNotifications } = useRealtime();
  const [stored, setStored] = useState<NotificationItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState<"all" | "unread">("all");

  const load = useCallback(async () => {
    try {
      const items = await api.get<NotificationItem[]>("/api/notifications?limit=100");
      setStored(items);
    } catch (err) {
      setError(errorDetail(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const notifications = useMemo(() => {
    const merged: NotificationItem[] = [];
    const seen = new Set<string>();
    for (const item of [...liveNotifications, ...(stored || [])]) {
      if (seen.has(item.id)) continue;
      seen.add(item.id);
      merged.push(item);
    }
    return merged.sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime());
  }, [liveNotifications, stored]);

  const visible = filter === "unread" ? notifications.filter((item) => !item.read_at) : notifications;
  const unreadCount = notifications.filter((item) => !item.read_at).length;

  const markRead = async (item: NotificationItem) => {
    if (item.read_at) return;
    try {
      await api.post(`/api/notifications/${item.id}/read`);
      const stamp = new Date().toISOString();
      setStored((prev) => (prev || []).map((n) => (n.id === item.id ? { ...n, read_at: stamp } : n)));
      setLiveNotificationsRead(item.id, stamp);
    } catch (err) {
      setError(errorDetail(err));
    }
  };

  const setLiveNotificationsRead = (id: string, stamp: string) => {
    // live notifications live in the provider; mirror the read flag locally through stored merge
    setStored((prev) => {
      const list = prev || [];
      if (list.some((n) => n.id === id)) return list;
      const live = liveNotifications.find((n) => n.id === id);
      return live ? [{ ...live, read_at: stamp }, ...list] : list;
    });
  };

  const markAll = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post("/api/notifications/read-all");
      const stamp = new Date().toISOString();
      setStored((prev) => (prev || []).map((n) => (n.read_at ? n : { ...n, read_at: stamp })));
      clearLiveNotifications();
      await load();
    } catch (err) {
      setError(errorDetail(err));
    } finally {
      setBusy(false);
    }
  };

  const tone = (severity: string) => (severity === "critical" ? "danger" : severity === "warning" ? "warning" : "primary");
  const sevLabel = (severity: string) => (severity === "critical" ? t("notifications.critical") : severity === "warning" ? t("notifications.warning") : t("notifications.info"));

  return (
    <>
      <PageHeader
        title={t("notifications.title")}
        subtitle={t("notifications.subtitle")}
        actions={
          <>
            <div className="tabs">
              <button type="button" className={`tab ${filter === "all" ? "active" : ""}`} onClick={() => setFilter("all")}>{t("files.all")}</button>
              <button type="button" className={`tab ${filter === "unread" ? "active" : ""}`} onClick={() => setFilter("unread")}>{t("notifications.unread")} ({unreadCount})</button>
            </div>
            <button type="button" className="btn btn-sm" onClick={() => void markAll()} disabled={busy || unreadCount === 0}>{t("notifications.markAll")}</button>
          </>
        }
      />
      <ErrorBanner message={error ? `${errorLabel(error)} (${error})` : null} />
      {!stored && !error && <GlassCard><Spinner label={t("loading")} /></GlassCard>}

      {stored && visible.length === 0 && (
        <GlassCard>
          <p className="metric-sub">{t("notifications.empty")}</p>
        </GlassCard>
      )}

      {visible.length > 0 && (
        <div className="stack stagger">
          {visible.map((item) => (
            <article className="glass card" key={item.id} style={{ opacity: item.read_at ? 0.72 : 1 }}>
              <div className="row" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                <div className="row">
                  <Badge tone={tone(item.severity)}>{sevLabel(item.severity)}</Badge>
                  <Badge tone="muted">{item.kind}</Badge>
                  {!item.read_at && <Badge tone="primary">{t("notifications.unread")}</Badge>}
                </div>
                <span className="metric-sub">{formatTime(item.created_at)}</span>
              </div>
              <h3 className="card-title" style={{ marginTop: 10 }}>{item.title}</h3>
              <p className="metric-sub" style={{ marginTop: 4, whiteSpace: "pre-wrap" }}>{item.body}</p>
              {!item.read_at && (
                <div className="row" style={{ marginTop: 10 }}>
                  <button type="button" className="btn btn-sm" onClick={() => void markRead(item)}>{t("notifications.markRead")}</button>
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </>
  );
}
