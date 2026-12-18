export type Tokens = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
};

export type User = {
  id: string;
  email: string | null;
  display_name: string;
  telegram_linked: boolean;
  telegram_username: string | null;
  notify_telegram: boolean;
  notify_email: boolean;
  locale: string;
  created_at: string;
};

export type Device = {
  id: string;
  name: string;
  machine_code: string;
  os_info: string;
  online: boolean;
  last_seen_at: string | null;
  created_at: string;
  revoked: boolean;
};

export type TelemetryValue = number | boolean | null;
export type Telemetry = Record<string, TelemetryValue>;

export type NotificationItem = {
  id: string;
  device_id: string | null;
  kind: string;
  severity: "info" | "warning" | "critical";
  title: string;
  body: string;
  created_at: string;
  read_at: string | null;
};

export type ActivityItem = {
  id: number;
  user_id: string | null;
  device_id: string | null;
  action: string;
  detail: string;
  created_at: string;
};

export type SessionItem = {
  id: string;
  user_agent: string | null;
  ip: string | null;
  created_at: string;
  expires_at: string;
  current: boolean;
};

export type CommandResult<T = unknown> = {
  ok: boolean;
  data?: T;
  error?: string | null;
};

export type ThemeColors = {
  bg: string;
  bgAlt: string;
  surface: string;
  surfaceStrong: string;
  text: string;
  muted: string;
  primary: string;
  secondary: string;
  accent: string;
  border: string;
  glow: string;
  success: string;
  warning: string;
  danger: string;
  gradient: string[];
};

export type Theme = {
  id: string;
  name: { en: string; fa: string };
  mode: "dark" | "light";
  colors: ThemeColors;
  custom?: boolean;
};

export type ThemeSettings = {
  theme_id: string;
  primary: string | null;
  accent: string | null;
  opacity: number;
  blur: number;
  animations: boolean;
  mode: "auto" | "dark" | "light";
  custom_themes: Theme[];
};

export type HardwareSensor = {
  hardware: string;
  hardware_type: string;
  category: string;
  name: string;
  value: number;
  unit: string;
};

export type HardwareSnapshot = {
  timestamp: number;
  hostname: string;
  os: string;
  metrics: Telemetry;
  cpu: { name: string; cores: number | null; threads: number | null; usage_pct: number | null; temp_c: number | null; clock_mhz: number | null; power_w: number | null };
  gpu: { name: string | null; usage_pct: number | null; temp_c: number | null; clock_mhz: number | null; mem_clock_mhz: number | null; power_w: number | null; vram_used_mb: number | null; vram_total_mb: number | null; control_available: boolean };
  ram: { used_gb: number | null; total_gb: number | null; usage_pct: number | null };
  disks: { device: string; mountpoint: string; fstype: string; total_gb: number | null; used_gb: number | null; usage_pct: number | null; health: number | null }[];
  fans: { name: string; hardware: string; rpm: number | null; controllable: boolean }[];
  sensors: HardwareSensor[];
  fan_controls: { hardware: string; channels: number }[];
  sources: { psutil: boolean; librehardwaremonitor: boolean; lhm_error: string | null };
};
