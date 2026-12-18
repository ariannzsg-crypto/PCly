"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useI18n, useRealtime } from "@/components/Providers";
import { Badge, EmptyState, GlassCard, MetricCard, PageHeader, Sparkline } from "@/components/ui";
import { formatNumber, formatUptime } from "@/lib/format";
import type { Telemetry } from "@/lib/types";

function toNumber(value: unknown): number | null {
  if (value === null || value === undefined || typeof value === "boolean") return null;
  const n = Number(value);
  return Number.isNaN(n) ? null : n;
}

export default function DashboardPage() {
  const { t } = useI18n();
  const { selectedId, selectedDevice, telemetry, online, wsConnected, liveNotifications } = useRealtime();
  const snap: Telemetry = (selectedId && telemetry[selectedId]) || {};
  const isOnline = selectedId ? Boolean(online[selectedId]) : false;
  const hasData = Object.keys(snap).length > 0;

  const [history, setHistory] = useState<{ cpu: (number | null)[]; ram: (number | null)[]; net: (number | null)[] }>({
    cpu: [],
    ram: [],
    net: [],
  });
  const [updatedAt, setUpdatedAt] = useState<number | null>(null);

  useEffect(() => {
    setHistory({ cpu: [], ram: [], net: [] });
    setUpdatedAt(null);
  }, [selectedId]);

  useEffect(() => {
    if (!selectedId) return;
    const current = telemetry[selectedId];
    if (!current) return;
    setHistory((prev) => ({
      cpu: [...prev.cpu, toNumber(current.cpu_usage)].slice(-48),
      ram: [...prev.ram, toNumber(current.ram_usage)].slice(-48),
      net: [...prev.net, toNumber(current.net_down)].slice(-48),
    }));
    setUpdatedAt(Date.now());
  }, [telemetry, selectedId]);

  if (!selectedId || !selectedDevice) {
    return (
      <>
        <PageHeader title={t("dashboard.title")} subtitle={t("dashboard.subtitle")} />
        <GlassCard>
          <EmptyState title={t("dashboard.noDeviceTitle")} text={t("dashboard.noDeviceText")}>
            <Link href="/devices" className="btn btn-primary">{t("dashboard.goDevices")}</Link>
          </EmptyState>
        </GlassCard>
      </>
    );
  }

  const cpuUsage = toNumber(snap.cpu_usage);
  const gpuUsage = toNumber(snap.gpu_usage);
  const ramUsage = toNumber(snap.ram_usage);
  const diskUsage = toNumber(snap.disk_usage);
  const cpuTemp = toNumber(snap.cpu_temp);
  const gpuTemp = toNumber(snap.gpu_temp);
  const cpuPower = toNumber(snap.cpu_power);
  const gpuPower = toNumber(snap.gpu_power);
  const power = cpuPower !== null || gpuPower !== null ? (cpuPower || 0) + (gpuPower || 0) : null;
  const netDown = toNumber(snap.net_down);
  const netUp = toNumber(snap.net_up);
  const ping = toNumber(snap.ping_ms);
  const fps = toNumber(snap.fps);
  const recording = snap.recording === true;

  const fmt = (value: number | null, digits = 0) => formatNumber(value, digits);
  const usageTone = (value: number | null) => (value === null ? undefined : value >= 90 ? "danger" as const : value >= 75 ? "warning" as const : "primary" as const);

  return (
    <>
      <PageHeader
        title={t("dashboard.title")}
        subtitle={t("dashboard.subtitle")}
        actions={
          liveNotifications.length > 0 ? (
            <Link href="/notifications" className="btn btn-sm">
              🔔 <Badge tone="danger">{liveNotifications.length}</Badge>
            </Link>
          ) : null
        }
      />

      <section className="glass hero page-enter">
        <div>
          <div className="row" style={{ marginBottom: 8 }}>
            <Badge tone={isOnline ? "success" : "muted"}>
              <span className={`status-dot ${isOnline ? "on" : "off"}`} />
              {isOnline ? t("online") : t("offline")}
            </Badge>
            <Badge tone={wsConnected ? "primary" : "muted"}>{wsConnected ? t("dashboard.live") : t("dashboard.connecting")}</Badge>
            {recording && <Badge tone="danger">● {t("dashboard.recordingOn")}</Badge>}
          </div>
          <h2>{selectedDevice.name}</h2>
          <p>{selectedDevice.os_info || t("tagline")}</p>
        </div>
        <div className="hero-status">
          <div className="row">
            <Badge tone={recording ? "danger" : "muted"}>{t("dashboard.recording")}: {recording ? t("dashboard.recordingOn") : t("dashboard.recordingOff")}</Badge>
          </div>
          {updatedAt && (
            <span className="metric-sub">
              {new Date(updatedAt).toLocaleTimeString()} · {t("dashboard.device")}: {selectedDevice.name}
            </span>
          )}
        </div>
      </section>

      {!isOnline && hasData && (
        <div className="alert alert-warning">⚠️ {t("dashboard.offlineHint")}</div>
      )}
      {!hasData && (
        <div className="alert">{isOnline ? t("dashboard.waiting") : t("dashboard.noTelemetry")}</div>
      )}

      <div className="metric-grid stagger">
        <MetricCard label={t("dashboard.cpuUsage")} value={fmt(cpuUsage)} unit="%" icon="◈" progress={cpuUsage} tone={usageTone(cpuUsage)} />
        <MetricCard label={t("dashboard.gpuUsage")} value={fmt(gpuUsage)} unit="%" icon="◆" progress={gpuUsage} tone={usageTone(gpuUsage)} />
        <MetricCard
          label={t("dashboard.ramUsage")}
          value={fmt(ramUsage)}
          unit="%"
          icon="▤"
          progress={ramUsage}
          tone={usageTone(ramUsage)}
          sub={toNumber(snap.ram_used) !== null ? `${fmt(toNumber(snap.ram_used), 1)} / ${fmt(toNumber(snap.ram_total), 1)} GB` : undefined}
        />
        <MetricCard
          label={t("dashboard.diskUsage")}
          value={fmt(diskUsage)}
          unit="%"
          icon="▥"
          progress={diskUsage}
          tone={usageTone(diskUsage)}
          sub={toNumber(snap.disk_used) !== null ? `${fmt(toNumber(snap.disk_used), 1)} / ${fmt(toNumber(snap.disk_total), 1)} GB` : undefined}
        />
        <MetricCard label={t("dashboard.cpuTemp")} value={fmt(cpuTemp)} unit="°C" icon="🌡" progress={null} tone={cpuTemp !== null && cpuTemp >= 90 ? "danger" : cpuTemp !== null && cpuTemp >= 80 ? "warning" : "primary"} />
        <MetricCard label={t("dashboard.gpuTemp")} value={fmt(gpuTemp)} unit="°C" icon="🌡" progress={null} tone={gpuTemp !== null && gpuTemp >= 85 ? "danger" : gpuTemp !== null && gpuTemp >= 75 ? "warning" : "primary"} />
        <MetricCard label={t("dashboard.cpuClock")} value={fmt(toNumber(snap.cpu_clock))} unit="MHz" icon="⚡" progress={null} />
        <MetricCard label={t("dashboard.gpuClock")} value={fmt(toNumber(snap.gpu_clock))} unit="MHz" icon="⚡" progress={null} />
        <MetricCard label={t("dashboard.fanSpeed")} value={fmt(toNumber(snap.fan_rpm))} unit="RPM" icon="✻" progress={null} />
        <MetricCard
          label={t("dashboard.power")}
          value={fmt(power, 1)}
          unit="W"
          icon="ϟ"
          progress={null}
          sub={cpuPower !== null || gpuPower !== null ? `CPU ${fmt(cpuPower, 1)} W · GPU ${fmt(gpuPower, 1)} W` : undefined}
        />
        <MetricCard
          label={t("dashboard.network")}
          value={fmt(netDown)}
          unit="Kbit/s ↓"
          icon="◎"
          progress={null}
          sub={`↑ ${fmt(netUp)} Kbit/s`}
        />
        <MetricCard label={t("dashboard.ping")} value={fmt(ping, 1)} unit="ms" icon="◎" progress={null} />
        <MetricCard label={t("dashboard.fps")} value={fmt(fps)} unit="FPS" icon="▶" progress={null} />
        <MetricCard
          label={t("dashboard.vram")}
          value={fmt(toNumber(snap.gpu_vram_used))}
          unit={toNumber(snap.gpu_vram_total) !== null ? `/ ${fmt(toNumber(snap.gpu_vram_total))} MB` : "MB"}
          icon="▣"
          progress={null}
        />
        <MetricCard label={t("dashboard.uptime")} value={toNumber(snap.uptime_s) !== null ? formatUptime(toNumber(snap.uptime_s)) : null} icon="◷" progress={null} />
        <MetricCard
          label={t("dashboard.recording")}
          value={hasData ? (recording ? t("dashboard.recordingOn") : t("dashboard.recordingOff")) : null}
          icon="●"
          progress={null}
        />
      </div>

      <div className="grid grid-2">
        <GlassCard title={t("dashboard.trend")} subtitle="CPU / RAM">
          {history.cpu.filter((v) => v !== null).length < 2 ? (
            <p className="metric-sub">{t("dashboard.waiting")}</p>
          ) : (
            <div className="stack" style={{ gap: 10 }}>
              <div>
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <span className="metric-label">CPU %</span>
                  <span className="metric-label">{fmt(cpuUsage)}%</span>
                </div>
                <Sparkline values={history.cpu} color="var(--primary)" />
              </div>
              <div>
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <span className="metric-label">RAM %</span>
                  <span className="metric-label">{fmt(ramUsage)}%</span>
                </div>
                <Sparkline values={history.ram} color="var(--accent)" />
              </div>
            </div>
          )}
        </GlassCard>
        <GlassCard title={`${t("dashboard.network")} · ${t("dashboard.download")}`} subtitle="Kbit/s">
          {history.net.filter((v) => v !== null).length < 2 ? (
            <p className="metric-sub">{t("dashboard.waiting")}</p>
          ) : (
            <div>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <span className="metric-label">↓ {fmt(netDown)} Kbit/s</span>
                <span className="metric-label">↑ {fmt(netUp)} Kbit/s</span>
              </div>
              <Sparkline values={history.net} color="var(--primary)" height={80} />
            </div>
          )}
        </GlassCard>
      </div>
    </>
  );
}
