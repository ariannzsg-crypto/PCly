"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useI18n, useRealtime } from "@/components/Providers";
import { useDeviceActions } from "@/components/useDeviceActions";
import { Badge, EmptyState, ErrorBanner, Field, GlassCard, PageHeader, Spinner, Toggle, errorLabel } from "@/components/ui";
import { formatBytes, formatNumber, formatTime } from "@/lib/format";

type Capabilities = {
  ffmpeg: string | null;
  ffmpeg_available: boolean;
  encoders: Record<string, boolean>;
  audio_devices: string[];
  resolutions: string[];
  fps_options: number[];
  instant_replay: string;
};

type StartResult = {
  path: string;
  file_name: string;
  resolution: string;
  fps: number;
  bitrate_kbps: number;
  encoder: string;
  audio_device: string | null;
  warnings: string[];
};

type RecordingEntry = {
  path: string;
  name: string;
  kind: string;
  size_bytes: number;
  modified: number;
  mime: string;
};

type ListResult = { recordings: RecordingEntry[]; screenshots: RecordingEntry[]; output_dir: string };

export default function RecordingPage() {
  const { t } = useI18n();
  const { call, busy, error, setError, selectedId, selectedDevice, isOnline } = useDeviceActions();
  const { telemetry } = useRealtime();
  const snap = selectedId ? telemetry[selectedId] || {} : {};
  const serverRecording = snap.recording === true;

  const [caps, setCaps] = useState<Capabilities | null>(null);
  const [recording, setRecording] = useState(false);
  const [paused, setPaused] = useState(false);
  const [startResult, setStartResult] = useState<StartResult | null>(null);
  const [stopMsg, setStopMsg] = useState<string | null>(null);
  const [list, setList] = useState<ListResult | null>(null);

  const [resolution, setResolution] = useState("1080p");
  const [fps, setFps] = useState(60);
  const [bitrate, setBitrate] = useState(12000);
  const [encoder, setEncoder] = useState("auto");
  const [systemAudio, setSystemAudio] = useState(true);
  const [microphone, setMicrophone] = useState(false);
  const [systemAudioDevice, setSystemAudioDevice] = useState("");
  const [microphoneDevice, setMicrophoneDevice] = useState("");

  const loadList = useCallback(async () => {
    if (!selectedId || !isOnline) return;
    const result = await call<ListResult>("recording.list");
    if (result.ok && result.data) setList(result.data);
  }, [call, selectedId, isOnline]);

  const loadCaps = useCallback(async () => {
    if (!selectedId || !isOnline) return;
    const result = await call<Capabilities>("recording.capabilities");
    if (result.ok && result.data) setCaps(result.data);
  }, [call, selectedId, isOnline]);

  useEffect(() => {
    setCaps(null);
    setList(null);
    setStartResult(null);
    setStopMsg(null);
    setRecording(false);
    setPaused(false);
  }, [selectedId]);

  useEffect(() => {
    setRecording(serverRecording);
    if (!serverRecording) setPaused(false);
  }, [serverRecording]);

  useEffect(() => {
    void loadCaps();
    void loadList();
  }, [loadCaps, loadList]);

  const startRecording = async () => {
    setStopMsg(null);
    const payload: Record<string, unknown> = {
      resolution,
      fps,
      bitrate_kbps: Number(bitrate) || 12000,
      encoder,
      record_system_audio: systemAudio,
      record_microphone: microphone,
    };
    if (systemAudioDevice) payload.system_audio_device = systemAudioDevice;
    if (microphoneDevice) payload.microphone_device = microphoneDevice;
    const result = await call<StartResult>("recording.start", payload);
    if (result.ok && result.data) {
      setStartResult(result.data);
      if (result.data.fps) setFps(result.data.fps);
      setRecording(true);
      setPaused(false);
      void loadList();
    }
  };

  const stopRecording = async () => {
    const result = await call<{ file_name: string; duration_s: number; size_bytes: number }>("recording.stop");
    if (result.ok && result.data) {
      setStopMsg(`${result.data.file_name} · ${formatNumber(result.data.duration_s, 1)} s · ${formatBytes(result.data.size_bytes)}`);
      setRecording(false);
      setPaused(false);
      void loadList();
    }
  };

  const pauseRecording = async () => {
    const result = await call("recording.pause");
    if (result.ok) setPaused(true);
  };
  const resumeRecording = async () => {
    const result = await call("recording.resume");
    if (result.ok) setPaused(false);
  };
  const screenshot = async () => {
    const result = await call<{ file_name: string }>("recording.screenshot");
    if (result.ok && result.data) {
      setStopMsg(`${t("recording.screenshotDone")} ${result.data.file_name}`);
      void loadList();
    }
  };

  if (!selectedDevice) {
    return (
      <>
        <PageHeader title={t("recording.title")} subtitle={t("recording.subtitle")} />
        <GlassCard>
          <EmptyState title={t("dashboard.noDeviceTitle")} text={t("dashboard.noDeviceText")}>
            <Link href="/devices" className="btn btn-primary">{t("dashboard.goDevices")}</Link>
          </EmptyState>
        </GlassCard>
      </>
    );
  }

  const stateLabel = !isOnline ? t("offline") : recording ? (paused ? t("recording.pausedState") : t("recording.recordingState")) : t("recording.idleState");

  return (
    <>
      <PageHeader title={t("recording.title")} subtitle={t("recording.subtitle")} />
      <ErrorBanner message={error ? `${errorLabel(error)} (${error})` : null} />
      {!isOnline && <div className="alert alert-warning">⚠️ {t("dashboard.offlineHint")}</div>}

      <div className="split">
        <div className="stack">
          <GlassCard
            title={t("recording.status")}
            actions={<Badge tone={recording ? "danger" : "muted"}>{stateLabel}</Badge>}
          >
            <div className="row">
              <button type="button" className="btn btn-primary" onClick={() => void startRecording()} disabled={!isOnline || recording || busy !== null}>
                ⏺ {t("recording.start")}
              </button>
              {recording && !paused && (
                <button type="button" className="btn" onClick={() => void pauseRecording()} disabled={busy !== null}>⏸ {t("recording.pause")}</button>
              )}
              {recording && paused && (
                <button type="button" className="btn" onClick={() => void resumeRecording()} disabled={busy !== null}>▶ {t("recording.resume")}</button>
              )}
              <button type="button" className="btn btn-danger" onClick={() => void stopRecording()} disabled={!isOnline || !recording || busy !== null}>
                ⏹ {t("recording.stop")}
              </button>
              <button type="button" className="btn" onClick={() => void screenshot()} disabled={!isOnline || busy !== null}>
                📸 {t("recording.screenshot")}
              </button>
              <span className="row" style={{ gap: 6 }}>
                <button type="button" className="btn" disabled title={t("recording.replayNote")}>⏪ {t("recording.replay")}</button>
                <Badge tone="warning">{t("comingSoon")}</Badge>
              </span>
            </div>
            {startResult && (
              <div className="alert alert-success" style={{ marginTop: 12 }}>
                <strong>{startResult.file_name}</strong> · {startResult.encoder} · {startResult.resolution} @ {startResult.fps} fps · {startResult.bitrate_kbps} Kbit/s
                {startResult.audio_device && <div className="metric-sub">🎙 {startResult.audio_device}</div>}
                {startResult.warnings.length > 0 && (
                  <div className="metric-sub">{t("recording.warnings")}: {startResult.warnings.map((code) => errorLabel(code)).join(" · ")}</div>
                )}
              </div>
            )}
            {stopMsg && <div className="alert" style={{ marginTop: 12 }}>{stopMsg}</div>}
            <p className="metric-sub" style={{ marginTop: 12 }}>{t("recording.replayNote")}</p>
          </GlassCard>

          <GlassCard title={t("recording.options")}>
            <div className="grid grid-2">
              <Field label={t("recording.resolution")}>
                <select className="input select" value={resolution} onChange={(event) => setResolution(event.target.value)}>
                  {(caps?.resolutions || ["720p", "1080p", "1440p"]).map((item) => <option key={item} value={item}>{item}</option>)}
                </select>
              </Field>
              <Field label={t("recording.fps")}>
                <select className="input select" value={fps} onChange={(event) => setFps(Number(event.target.value))}>
                  {(caps?.fps_options || [30, 60]).map((item) => <option key={item} value={item}>{item} fps</option>)}
                </select>
              </Field>
              <Field label={t("recording.bitrate")} hint="1,000 – 100,000">
                <input className="input" type="number" min={1000} max={100000} step={500} value={bitrate} onChange={(event) => setBitrate(Number(event.target.value))} />
              </Field>
              <Field label={t("recording.encoder")}>
                <select className="input select" value={encoder} onChange={(event) => setEncoder(event.target.value)}>
                  <option value="auto">{t("recording.encoderAuto")}</option>
                  <option value="h264_amf">h264_amf (AMD)</option>
                  <option value="h264_nvenc">h264_nvenc (NVIDIA)</option>
                  <option value="h264_qsv">h264_qsv (Intel)</option>
                  <option value="libx264">libx264 (CPU)</option>
                </select>
              </Field>
              <Field label={t("recording.systemAudio")}>
                <Toggle checked={systemAudio} onChange={setSystemAudio} label={t("recording.systemAudio")} />
              </Field>
              <Field label={t("recording.microphone")}>
                <Toggle checked={microphone} onChange={setMicrophone} label={t("recording.microphone")} />
              </Field>
              <Field label={`${t("recording.systemAudio")} · ${t("recording.audioDevices")}`}>
                <select className="input select" value={systemAudioDevice} onChange={(event) => setSystemAudioDevice(event.target.value)}>
                  <option value="">{t("recording.encoderAuto")}</option>
                  {(caps?.audio_devices || []).map((device) => <option key={device} value={device}>{device}</option>)}
                </select>
              </Field>
              <Field label={`${t("recording.microphone")} · ${t("recording.audioDevices")}`}>
                <select className="input select" value={microphoneDevice} onChange={(event) => setMicrophoneDevice(event.target.value)}>
                  <option value="">{t("recording.encoderAuto")}</option>
                  {(caps?.audio_devices || []).map((device) => <option key={device} value={device}>{device}</option>)}
                </select>
              </Field>
            </div>
          </GlassCard>
        </div>

        <div className="stack">
          <GlassCard title={t("recording.capabilities")}>
            {!caps && isOnline ? (
              <Spinner label={t("loading")} />
            ) : caps ? (
              <>
                <div className="row" style={{ marginBottom: 10 }}>
                  <Badge tone={caps.ffmpeg_available ? "success" : "danger"}>
                    {caps.ffmpeg_available ? `FFmpeg: ${caps.ffmpeg}` : t("recording.ffmpegMissing")}
                  </Badge>
                </div>
                <div className="metric-label" style={{ marginBottom: 6 }}>{t("recording.encoders")}</div>
                <div className="row" style={{ marginBottom: 12 }}>
                  {Object.entries(caps.encoders).map(([name, ok]) => (
                    <Badge key={name} tone={ok ? "success" : "muted"}>{ok ? "✓" : "✕"} {name}</Badge>
                  ))}
                </div>
                <div className="metric-label" style={{ marginBottom: 6 }}>{t("recording.audioDevices")}</div>
                {caps.audio_devices.length === 0 ? (
                  <p className="metric-sub">{t("recording.audioNone")}</p>
                ) : (
                  <div className="list">
                    {caps.audio_devices.map((device) => <div className="list-item" key={device}><span>{device}</span></div>)}
                  </div>
                )}
              </>
            ) : (
              <p className="metric-sub">{t("recording.needDevice")}</p>
            )}
          </GlassCard>

          <GlassCard
            title={t("nav.recording")}
            actions={<button type="button" className="btn btn-sm" onClick={() => void loadList()} disabled={!isOnline || busy !== null}>{t("recording.refreshList")}</button>}
          >
            {list && list.recordings.length === 0 && <p className="metric-sub">{t("recording.noRecordings")}</p>}
            {list && list.recordings.length > 0 && (
              <div className="list">
                {list.recordings.map((file) => (
                  <div className="list-item" key={file.path}>
                    <div className="list-main">
                      <strong>{file.name}</strong>
                      <small>{formatBytes(file.size_bytes)} · {formatTime(file.modified)}</small>
                    </div>
                    <Link href="/files" className="btn btn-sm">{t("files.preview")}</Link>
                  </div>
                ))}
              </div>
            )}
            {!list && isOnline && <Spinner />}
          </GlassCard>
        </div>
      </div>
    </>
  );
}
