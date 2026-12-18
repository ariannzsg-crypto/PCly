"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useI18n } from "@/components/Providers";
import { useDeviceActions } from "@/components/useDeviceActions";
import { Badge, EmptyState, ErrorBanner, GlassCard, PageHeader, Spinner } from "@/components/ui";
import { formatNumber } from "@/lib/format";

type GpuStatus = {
  gpu: {
    name: string | null;
    usage_pct: number | null;
    temp_c: number | null;
    clock_mhz: number | null;
    mem_clock_mhz: number | null;
    power_w: number | null;
    vram_used_mb: number | null;
    vram_total_mb: number | null;
    control_available: boolean;
  };
  tuning: { enabled: boolean; status: string; features: string[]; notice: string };
};

const FEATURE_KEYS: Record<string, string> = {
  "GPU Overclock": "gpu.overclock",
  "Memory Clock": "gpu.memClock",
  "Voltage Control": "gpu.voltage",
  "Power Limit": "gpu.powerLimit",
  Undervolt: "gpu.undervolt",
  "Stability Test": "gpu.stability",
  "Restore Default Settings": "gpu.restore",
};

export default function GpuPage() {
  const { t } = useI18n();
  const { call, busy, error, selectedId, selectedDevice, isOnline } = useDeviceActions();
  const [status, setStatus] = useState<GpuStatus | null>(null);

  const load = useCallback(async () => {
    if (!selectedId || !isOnline) return;
    const result = await call<GpuStatus>("gpu.status");
    if (result.ok && result.data) setStatus(result.data);
  }, [call, selectedId, isOnline]);

  useEffect(() => {
    setStatus(null);
  }, [selectedId]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!selectedDevice) {
    return (
      <>
        <PageHeader title={t("gpu.title")} subtitle={t("gpu.subtitle")} />
        <GlassCard>
          <EmptyState title={t("dashboard.noDeviceTitle")} text={t("dashboard.noDeviceText")}>
            <Link href="/devices" className="btn btn-primary">{t("dashboard.goDevices")}</Link>
          </EmptyState>
        </GlassCard>
      </>
    );
  }

  const fmt = (value: number | null | undefined, unit = "", digits = 0) =>
    value === null || value === undefined ? t("unavailable") : `${formatNumber(value, digits)}${unit ? ` ${unit}` : ""}`;

  return (
    <>
      <PageHeader
        title={t("gpu.title")}
        subtitle={t("gpu.subtitle")}
        actions={<Badge tone="warning">{t("comingSoon")}</Badge>}
      />
      <ErrorBanner message={error} />
      <div className="alert alert-warning">⚠️ {t("gpu.warning")}</div>
      {!isOnline && <div className="alert alert-warning">⚠️ {t("dashboard.offlineHint")}</div>}
      {!status && isOnline && <GlassCard><Spinner label={t("loading")} /></GlassCard>}
      {!isOnline && !status && (
        <GlassCard>
          <div className="row">
            <Badge tone="warning">{t("comingSoon")}</Badge>
            <span>{t("gpu.subtitle")}</span>
          </div>
        </GlassCard>
      )}

      {status && (
        <div className="split">
          <GlassCard title={t("gpu.info")}>
            <dl className="kv">
              <dt>{t("gpu.name")}</dt><dd>{status.gpu.name || t("unavailable")}</dd>
              <dt>{t("gpu.usage")}</dt><dd>{fmt(status.gpu.usage_pct, "%")}</dd>
              <dt>{t("gpu.temp")}</dt><dd>{fmt(status.gpu.temp_c, "°C")}</dd>
              <dt>{t("hardware.clock")}</dt><dd>{fmt(status.gpu.clock_mhz, "MHz")}</dd>
              <dt>{t("gpu.memClock")}</dt><dd>{fmt(status.gpu.mem_clock_mhz, "MHz")}</dd>
              <dt>{t("gpu.power")}</dt><dd>{fmt(status.gpu.power_w, "W", 1)}</dd>
              <dt>{t("gpu.vram")}</dt>
              <dd>{status.gpu.vram_total_mb ? `${formatNumber(status.gpu.vram_used_mb)} / ${formatNumber(status.gpu.vram_total_mb)} MB` : fmt(status.gpu.vram_used_mb, "MB")}</dd>
            </dl>
          </GlassCard>

          <GlassCard
            title={t("nav.gpu")}
            actions={<Badge tone="warning">{t("comingSoon")}</Badge>}
            subtitle={status.tuning.notice}
          >
            <div className="list">
              {status.tuning.features.map((feature) => (
                <div className="list-item" key={feature} style={{ opacity: 0.78 }}>
                  <div className="list-main">
                    <strong>{t(FEATURE_KEYS[feature] || feature)}</strong>
                    <small>{feature}</small>
                  </div>
                  <button type="button" className="btn btn-sm" disabled>{t("comingSoon")}</button>
                </div>
              ))}
            </div>
          </GlassCard>
        </div>
      )}
    </>
  );
}
