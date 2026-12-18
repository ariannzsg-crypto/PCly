"use client";

import { useMemo, useRef, useState } from "react";
import { useI18n, useThemeSettings } from "@/components/Providers";
import { Badge, GlassCard, PageHeader } from "@/components/ui";
import { allThemes, effectiveTheme, themeName } from "@/lib/themes";

export default function ThemesPage() {
  const { t, lang } = useI18n();
  const { settings, update, selectTheme, createCustom, deleteCustom, importTheme, exportTheme, resetColors } = useThemeSettings();
  const [customName, setCustomName] = useState("");
  const [importText, setImportText] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  const themes = useMemo(() => allThemes(settings), [settings]);
  const active = useMemo(() => effectiveTheme(settings).theme, [settings]);

  const handleCreate = () => {
    setError(null);
    const name = customName.trim();
    if (!name) return;
    createCustom(name);
    setCustomName("");
    setMessage(t("themes.imported").replace(t("themes.imported"), "") || t("themes.custom"));
    setMessage(`${t("themes.custom")}: ${name}`);
  };

  const handleImport = () => {
    setError(null);
    try {
      importTheme(importText);
      setImportText("");
      setMessage(t("themes.imported"));
    } catch (err) {
      setError(`${t("themes.importFailed")}: ${err instanceof Error ? err.message : "invalid_theme_file"}`);
    }
  };

  const handleFile = (file: File | null) => {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        importTheme(String(reader.result || ""));
        setMessage(t("themes.imported"));
        setError(null);
      } catch (err) {
        setError(`${t("themes.importFailed")}: ${err instanceof Error ? err.message : "invalid_theme_file"}`);
      }
    };
    reader.readAsText(file);
  };

  const handleExport = () => {
    const blob = new Blob([exportTheme()], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `pcly-theme-${settings.theme_id}.json`;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  return (
    <>
      <PageHeader title={t("themes.title")} subtitle={t("themes.subtitle")} actions={<Badge tone="primary">{themeName(active, lang)}</Badge>} />
      {message && <div className="alert alert-success">{message}</div>}
      {error && <div className="alert alert-danger">{error}</div>}

      <GlassCard title={t("themes.presets")} subtitle={t("themes.savedLocally")}>
        <div className="theme-grid stagger">
          {themes.map((theme) => {
            const isActive = settings.theme_id === theme.id;
            return (
              <button
                type="button"
                key={theme.id}
                className={`theme-card ${isActive ? "active" : ""}`}
                onClick={() => { selectTheme(theme.id); setMessage(null); }}
              >
                <div className="theme-swatch" style={{ background: `linear-gradient(135deg, ${theme.colors.bg}, ${theme.colors.bgAlt})` }}>
                  <span className="s1" style={{ background: theme.colors.primary }} />
                  <span className="s2" style={{ background: theme.colors.accent }} />
                  <span className="s3" style={{ background: theme.colors.secondary }} />
                </div>
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <strong>{themeName(theme, lang)}</strong>
                  {isActive && <Badge tone="primary">✓</Badge>}
                </div>
                <div className="swatch-row">
                  {[theme.colors.primary, theme.colors.accent, theme.colors.secondary, theme.colors.bg, theme.colors.text].map((color, index) => (
                    <span key={index} className="swatch" style={{ background: color }} />
                  ))}
                </div>
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <small className="metric-sub">{theme.mode === "light" ? t("themes.modeLight") : t("themes.modeDark")}</small>
                  {theme.custom && (
                    <span
                      role="button"
                      tabIndex={0}
                      className="badge badge-danger"
                      onClick={(event) => { event.stopPropagation(); deleteCustom(theme.id); }}
                      onKeyDown={(event) => { if (event.key === "Enter") { event.stopPropagation(); deleteCustom(theme.id); } }}
                    >
                      {t("themes.deleteCustom")}
                    </span>
                  )}
                </div>
              </button>
            );
          })}
        </div>
      </GlassCard>

      <div className="split">
        <GlassCard title={t("themes.custom")} subtitle={themeName(active, lang)}>
          <div className="stack">
            <div className="grid grid-2">
              <label className="field">
                <span className="field-label">{t("themes.primary")}</span>
                <div className="row">
                  <input type="color" value={/^#[0-9a-fA-F]{6}$/.test(settings.primary || "") ? settings.primary as string : active.colors.primary} onChange={(event) => update({ primary: event.target.value })} aria-label={t("themes.primary")} />
                  <code>{settings.primary || active.colors.primary}</code>
                </div>
              </label>
              <label className="field">
                <span className="field-label">{t("themes.accent")}</span>
                <div className="row">
                  <input type="color" value={/^#[0-9a-fA-F]{6}$/.test(settings.accent || "") ? settings.accent as string : active.colors.accent} onChange={(event) => update({ accent: event.target.value })} aria-label={t("themes.accent")} />
                  <code>{settings.accent || active.colors.accent}</code>
                </div>
              </label>
            </div>

            <div className="slider-row">
              <span className="field-label">{t("themes.opacity")}</span>
              <input type="range" min={0.25} max={1} step={0.01} value={settings.opacity} onChange={(event) => update({ opacity: Number(event.target.value) })} aria-label={t("themes.opacity")} />
              <span className="slider-value">{Math.round(settings.opacity * 100)}%</span>
            </div>
            <div className="slider-row">
              <span className="field-label">{t("themes.blur")}</span>
              <input type="range" min={0} max={40} step={1} value={settings.blur} onChange={(event) => update({ blur: Number(event.target.value) })} aria-label={t("themes.blur")} />
              <span className="slider-value">{settings.blur}px</span>
            </div>

            <div className="field">
              <span className="field-label">{t("themes.mode")}</span>
              <div className="seg">
                {(["auto", "dark", "light"] as const).map((mode) => (
                  <button key={mode} type="button" className={`seg-btn ${settings.mode === mode ? "active" : ""}`} onClick={() => update({ mode })}>
                    {mode === "auto" ? t("themes.modeAuto") : mode === "dark" ? t("themes.modeDark") : t("themes.modeLight")}
                  </button>
                ))}
              </div>
            </div>

            <div className="field">
              <span className="field-label">{t("themes.animations")}</span>
              <ToggleLabel />
            </div>

            <div className="row">
              <button type="button" className="btn btn-sm" onClick={resetColors}>{t("themes.resetColors")}</button>
              <button type="button" className="btn btn-sm" onClick={handleExport}>⬇ {t("themes.exportTheme")}</button>
            </div>

            <hr style={{ border: "none", borderTop: "1px solid var(--border)", width: "100%" }} />

            <div className="field">
              <span className="field-label">{t("themes.createCustom")}</span>
              <div className="row">
                <input className="input" style={{ flex: 1, minWidth: 160 }} value={customName} onChange={(event) => setCustomName(event.target.value)} placeholder={t("themes.customNamePlaceholder")} maxLength={40} />
                <button type="button" className="btn btn-primary" onClick={handleCreate} disabled={!customName.trim()}>{t("themes.create")}</button>
              </div>
            </div>

            <div className="field">
              <span className="field-label">{t("themes.importTheme")}</span>
              <textarea className="input" rows={4} value={importText} onChange={(event) => setImportText(event.target.value)} placeholder='{"id":"custom-...","colors":{...}}' spellCheck={false} />
              <div className="row">
                <button type="button" className="btn" onClick={handleImport} disabled={!importText.trim()}>{t("themes.importTheme")}</button>
                <button type="button" className="btn btn-ghost" onClick={() => fileRef.current?.click()}>📁 JSON</button>
                <input ref={fileRef} type="file" accept="application/json,.json" style={{ display: "none" }} onChange={(event) => handleFile(event.target.files?.[0] || null)} />
              </div>
            </div>
          </div>
        </GlassCard>

        <div className="stack">
          <section className="glass-strong card hover-lift">
            <div className="row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
              <h2 className="card-title">{t("themes.previewTitle")}</h2>
              <Badge tone="primary">{themeName(active, lang)}</Badge>
            </div>
            <p className="metric-sub">{t("themes.previewText")}</p>
            <div className="row" style={{ marginTop: 14 }}>
              <button type="button" className="btn btn-primary btn-sm">{t("themes.primary")}</button>
              <button type="button" className="btn btn-sm">{t("themes.accent")}</button>
              <span className="code-chip small">PCly • 1234</span>
            </div>
            <div className="progress" style={{ marginTop: 14 }}>
              <div className="progress-fill" style={{ width: "68%" }} />
            </div>
          </section>

          <GlassCard title={t("themes.currentTheme")}>
            <dl className="kv">
              <dt>{t("themes.currentTheme")}</dt><dd>{themeName(active, lang)}</dd>
              <dt>{t("themes.primary")}</dt><dd><code>{active.colors.primary}</code></dd>
              <dt>{t("themes.accent")}</dt><dd><code>{active.colors.accent}</code></dd>
              <dt>{t("themes.opacity")}</dt><dd>{Math.round(settings.opacity * 100)}%</dd>
              <dt>{t("themes.blur")}</dt><dd>{settings.blur}px</dd>
              <dt>{t("themes.mode")}</dt><dd>{settings.mode === "auto" ? t("themes.modeAuto") : settings.mode === "dark" ? t("themes.modeDark") : t("themes.modeLight")}</dd>
              <dt>{t("themes.animations")}</dt><dd>{settings.animations ? t("yes") : t("no")}</dd>
            </dl>
          </GlassCard>
        </div>
      </div>
    </>
  );

  function ToggleLabel() {
    return (
      <label className="toggle-row">
        <input type="checkbox" checked={settings.animations} onChange={(event) => update({ animations: event.target.checked })} />
        <span className="toggle-track" aria-hidden="true"><span className="toggle-thumb" /></span>
        <span>{t("themes.animationsHint")}</span>
      </label>
    );
  }
}
