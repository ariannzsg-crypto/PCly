"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useI18n } from "@/components/Providers";
import { useDeviceActions } from "@/components/useDeviceActions";
import { Badge, EmptyState, ErrorBanner, Field, GlassCard, Modal, PageHeader, Spinner, Toggle, errorLabel } from "@/components/ui";

type StartupItem = { name: string; command: string; scope: string; enabled: boolean; controllable: boolean };

const POWER_ACTIONS: { action: string; key: string; icon: string; danger?: boolean }[] = [
  { action: "shutdown", key: "windows.shutdown", icon: "⏻", danger: true },
  { action: "restart", key: "windows.restart", icon: "↻", danger: true },
  { action: "sleep", key: "windows.sleep", icon: "☾" },
  { action: "hibernate", key: "windows.hibernate", icon: "❄" },
  { action: "lock", key: "windows.lock", icon: "⚿" },
];

export default function WindowsPage() {
  const { t } = useI18n();
  const { call, busy, error, selectedId, selectedDevice, isOnline } = useDeviceActions();
  const [confirmAction, setConfirmAction] = useState<string | null>(null);
  const [minutes, setMinutes] = useState("30");
  const [startup, setStartup] = useState<StartupItem[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const loadStartup = useCallback(async () => {
    if (!selectedId || !isOnline) return;
    const result = await call<{ items: StartupItem[]; supported: boolean }>("windows.startup.list");
    if (result.ok && result.data) setStartup(result.data.items);
  }, [call, selectedId, isOnline]);

  useEffect(() => {
    setStartup(null);
    setMessage(null);
    setConfirmAction(null);
  }, [selectedId]);

  useEffect(() => {
    void loadStartup();
  }, [loadStartup]);

  const runPower = async (action: string) => {
    setConfirmAction(null);
    setMessage(null);
    const result = await call("windows.power", { action, confirm: true });
    if (result.ok) setMessage(`${t("windows.done")} (${action})`);
  };

  const schedule = async () => {
    setMessage(null);
    const result = await call("windows.schedule", { minutes: Number(minutes), action: "shutdown" });
    if (result.ok) setMessage(t("windows.scheduled", { minutes }));
  };

  const cancelSchedule = async () => {
    setMessage(null);
    const result = await call("windows.cancel_schedule");
    if (result.ok) setMessage(t("windows.cancelled"));
  };

  const toggleStartup = async (item: StartupItem, next: boolean) => {
    setMessage(null);
    const result = await call("windows.startup.set", { name: item.name, enabled: next, scope: item.scope });
    if (result.ok) await loadStartup();
  };

  if (!selectedDevice) {
    return (
      <>
        <PageHeader title={t("windows.title")} subtitle={t("windows.subtitle")} />
        <GlassCard>
          <EmptyState title={t("dashboard.noDeviceTitle")} text={t("dashboard.noDeviceText")}>
            <Link href="/devices" className="btn btn-primary">{t("dashboard.goDevices")}</Link>
          </EmptyState>
        </GlassCard>
      </>
    );
  }

  return (
    <>
      <PageHeader title={t("windows.title")} subtitle={t("windows.subtitle")} />
      <ErrorBanner message={error ? `${errorLabel(error)} (${error})` : null} />
      {message && <div className="alert alert-success">{message}</div>}
      {!isOnline && <div className="alert alert-warning">⚠️ {t("dashboard.offlineHint")}</div>}

      <div className="split">
        <div className="stack">
          <GlassCard title={t("windows.powerTitle")} subtitle={t("windows.powerHint")}>
            <div className="row">
              {POWER_ACTIONS.map((item) => (
                <button
                  key={item.action}
                  type="button"
                  className={`btn ${item.danger ? "btn-danger" : ""}`}
                  disabled={!isOnline || busy !== null}
                  onClick={() => setConfirmAction(item.action)}
                >
                  <span aria-hidden="true">{item.icon}</span> {t(item.key)}
                </button>
              ))}
            </div>
          </GlassCard>

          <GlassCard title={t("windows.scheduleTitle")} subtitle={t("windows.scheduleHint")}>
            <div className="row" style={{ alignItems: "flex-end" }}>
              <div style={{ width: 160 }}>
                <Field label={t("windows.minutes")}>
                  <input className="input" type="number" min={1} max={10080} value={minutes} onChange={(event) => setMinutes(event.target.value)} />
                </Field>
              </div>
              <button type="button" className="btn btn-primary" onClick={() => void schedule()} disabled={!isOnline || busy !== null}>
                {t("windows.scheduleBtn")}
              </button>
              <button type="button" className="btn" onClick={() => void cancelSchedule()} disabled={!isOnline || busy !== null}>
                {t("windows.cancelSchedule")}
              </button>
            </div>
          </GlassCard>

          <GlassCard
            title={t("windows.startupTitle")}
            subtitle={t("windows.startupHint")}
            actions={<button type="button" className="btn btn-sm" onClick={() => void loadStartup()} disabled={!isOnline || busy !== null}>{t("refresh")}</button>}
          >
            {!startup && isOnline && <Spinner label={t("loading")} />}
            {startup && startup.length === 0 && <p className="metric-sub">{t("windows.noStartup")}</p>}
            {startup && startup.length > 0 && (
              <div className="list">
                {startup.map((item) => (
                  <div className="list-item" key={`${item.scope}-${item.name}`}>
                    <div className="list-main">
                      <strong>{item.name}</strong>
                      <small>{item.scope.toUpperCase()} · {item.command}</small>
                    </div>
                    <div className="row">
                      {item.scope !== "hkcu" && <Badge tone="muted">{t("windows.adminOnly")}</Badge>}
                      <Toggle
                        checked={item.enabled}
                        onChange={(next) => void toggleStartup(item, next)}
                        label={item.enabled ? t("windows.enabled") : t("windows.disabled")}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </GlassCard>
        </div>

        <GlassCard title={t("windows.powerHint")}>
          <div className="stack">
            {POWER_ACTIONS.map((item) => (
              <div className="list-item" key={item.action}>
                <div className="list-main"><strong>{t(item.key)}</strong><small>{item.action}</small></div>
                <Badge tone={item.danger ? "danger" : "primary"}>{item.danger ? t("windows.confirmTitle") : "✓"}</Badge>
              </div>
            ))}
          </div>
        </GlassCard>
      </div>

      <Modal
        open={confirmAction !== null}
        title={t("windows.confirmTitle")}
        onClose={() => setConfirmAction(null)}
        footer={
          <>
            <button type="button" className="btn" onClick={() => setConfirmAction(null)}>{t("cancel")}</button>
            <button type="button" className="btn btn-danger" onClick={() => confirmAction && void runPower(confirmAction)}>{t("confirm")}</button>
          </>
        }
      >
        <p>⚠️ {t("windows.confirmPower", { action: confirmAction ? t(POWER_ACTIONS.find((p) => p.action === confirmAction)?.key || confirmAction) : "" })}</p>
        <p className="metric-sub">{selectedDevice.name}</p>
      </Modal>
    </>
  );
}
