"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useI18n } from "@/components/Providers";
import { useDeviceActions } from "@/components/useDeviceActions";
import { Badge, EmptyState, ErrorBanner, GlassCard, PageHeader, Spinner } from "@/components/ui";
import { formatNumber, formatTime } from "@/lib/format";
import type { HardwareSnapshot } from "@/lib/types";

export default function HardwarePage() {
  const { t } = useI18n();
  const { call, busy, error, selectedId, selectedDevice, isOnline } = useDeviceActions();
  const [snapshot, setSnapshot] = useState<HardwareSnapshot | null>(null);

  const load = useCallback(async () => {
    if (!selectedId || !isOnline) return;
    const result = await call<HardwareSnapshot>("hardware.snapshot");
    if (result.ok && result.data) setSnapshot(result.data);
  }, [call, selectedId, isOnline]);

  useEffect(() => {
    setSnapshot(null);
  }, [selectedId]);

  useEffect(() => {
    void load();
    if (!isOnline) return;
    const timer = setInterval(() => void load(), 6000);
    return () => clearInterval(timer);
  }, [load, isOnline]);

  if (!selectedDevice) {
    return (
      <>
        <PageHeader title={t("hardware.title")} subtitle={t("hardware.subtitle")} />
        <GlassCard>
          <EmptyState title={t("dashboard.noDeviceTitle")} text={t("dashboard.noDeviceText")}>
            <Link href="/devices" className="btn btn-primary">{t("dashboard.goDevices")}</Link>
          </EmptyState>
        </GlassCard>
      </>
    );
  }

  const fmt = (value: number | null | undefined, digits = 0) => (value === null || value === undefined ? t("unavailable") : formatNumber(value, digits) ?? t("unavailable"));

  return (
    <>
      <PageHeader
        title={t("hardware.title")}
        subtitle={t("hardware.subtitle")}
        actions={
          <button type="button" className="btn btn-sm" onClick={() => void load()} disabled={!isOnline || busy !== null}>
            {busy === "hardware.snapshot" ? <Spinner /> : t("refresh")}
          </button>
        }
      />
      <ErrorBanner message={error} />
      {!isOnline && <div className="alert alert-warning">⚠️ {t("dashboard.offlineHint")}</div>}
      {!snapshot && isOnline && (
        <GlassCard><Spinner label={t("loading")} /></GlassCard>
      )}

      {snapshot && (
        <>
          <GlassCard
            title={t("hardware.sources")}
            subtitle={snapshot.hostname + " · " + snapshot.os}
            actions={<Badge tone={snapshot.sources.librehardwaremonitor ? "success" : "warning"}>{snapshot.sources.librehardwaremonitor ? t("hardware.lhmInstalled") : t("hardware.lhmMissing")}</Badge>}
          >
            <dl className="kv">
              <dt>psutil</dt><dd>{t("success")}</dd>
              <dt>LibreHardwareMonitor</dt>
              <dd>{snapshot.sources.librehardwaremonitor ? t("hardware.lhmInstalled") : t("hardware.lhmMissing")}</dd>
              {snapshot.sources.lhm_error && (<><dt>{t("hardware.lhmError")}</dt><dd><code>{snapshot.sources.lhm_error}</code></dd></>)}
              <dt>{t("dashboard.cpuTemp")}</dt><dd>{fmt(snapshot.metrics.cpu_temp as number | null)} °C</dd>
              <dt>{t("dashboard.gpuUsage")}</dt><dd>{fmt(snapshot.metrics.gpu_usage as number | null)} %</dd>
              <dt>{t("dashboard.fanSpeed")}</dt><dd>{fmt(snapshot.metrics.fan_rpm as number | null)} RPM</dd>
            </dl>
          </GlassCard>

          <div className="grid grid-3">
            <GlassCard title={t("hardware.cpu")}>
              <dl className="kv">
                <dt>{t("hardware.name")}</dt><dd>{snapshot.cpu.name || t("unavailable")}</dd>
                <dt>{t("hardware.cores")}</dt><dd>{snapshot.cpu.cores ?? "—"} / {snapshot.cpu.threads ?? "—"}</dd>
                <dt>{t("hardware.usage")}</dt><dd>{fmt(snapshot.cpu.usage_pct)} %</dd>
                <dt>{t("hardware.temp")}</dt><dd>{fmt(snapshot.cpu.temp_c)} °C</dd>
                <dt>{t("hardware.clock")}</dt><dd>{fmt(snapshot.cpu.clock_mhz)} MHz</dd>
                <dt>{t("hardware.power")}</dt><dd>{fmt(snapshot.cpu.power_w, 1)} W</dd>
              </dl>
            </GlassCard>
            <GlassCard title={t("hardware.gpu")}>
              <dl className="kv">
                <dt>{t("hardware.name")}</dt><dd>{snapshot.gpu.name || t("unavailable")}</dd>
                <dt>{t("hardware.usage")}</dt><dd>{fmt(snapshot.gpu.usage_pct)} %</dd>
                <dt>{t("hardware.temp")}</dt><dd>{fmt(snapshot.gpu.temp_c)} °C</dd>
                <dt>{t("hardware.clock")}</dt><dd>{fmt(snapshot.gpu.clock_mhz)} MHz</dd>
                <dt>{t("dashboard.vram")}</dt><dd>{snapshot.gpu.vram_total_mb ? `${fmt(snapshot.gpu.vram_used_mb)} / ${fmt(snapshot.gpu.vram_total_mb)} MB` : fmt(snapshot.gpu.vram_used_mb) + " MB"}</dd>
                <dt>{t("hardware.power")}</dt><dd>{fmt(snapshot.gpu.power_w, 1)} W</dd>
                <dt>{t("hardware.control")}</dt><dd>{snapshot.gpu.control_available ? t("yes") : t("unavailable")}</dd>
              </dl>
            </GlassCard>
            <GlassCard title={t("hardware.memory")}>
              <dl className="kv">
                <dt>{t("hardware.used")}</dt><dd>{fmt(snapshot.ram.used_gb, 1)} GB</dd>
                <dt>{t("hardware.total")}</dt><dd>{fmt(snapshot.ram.total_gb, 1)} GB</dd>
                <dt>{t("hardware.usage")}</dt><dd>{fmt(snapshot.ram.usage_pct)} %</dd>
                <dt>{t("dashboard.diskUsage")}</dt><dd>{fmt(snapshot.metrics.disk_usage as number | null)} %</dd>
                <dt>{t("hardware.health")}</dt><dd>{fmt(snapshot.metrics.disk_health as number | null)} %</dd>
              </dl>
            </GlassCard>
          </div>

          <div className="grid grid-2">
            <GlassCard title={t("hardware.disks")}>
              {snapshot.disks.length === 0 ? (
                <p className="metric-sub">{t("unavailable")}</p>
              ) : (
                <div className="table-wrap">
                  <table className="table">
                    <thead><tr><th>{t("hardware.name")}</th><th>{t("hardware.used")}</th><th>{t("hardware.total")}</th><th>{t("hardware.usage")}</th><th>{t("hardware.health")}</th></tr></thead>
                    <tbody>
                      {snapshot.disks.map((disk) => (
                        <tr key={disk.device}>
                          <td>{disk.device} <small className="metric-sub">{disk.fstype}</small></td>
                          <td>{fmt(disk.used_gb, 1)} GB</td>
                          <td>{fmt(disk.total_gb, 1)} GB</td>
                          <td>{fmt(disk.usage_pct)} %</td>
                          <td>{fmt(disk.health)} %</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </GlassCard>
            <GlassCard title={t("hardware.fans")}>
              {snapshot.fans.length === 0 ? (
                <p className="metric-sub">{t("unavailable")}</p>
              ) : (
                <div className="list">
                  {snapshot.fans.map((fan) => (
                    <div className="list-item" key={`${fan.hardware}-${fan.name}`}>
                      <div className="list-main">
                        <strong>{fan.name}</strong>
                        <small>{fan.hardware}</small>
                      </div>
                      <span className="row">
                        <Badge>{fmt(fan.rpm)} RPM</Badge>
                        <Badge tone={fan.controllable ? "success" : "muted"}>{fan.controllable ? t("hardware.control") : t("hardware.readOnly")}</Badge>
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </GlassCard>
          </div>

          <GlassCard title={t("hardware.sensors")} subtitle={formatTime(snapshot.timestamp)}>
            {snapshot.sensors.length === 0 ? (
              <p className="metric-sub">{t("hardware.noSensors")}</p>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr><th>{t("hardware.name")}</th><th>Type</th><th>{t("hardware.temp")}/{t("hardware.usage")}</th><th>Unit</th><th>Hardware</th></tr>
                  </thead>
                  <tbody>
                    {snapshot.sensors.map((sensor, index) => (
                      <tr key={`${sensor.hardware}-${sensor.name}-${index}`}>
                        <td>{sensor.name}</td>
                        <td>{sensor.category}</td>
                        <td>{formatNumber(sensor.value, 2)}</td>
                        <td>{sensor.unit}</td>
                        <td>{sensor.hardware}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </GlassCard>
        </>
      )}
    </>
  );
}
