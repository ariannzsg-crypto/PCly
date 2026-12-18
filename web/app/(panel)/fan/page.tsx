"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useI18n } from "@/components/Providers";
import { useDeviceActions } from "@/components/useDeviceActions";
import { Badge, EmptyState, ErrorBanner, Field, GlassCard, PageHeader, Spinner, errorLabel } from "@/components/ui";
import { formatNumber } from "@/lib/format";

type FanInfo = { name: string; hardware: string; rpm: number | null; controllable: boolean };
type FanStatus = {
  fans: FanInfo[];
  controllable: boolean;
  control_channels: { hardware: string; channels: number }[];
  mode: string | null;
  modes: string[];
  profiles: Record<string, [number, number][]>;
  curves: Record<string, [number, number][]>;
  applied_percent: number | null;
  last_error: string | null;
  lhm_available: boolean;
  lhm_error: string | null;
};

const MODE_KEYS: Record<string, string> = {
  silent: "fan.silent",
  balanced: "fan.balanced",
  performance: "fan.performance",
  custom: "fan.custom",
};

export default function FanPage() {
  const { t } = useI18n();
  const { call, busy, error, selectedId, selectedDevice, isOnline } = useDeviceActions();
  const [status, setStatus] = useState<FanStatus | null>(null);
  const [mode, setMode] = useState("balanced");
  const [profileName, setProfileName] = useState("custom");
  const [curveText, setCurveText] = useState("30:30\n50:50\n70:75\n85:95\n95:100");
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!selectedId || !isOnline) return;
    const result = await call<FanStatus>("fan.status");
    if (result.ok && result.data) {
      setStatus(result.data);
      if (result.data.mode) setMode(result.data.mode);
    }
  }, [call, selectedId, isOnline]);

  useEffect(() => {
    setStatus(null);
    setMessage(null);
  }, [selectedId]);

  useEffect(() => {
    void load();
    if (!isOnline) return;
    const timer = setInterval(() => void load(), 5000);
    return () => clearInterval(timer);
  }, [load, isOnline]);

  const applyMode = async (selectedMode: string) => {
    setMessage(null);
    const payload: Record<string, unknown> = { mode: selectedMode };
    if (selectedMode === "custom") payload.profile = profileName;
    const result = await call("fan.set_mode", payload);
    if (result.ok) {
      setMessage(t("fan.applied"));
      await load();
    }
  };

  const saveProfile = async () => {
    setMessage(null);
    const curve = curveText
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean)
      .map((line) => line.split(/[:,\s]+/).map(Number))
      .filter((pair) => pair.length === 2 && pair.every((n) => !Number.isNaN(n)));
    const result = await call("fan.set_profile", { name: profileName.trim() || "custom", curve });
    if (result.ok) {
      setMessage(t("fan.saved"));
      await load();
    }
  };

  if (!selectedDevice) {
    return (
      <>
        <PageHeader title={t("fan.title")} subtitle={t("fan.subtitle")} />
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
      <PageHeader
        title={t("fan.title")}
        subtitle={t("fan.subtitle")}
        actions={
          <>
            {status && <Badge tone={status.controllable ? "success" : "warning"}>{status.controllable ? t("fan.controlReady") : t("fan.noControl")}</Badge>}
            <button type="button" className="btn btn-sm" onClick={() => void load()} disabled={!isOnline || busy !== null}>{t("refresh")}</button>
          </>
        }
      />
      <ErrorBanner message={error ? `${errorLabel(error)} (${error})` : null} />
      {!isOnline && <div className="alert alert-warning">⚠️ {t("dashboard.offlineHint")}</div>}
      {!status && isOnline && <GlassCard><Spinner label={t("loading")} /></GlassCard>}

      {status && (
        <>
          {!status.controllable && (
            <div className="alert alert-warning">
              {t("fan.noControl")}
              {status.lhm_error && <div className="metric-sub"><code>{status.lhm_error}</code> · {errorLabel(status.lhm_error)}</div>}
            </div>
          )}
          {status.last_error && <div className="alert alert-warning">{errorLabel(status.last_error)}</div>}
          {message && <div className="alert alert-success">{message}</div>}

          <div className="split">
            <div className="stack">
              <GlassCard title={t("hardware.fans")}>
                {status.fans.length === 0 ? (
                  <p className="metric-sub">{t("unavailable")}</p>
                ) : (
                  <div className="table-wrap">
                    <table className="table">
                      <thead><tr><th>{t("hardware.name")}</th><th>{t("fan.rpm")}</th><th>{t("fan.controllable")}</th></tr></thead>
                      <tbody>
                        {status.fans.map((fan) => (
                          <tr key={`${fan.hardware}-${fan.name}`}>
                            <td>{fan.name}<div className="metric-sub">{fan.hardware}</div></td>
                            <td>{fan.rpm === null ? t("unavailable") : `${formatNumber(fan.rpm)} RPM`}</td>
                            <td>{fan.controllable ? <Badge tone="success">{t("hardware.control")}</Badge> : <Badge tone="muted">{t("fan.readonly")}</Badge>}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {status.control_channels.length > 0 && (
                  <>
                    <div className="metric-label" style={{ margin: "12px 0 6px" }}>{t("fan.channels")}</div>
                    <div className="row">
                      {status.control_channels.map((channel) => (
                        <Badge key={channel.hardware} tone="primary">{channel.hardware} · {channel.channels}</Badge>
                      ))}
                    </div>
                  </>
                )}
              </GlassCard>

              <GlassCard title={t("fan.mode")} actions={status.applied_percent !== null ? <Badge tone="primary">{status.applied_percent}%</Badge> : undefined}>
                <div className="row">
                  {status.modes.map((item) => (
                    <button
                      key={item}
                      type="button"
                      className={`btn btn-sm ${mode === item ? "btn-primary" : ""}`}
                      onClick={() => setMode(item)}
                    >
                      {t(MODE_KEYS[item] || item)}
                    </button>
                  ))}
                </div>
                {mode === "custom" && (
                  <div className="stack" style={{ marginTop: 12 }}>
                    <Field label={t("fan.custom")}>
                      <select className="input select" value={profileName} onChange={(event) => setProfileName(event.target.value)}>
                        {Object.keys(status.profiles).length === 0 && <option value="custom">custom</option>}
                        {Object.keys(status.profiles).map((name) => <option key={name} value={name}>{name}</option>)}
                      </select>
                    </Field>
                    <p className="metric-sub">{t("fan.curveHint")}</p>
                  </div>
                )}
                <div className="row" style={{ marginTop: 12 }}>
                  <button type="button" className="btn btn-primary" onClick={() => void applyMode(mode)} disabled={!isOnline || busy !== null || !status.controllable}>
                    {t("fan.applyMode")}
                  </button>
                </div>
              </GlassCard>
            </div>

            <div className="stack">
              <GlassCard title={t("fan.custom")}>
                <div className="stack">
                  <Field label={t("fan.customName")}>
                    <input className="input" value={profileName} onChange={(event) => setProfileName(event.target.value)} maxLength={40} />
                  </Field>
                  <Field label={t("fan.curve")} hint={t("fan.curveHint")}>
                    <textarea className="input" value={curveText} onChange={(event) => setCurveText(event.target.value)} rows={6} spellCheck={false} />
                  </Field>
                  <button type="button" className="btn" onClick={() => void saveProfile()} disabled={!isOnline || busy !== null}>{t("fan.saveProfile")}</button>
                </div>
              </GlassCard>
              <GlassCard title={t("fan.profiles")}>
                {Object.keys(status.profiles).length === 0 ? (
                  <p className="metric-sub">{t("none")}</p>
                ) : (
                  <div className="list">
                    {Object.entries(status.profiles).map(([name, curve]) => (
                      <div className="list-item" key={name}>
                        <div className="list-main">
                          <strong>{name}</strong>
                          <small>{curve.map(([temp, pct]) => `${temp}°C → ${pct}%`).join(" · ")}</small>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </GlassCard>
            </div>
          </div>
        </>
      )}
    </>
  );
}
