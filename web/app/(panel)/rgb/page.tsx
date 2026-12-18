"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useI18n } from "@/components/Providers";
import { useDeviceActions } from "@/components/useDeviceActions";
import { Badge, EmptyState, ErrorBanner, Field, GlassCard, PageHeader, Spinner, errorLabel } from "@/components/ui";
import { formatTime } from "@/lib/format";

type RgbDevice = { id: string; index: number; name: string; backend: string };
type RgbInfo = {
  available: boolean;
  reason?: string;
  backend: { openrgb_path: string | null; asar_aura_detected: boolean; openrgb_available: boolean };
  profile: { color?: string; effect?: string; speed?: number; brightness?: number; power?: boolean };
  devices: RgbDevice[];
  effects?: string[];
};

export default function RgbPage() {
  const { t } = useI18n();
  const { call, busy, error, selectedId, selectedDevice, isOnline } = useDeviceActions();
  const [info, setInfo] = useState<RgbInfo | null>(null);
  const [deviceId, setDeviceId] = useState("");
  const [color, setColor] = useState("#ff7a1a");
  const [effect, setEffect] = useState("static");
  const [speed, setSpeed] = useState(50);
  const [brightness, setBrightness] = useState(100);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!selectedId || !isOnline) return;
    const result = await call<RgbInfo>("rgb.devices");
    if (result.ok && result.data) {
      setInfo(result.data);
      setColor(result.data.profile?.color || "#ff7a1a");
      setEffect(result.data.profile?.effect || "static");
      if (result.data.profile?.speed !== undefined) setSpeed(result.data.profile.speed ?? 50);
      if (result.data.profile?.brightness !== undefined) setBrightness(result.data.profile.brightness ?? 100);
      setDeviceId((prev) => prev || result.data?.devices?.[0]?.id || "");
    }
  }, [call, selectedId, isOnline]);

  useEffect(() => {
    setInfo(null);
    setDeviceId("");
    setMessage(null);
  }, [selectedId]);

  useEffect(() => {
    void load();
  }, [load]);

  const applyColor = async () => {
    setMessage(null);
    const result = await call("rgb.set_color", { device_id: deviceId, color });
    if (result.ok) setMessage(`${t("success")}: ${color}`);
  };
  const applyEffect = async () => {
    setMessage(null);
    const result = await call("rgb.set_effect", { device_id: deviceId, effect, speed, brightness });
    if (result.ok) setMessage(`${t("success")}: ${effect}`);
  };
  const setPower = async (on: boolean) => {
    setMessage(null);
    const result = await call("rgb.power", { on });
    if (result.ok) setMessage(on ? t("rgb.powerOn") : t("rgb.powerOff"));
  };

  if (!selectedDevice) {
    return (
      <>
        <PageHeader title={t("rgb.title")} subtitle={t("rgb.subtitle")} />
        <GlassCard>
          <EmptyState title={t("dashboard.noDeviceTitle")} text={t("dashboard.noDeviceText")}>
            <Link href="/devices" className="btn btn-primary">{t("dashboard.goDevices")}</Link>
          </EmptyState>
        </GlassCard>
      </>
    );
  }

  const effects = info?.effects || ["static", "breathing", "rainbow", "color_cycle", "flashing"];

  return (
    <>
      <PageHeader
        title={t("rgb.title")}
        subtitle={t("rgb.subtitle")}
        actions={<button type="button" className="btn btn-sm" onClick={() => void load()} disabled={!isOnline || busy !== null}>{t("refresh")}</button>}
      />
      <ErrorBanner message={error ? `${errorLabel(error)} (${error})` : null} />
      {!isOnline && <div className="alert alert-warning">⚠️ {t("dashboard.offlineHint")}</div>}
      {!info && isOnline && <GlassCard><Spinner label={t("loading")} /></GlassCard>}

      {info && (
        <div className="split">
          <div className="stack">
            <GlassCard
              title={t("rgb.devices")}
              actions={
                <>
                  <Badge tone={info.backend.openrgb_available ? "success" : "danger"}>
                    {info.backend.openrgb_available ? t("rgb.openrgbFound") : t("rgb.openrgbMissing")}
                  </Badge>
                  <Badge tone={info.backend.asar_aura_detected ? "primary" : "muted"}>
                    {info.backend.asar_aura_detected ? t("rgb.auraDetected") : t("rgb.auraNotDetected")}
                  </Badge>
                </>
              }
            >
              {info.backend.openrgb_path && <p className="metric-sub" style={{ marginBottom: 10 }}>OpenRGB: <code>{info.backend.openrgb_path}</code></p>}
              {!info.available || info.devices.length === 0 ? (
                <div className="alert alert-warning">
                  {t("rgb.noDevices")}
                  {info.reason && <div className="metric-sub" style={{ marginTop: 6 }}><code>{info.reason}</code> · {errorLabel(info.reason)}</div>}
                </div>
              ) : (
                <div className="list">
                  {info.devices.map((device) => (
                    <button
                      type="button"
                      key={device.id}
                      className={`list-item ${deviceId === device.id ? "selected" : ""}`}
                      style={{ cursor: "pointer", borderColor: deviceId === device.id ? "var(--primary)" : undefined, textAlign: "start" }}
                      onClick={() => setDeviceId(device.id)}
                    >
                      <div className="list-main">
                        <strong>{device.name}</strong>
                        <small>{device.backend} · #{device.index}</small>
                      </div>
                      {deviceId === device.id && <Badge tone="primary">✓</Badge>}
                    </button>
                  ))}
                </div>
              )}
            </GlassCard>

            <GlassCard title={t("rgb.profile")} subtitle={formatTime(Date.now())}>
              <div className="row">
                <Badge tone="primary">{t("rgb.color")}: {info.profile?.color || "—"}</Badge>
                <Badge>{t("rgb.effect")}: {info.profile?.effect ? t(`rgb.${info.profile.effect}`) : "—"}</Badge>
                <Badge>{t("rgb.speed")}: {info.profile?.speed ?? "—"}%</Badge>
                <Badge>{t("rgb.brightness")}: {info.profile?.brightness ?? "—"}%</Badge>
                <Badge tone={info.profile?.power === false ? "muted" : "success"}>{info.profile?.power === false ? t("rgb.powerOff") : t("rgb.powerOn")}</Badge>
              </div>
              <p className="metric-sub" style={{ marginTop: 10 }}>{t("rgb.note")}</p>
            </GlassCard>
          </div>

          <GlassCard title={t("rgb.color")} subtitle={t("rgb.effect")}>
            {message && <div className="alert alert-success" style={{ marginBottom: 10 }}>{message}</div>}
            <div className="stack">
              <Field label={t("rgb.color")}>
                <div className="row">
                  <input type="color" value={color} onChange={(event) => setColor(event.target.value)} aria-label={t("rgb.color")} />
                  <input className="input" style={{ maxWidth: 130 }} value={color} onChange={(event) => setColor(event.target.value)} />
                  <button type="button" className="btn btn-primary btn-sm" onClick={() => void applyColor()} disabled={!isOnline || !deviceId || busy !== null}>{t("rgb.applyColor")}</button>
                </div>
              </Field>
              <Field label={t("rgb.effect")}>
                <select className="input select" value={effect} onChange={(event) => setEffect(event.target.value)}>
                  {effects.map((item) => <option key={item} value={item}>{t(`rgb.${item}`) !== `rgb.${item}` ? t(`rgb.${item}`) : item}</option>)}
                </select>
              </Field>
              <label className="field">
                <span className="field-label">{t("rgb.speed")}: {speed}%</span>
                <input type="range" min={0} max={100} value={speed} onChange={(event) => setSpeed(Number(event.target.value))} />
              </label>
              <label className="field">
                <span className="field-label">{t("rgb.brightness")}: {brightness}%</span>
                <input type="range" min={0} max={100} value={brightness} onChange={(event) => setBrightness(Number(event.target.value))} />
              </label>
              <button type="button" className="btn" onClick={() => void applyEffect()} disabled={!isOnline || !deviceId || busy !== null}>{t("rgb.applyEffect")}</button>
              <div className="row">
                <button type="button" className="btn btn-primary" onClick={() => void setPower(true)} disabled={!isOnline || busy !== null}>💡 {t("rgb.powerOn")}</button>
                <button type="button" className="btn btn-danger" onClick={() => void setPower(false)} disabled={!isOnline || busy !== null}>⚫ {t("rgb.powerOff")}</button>
              </div>
              <p className="metric-sub">{t("rgb.note")}</p>
            </div>
          </GlassCard>
        </div>
      )}
    </>
  );
}
