import catalog from "./themes.json";
import type { Theme, ThemeColors, ThemeSettings } from "./types";

const CATALOG = catalog as unknown as { default: string; themes: Theme[] };

export const themeCatalog: Theme[] = CATALOG.themes;
export const DEFAULT_THEME_ID: string = CATALOG.default;
export const THEME_STORAGE_KEY = "pcly.theme";

export const DEFAULT_THEME_SETTINGS: ThemeSettings = {
  theme_id: DEFAULT_THEME_ID,
  primary: null,
  accent: null,
  opacity: 0.58,
  blur: 18,
  animations: true,
  mode: "auto",
  custom_themes: [],
};

const LIGHT_PALETTE = {
  bg: "#eef2f8",
  bgAlt: "#dfe7f2",
  surface: "rgba(255, 255, 255, 0.62)",
  surfaceStrong: "rgba(255, 255, 255, 0.86)",
  text: "#172033",
  muted: "#5d6b82",
};

const DARK_PALETTE = {
  bg: "#07070b",
  bgAlt: "#101019",
  surface: "rgba(22, 24, 34, 0.6)",
  surfaceStrong: "rgba(12, 14, 20, 0.86)",
  text: "#f4f4f7",
  muted: "#a6a9b5",
};

export function allThemes(settings?: ThemeSettings | null): Theme[] {
  return [...themeCatalog, ...(settings?.custom_themes || [])];
}

export function findTheme(id: string, settings?: ThemeSettings | null): Theme {
  const list = allThemes(settings);
  return list.find((t) => t.id === id) || list.find((t) => t.id === DEFAULT_THEME_ID) || list[0];
}

export function themeName(theme: Theme, lang: string): string {
  return lang === "fa" ? theme.name.fa || theme.name.en : theme.name.en || theme.name.fa;
}

function hexToRgba(color: string, alpha: number): string {
  const text = color.trim();
  if (text.startsWith("rgba(") || text.startsWith("rgb(")) {
    const parts = text.slice(text.indexOf("(") + 1, text.lastIndexOf(")")).split(",");
    return `rgba(${parts[0]?.trim()}, ${parts[1]?.trim()}, ${parts[2]?.trim()}, ${alpha.toFixed(2)})`;
  }
  let hex = text.replace("#", "");
  if (hex.length === 3) hex = hex.split("").map((c) => c + c).join("");
  const r = parseInt(hex.slice(0, 2), 16) || 0;
  const g = parseInt(hex.slice(2, 4), 16) || 0;
  const b = parseInt(hex.slice(4, 6), 16) || 0;
  return `rgba(${r}, ${g}, ${b}, ${alpha.toFixed(2)})`;
}

export function effectiveTheme(settings: ThemeSettings): { theme: Theme; mode: "dark" | "light" } {
  const base = findTheme(settings.theme_id, settings);
  const colors: ThemeColors = { ...base.colors, gradient: [...(base.colors.gradient || [])] };
  if (settings.primary) colors.primary = settings.primary;
  if (settings.accent) colors.accent = settings.accent;
  if (!colors.gradient.length) colors.gradient = [colors.primary, colors.accent];
  colors.gradient = [...colors.gradient];
  colors.gradient[0] = colors.primary;
  if (colors.gradient.length > 1) colors.gradient[colors.gradient.length - 1] = colors.accent;

  const mode: "dark" | "light" = settings.mode === "auto" ? base.mode : settings.mode;
  if (mode === "light" && base.mode !== "light") {
    Object.assign(colors, LIGHT_PALETTE, { border: hexToRgba(colors.primary, 0.3) });
  } else if (mode === "dark" && base.mode === "light") {
    Object.assign(colors, DARK_PALETTE, { border: hexToRgba(colors.primary, 0.3) });
  }
  return { theme: { ...base, colors, mode }, mode };
}

