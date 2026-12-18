"use client";

import { useId } from "react";
import { useI18n, useRealtime } from "@/components/Providers";
import type { CommandResult } from "@/lib/types";

export function GlassCard({
  children,
  className = "",
  title,
  subtitle,
  actions,
}: {
  children?: React.ReactNode;
  className?: string;
  title?: React.ReactNode;
  subtitle?: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <section className={`glass card ${className}`}>
      {(title || actions) && (
        <header className="card-head">
          <div>
            {title && <h2 className="card-title">{title}</h2>}
            {subtitle && <p className="card-subtitle">{subtitle}</p>}
          </div>
          {actions && <div className="card-actions">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: React.ReactNode }) {
  return (
    <header className="page-header page-enter">
      <div>
        <h1 className="page-title">{title}</h1>
        {subtitle && <p className="page-subtitle">{subtitle}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function Badge({
  children,
  tone = "muted",
}: {
  children: React.ReactNode;
  tone?: "primary" | "success" | "warning" | "danger" | "muted";
}) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export function Progress({ value, tone = "primary" }: { value: number | null; tone?: "primary" | "warning" | "danger" }) {
  if (value === null) return <div className="progress progress-empty" />;
  const pct = Math.max(0, Math.min(100, value));
  return (
    <div className="progress" role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}>
      <div className={`progress-fill progress-${tone}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

export function MetricCard({
  label,
  value,
  unit,
  sub,
  icon,
  progress,
  tone,
}: {
  label: string;
  value: string | null;
  unit?: string;
  sub?: React.ReactNode;
  icon?: string;
  progress?: number | null;
  tone?: "primary" | "warning" | "danger";
}) {
  const { t } = useI18n();
  return (
    <div className="glass metric-card hover-lift">
      <div className="metric-top">
        <span className="metric-label">{label}</span>
        {icon && <span className="metric-icon" aria-hidden="true">{icon}</span>}
      </div>
      <div className={`metric-value ${value === null ? "metric-unavailable" : ""}`}>
        {value === null ? t("unavailable") : value}
        {value !== null && unit && <span className="metric-unit">{unit}</span>}
      </div>
      {typeof progress === "number" && <Progress value={progress} tone={tone || (progress >= 90 ? "danger" : progress >= 75 ? "warning" : "primary")} />}
      {progress === null && <div className="progress progress-empty" />}
      {sub && <div className="metric-sub">{sub}</div>}
    </div>
  );
}

export function Sparkline({ values, height = 56, color = "var(--primary)" }: { values: (number | null)[]; height?: number; color?: string }) {
  const gradientId = useId().replace(/:/g, "");
  const points: { x: number; y: number }[] = [];
  const total = Math.max(values.length - 1, 1);
  values.forEach((value, index) => {
    if (value === null || Number.isNaN(Number(value))) return;
    const clamped = Math.max(0, Math.min(100, Number(value)));
    points.push({ x: (index / total) * 100, y: 34 - (clamped / 100) * 32 });
  });
  if (points.length < 2) return <div className="chart-empty">—</div>;
  const line = points.map((p) => `${p.x.toFixed(2)},${p.y.toFixed(2)}`).join(" ");
  const area = `0,36 ${line} 100,36`;
  return (
    <svg className="sparkline" viewBox="0 0 100 36" preserveAspectRatio="none" style={{ height }} role="img" aria-label="chart">
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity="0.4" />
          <stop offset="100%" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      <polygon points={area} fill={`url(#${gradientId})`} />
      <polyline points={line} fill="none" stroke={color} strokeWidth="1.8" vectorEffect="non-scaling-stroke" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (value: boolean) => void; label?: string }) {
  return (
    <label className="toggle-row">
      <input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} />
      <span className="toggle-track" aria-hidden="true">
        <span className="toggle-thumb" />
      </span>
      {label && <span>{label}</span>}
    </label>
  );
}

export function ErrorBanner({ message }: { message?: string | null }) {
  const { t } = useI18n();
  if (!message) return null;
  const known: Record<string, string> = {
    device_offline: "The computer is offline.",
    no_device_selected: "Select a computer first.",
    server_unreachable: "The PCly server is not reachable.",
    device_not_found: "Device not found or not yours.",
  };
  return (
    <div className="alert alert-danger" role="alert">
      {known[message] ? <>{known[message]} <code>{message}</code></> : <><span>{t("error")}:</span> <code>{message}</code></>}
    </div>
  );
}

export function Modal({
  open,
  title,
  onClose,
  children,
  footer,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: React.ReactNode;
  footer?: React.ReactNode;
}) {
  if (!open) return null;
  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="modal glass-strong" onClick={(event) => event.stopPropagation()}>
        <div className="modal-head">
          <h3>{title}</h3>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="close">✕</button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

export function EmptyState({ title, text, children }: { title: string; text?: string; children?: React.ReactNode }) {
  return (
    <div className="empty-state">
      <div className="empty-icon" aria-hidden="true">◇</div>
      <h3>{title}</h3>
      {text && <p>{text}</p>}
      {children}
    </div>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <span className="spinner-wrap">
      <span className="spinner" aria-hidden="true" />
      {label && <span>{label}</span>}
    </span>
  );
}

export function useCommand<T = unknown>() {
  const { sendCommand } = useRealtime();
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [data, setData] = React.useState<T | null>(null);

  const run = React.useCallback(
    async (action: string, payload: Record<string, unknown> = {}, deviceId?: string): Promise<CommandResult<T>> => {
      setBusy(true);
      setError(null);
      const result = await sendCommand<T>(action, payload, deviceId);
      if (result.ok) setData((result.data ?? null) as T | null);
      else setError(result.error || "request_failed");
      setBusy(false);
      return result;
    },
    [sendCommand],
  );

  return { run, busy, error, data, setData, setError };
}

import React from "react";

export function errorLabel(code: string | null | undefined): string {
  if (!code) return "";
  const map: Record<string, string> = {
    device_unavailable: "Unavailable",
    fan_control_unavailable: "Fan control is not supported on this computer.",
    openrgb_not_found: "OpenRGB was not found on the computer.",
    openrgb_sdk_unreachable: "OpenRGB SDK server is not reachable.",
    ffmpeg_not_found: "FFmpeg was not found on the computer.",
    encoder_unavailable: "The selected encoder is not available.",
    not_recording: "No recording is running.",
    already_recording: "Recording has already started.",
    not_paused: "Recording is not paused.",
    already_paused: "Recording is already paused.",
    coming_soon: "Coming Soon.",
    confirmation_required: "Confirmation is required.",
    telegram_not_linked: "This account is not linked to Telegram.",
    no_scheduled_shutdown: "There is no scheduled shutdown to cancel.",
    invalid_curve: "The fan curve is not valid.",
    custom_profile_not_found: "Save a custom fan profile first.",
    microphone_unavailable: "No microphone capture device was found.",
    system_audio_unavailable: "No system audio loopback device was found.",
    cpu_temp_unavailable: "CPU temperature is unavailable.",
    requires_admin: "This item needs administrator rights.",
    windows_only: "This action is available on Windows only.",
    path_not_allowed: "That path is outside the PCly folder.",
    file_in_use: "The file is being recorded right now.",
    timeout: "The computer did not answer in time.",
    device_disconnected: "The computer disconnected.",
    unknown_action: "Unsupported action.",
    device_offline: "The computer is offline.",
    no_device_selected: "Select a computer first.",
  };
  return map[code] || code;
}
