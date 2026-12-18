"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth, useI18n } from "@/components/Providers";
import { Badge, ErrorBanner, Field, GlassCard, PageHeader, Spinner, errorLabel } from "@/components/ui";
import { api, errorDetail, saveAuth } from "@/lib/api";
import { formatTime } from "@/lib/format";
import type { ActivityItem, SessionItem, Tokens } from "@/lib/types";

export default function SecurityPage() {
  const { t } = useI18n();
  const { user, refreshUser, auth } = useAuth();
  const [sessions, setSessions] = useState<SessionItem[] | null>(null);
  const [activity, setActivity] = useState<ActivityItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [linkCode, setLinkCode] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [sessionList, activityList] = await Promise.all([
        api.get<SessionItem[]>("/api/account/sessions"),
        api.get<ActivityItem[]>("/api/account/activity?limit=50"),
      ]);
      setSessions(sessionList);
      setActivity(activityList);
    } catch (err) {
      setError(errorDetail(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const revokeSession = async (session: SessionItem) => {
    setBusy(session.id);
    setError(null);
    try {
      await api.delete(`/api/account/sessions/${session.id}`);
      setMessage(t("security.revoked"));
      await load();
    } catch (err) {
      setError(errorDetail(err));
    } finally {
      setBusy(null);
    }
  };

  const revokeOthers = async () => {
    setBusy("others");
    setError(null);
    try {
      await api.delete("/api/account/sessions");
      setMessage(t("security.revoked"));
      await load();
    } catch (err) {
      setError(errorDetail(err));
    } finally {
      setBusy(null);
    }
  };

  const changePassword = async () => {
    setBusy("password");
    setError(null);
    setMessage(null);
    try {
      const tokens = await api.post<Tokens>("/api/account/password", {
        current_password: currentPassword || null,
        new_password: newPassword,
      });
      if (auth?.user) saveAuth({ tokens, user: auth.user });
      setCurrentPassword("");
      setNewPassword("");
      setMessage(t("security.passwordChanged"));
      await load();
    } catch (err) {
      setError(errorDetail(err));
    } finally {
      setBusy(null);
    }
  };

  const generateLinkCode = async () => {
    setBusy("link");
    setError(null);
    try {
      const response = await api.post<{ code: string; expires_at: string }>("/api/account/link-code");
      setLinkCode(response.code);
    } catch (err) {
      setError(errorDetail(err));
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <PageHeader title={t("security.title")} subtitle={t("security.subtitle")} />
      <ErrorBanner message={error ? `${errorLabel(error)} (${error})` : null} />
      {message && <div className="alert alert-success">{message}</div>}

      <div className="split">
        <div className="stack">
          <GlassCard
            title={t("security.sessionsTitle")}
            actions={<button type="button" className="btn btn-sm" onClick={() => void revokeOthers()} disabled={busy !== null}>{t("security.revokeOthers")}</button>}
          >
            {!sessions && <Spinner label={t("loading")} />}
            {sessions && (
              <div className="table-wrap">
                <table className="table">
                  <thead><tr><th>{t("security.currentSession")}</th><th>IP</th><th>{t("devices.linkedAt")}</th><th>{t("actions")}</th></tr></thead>
                  <tbody>
                    {sessions.map((session) => (
                      <tr key={session.id}>
                        <td>
                          <div style={{ maxWidth: 280, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={session.user_agent || ""}>
                            {session.user_agent || "—"}
                          </div>
                          {session.current && <Badge tone="success">{t("security.currentSession")}</Badge>}
                        </td>
                        <td>{session.ip || "—"}</td>
                        <td>{formatTime(session.created_at)}</td>
                        <td>
                          <button type="button" className="btn btn-sm btn-danger" onClick={() => void revokeSession(session)} disabled={busy !== null || session.current}>
                            {t("security.revoke")}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </GlassCard>

          <GlassCard title={t("security.activityTitle")}>
            {!activity && <Spinner label={t("loading")} />}
            {activity && activity.length === 0 && <p className="metric-sub">{t("security.noActivity")}</p>}
            {activity && activity.length > 0 && (
              <div className="list">
                {activity.map((item) => (
                  <div className="list-item" key={item.id}>
                    <div className="list-main">
                      <strong>{item.action}</strong>
                      <small>{item.detail || "—"}</small>
                    </div>
                    <span className="metric-sub">{formatTime(item.created_at)}</span>
                  </div>
                ))}
              </div>
            )}
          </GlassCard>
        </div>

        <div className="stack">
          <GlassCard title={t("security.telegramTitle")}>
            {user?.telegram_linked ? (
              <Badge tone="success">{t("security.telegramLinked", { name: user.telegram_username ? `@${user.telegram_username}` : user.display_name })}</Badge>
            ) : (
              <p className="metric-sub">{t("security.telegramNotLinked")}</p>
            )}
            <div className="row" style={{ marginTop: 12 }}>
              <button type="button" className="btn btn-primary" onClick={() => void generateLinkCode()} disabled={busy !== null}>
                {busy === "link" ? <Spinner /> : t("security.generateLinkCode")}
              </button>
              <button type="button" className="btn" onClick={() => void refreshUser()}>{t("refresh")}</button>
            </div>
            {linkCode && (
              <div className="stack" style={{ marginTop: 12, gap: 8 }}>
                <span className="code-chip">{linkCode}</span>
                <p className="metric-sub">{t("security.linkCodeHint")}</p>
              </div>
            )}
            <p className="metric-sub" style={{ marginTop: 12 }}>{t("security.botHint")}</p>
          </GlassCard>

          <GlassCard title={t("security.passwordTitle")}>
            <div className="stack">
              <Field label={t("security.currentPassword")} hint={user?.email ? undefined : t("security.botHint")}>
                <input className="input" type="password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} autoComplete="current-password" />
              </Field>
              <Field label={t("security.newPassword")}>
                <input className="input" type="password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} minLength={8} autoComplete="new-password" />
              </Field>
              <button type="button" className="btn btn-primary" onClick={() => void changePassword()} disabled={busy !== null || newPassword.length < 8}>
                {busy === "password" ? <Spinner /> : t("security.changePassword")}
              </button>
            </div>
          </GlassCard>
        </div>
      </div>
    </>
  );
}