export function applyThemeToDocument(settings: ThemeSettings): void {
  if (typeof document === "undefined") return;
  const { theme, mode } = effectiveTheme(settings);
  const c = theme.colors;
  const root = document.documentElement;
  const opacity = Math.min(1, Math.max(0.25, Number(settings.opacity) || 0.58));
  const blur = Math.min(60, Math.max(0, Number(settings.blur) || 0));
  root.dataset.theme = theme.id;
  root.dataset.mode = mode;
  root.dataset.animations = settings.animations ? "on" : "off";
  root.style.setProperty("--bg", c.bg);
  root.style.setProperty("--bg-alt", c.bgAlt);
  root.style.setProperty("--surface", hexToRgba(c.surface, opacity));
  root.style.setProperty("--surface-strong", hexToRgba(c.surfaceStrong, Math.min(1, opacity + 0.22)));
  root.style.setProperty("--text", c.text);
  root.style.setProperty("--muted", c.muted);
  root.style.setProperty("--primary", c.primary);
  root.style.setProperty("--secondary", c.secondary);
  root.style.setProperty("--accent", c.accent);
  root.style.setProperty("--border", c.border);
  root.style.setProperty("--glow", c.glow);
  root.style.setProperty("--success", c.success);
  root.style.setProperty("--warning", c.warning);
  root.style.setProperty("--danger", c.danger);
  root.style.setProperty("--grad", c.gradient.join(", "));
  root.style.setProperty("--blur", `${blur}px`);
  root.style.setProperty("--primary-rgb", hexToRgba(c.primary, 1).replace("rgba(", "").replace(")", ""));
}

export function loadThemeSettings(): ThemeSettings {
  if (typeof window === "undefined") return { ...DEFAULT_THEME_SETTINGS };
  try {
    const raw = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (!raw) return { ...DEFAULT_THEME_SETTINGS };
    const parsed = JSON.parse(raw) as Partial<ThemeSettings>;
    return { ...DEFAULT_THEME_SETTINGS, ...parsed, custom_themes: Array.isArray(parsed.custom_themes) ? parsed.custom_themes : [] };
  } catch {
    return { ...DEFAULT_THEME_SETTINGS };
  }
}

export function saveThemeSettings(settings: ThemeSettings): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(THEME_STORAGE_KEY, JSON.stringify(settings));
}

export function makeCustomTheme(name: string, settings: ThemeSettings): Theme {
  const base = effectiveTheme({ ...settings, theme_id: settings.theme_id, primary: settings.primary, accent: settings.accent });
  const slug = name.trim().toLowerCase().replace(/[^a-z0-9\u0600-\u06FF]+/gi, "-").replace(/^-+|-+$/g, "") || "theme";
  const palette = effectiveTheme({ ...settings, mode: "auto" });
  return {
    id: `custom-${slug}-${Date.now().toString(36)}`,
    name: { en: name.trim(), fa: name.trim() },
    mode: palette.theme.mode,
    colors: { ...palette.theme.colors, gradient: [...palette.theme.colors.gradient] },
    custom: true,
  };
}

export function importThemeJson(text: string): Theme {
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    throw new Error("invalid_json");
  }
  const obj = data as Partial<Theme>;
  if (!obj || typeof obj !== "object" || !obj.colors || typeof obj.colors !== "object") throw new Error("invalid_theme_file");
  const colors = obj.colors as Partial<ThemeColors>;
  for (const key of ["bg", "text", "primary", "accent"] as const) {
    if (typeof colors[key] !== "string") throw new Error("invalid_theme_file");
  }
  const rawId = String(obj.id || "custom").toLowerCase().replace(/\s+/g, "-");
  const id = rawId.startsWith("custom-") ? rawId : `custom-${rawId}`;
  const mode = obj.mode === "light" ? "light" : "dark";
  const full: ThemeColors = {
    bg: colors.bg as string,
    bgAlt: colors.bgAlt || (colors.bg as string),
    surface: colors.surface || "rgba(26, 26, 34, 0.58)",
    surfaceStrong: colors.surfaceStrong || "rgba(18, 18, 24, 0.82)",
    text: colors.text as string,
    muted: colors.muted || "#a8a29a",
    primary: colors.primary as string,
    secondary: colors.secondary || (colors.primary as string),
    accent: colors.accent as string,
    border: colors.border || (colors.primary as string),
    glow: colors.glow || (colors.primary as string),
    success: colors.success || "#3ddc97",
    warning: colors.warning || "#ffc857",
    danger: colors.danger || "#ff4d5a",
    gradient: Array.isArray(colors.gradient) && colors.gradient.length ? colors.gradient : [colors.primary as string, colors.accent as string],
  };
  return {
    id,
    name: obj.name && typeof obj.name === "object" ? { en: obj.name.en || id, fa: obj.name.fa || obj.name.en || id } : { en: id, fa: id },
    mode,
    colors: full,
    custom: true,
  };
}
