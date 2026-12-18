"use client";

import { useCallback, useState } from "react";
import { useRealtime } from "@/components/Providers";
import type { CommandResult } from "@/lib/types";

export function useDeviceActions() {
  const { sendCommand, selectedId, selectedDevice, online } = useRealtime();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const call = useCallback(
    async <T = unknown,>(action: string, payload: Record<string, unknown> = {}): Promise<CommandResult<T>> => {
      setBusy(action);
      setError(null);
      const result = await sendCommand<T>(action, payload);
      if (!result.ok) setError(result.error || "request_failed");
      setBusy(null);
      return result;
    },
    [sendCommand],
  );

  const isOnline = selectedId ? Boolean(online[selectedId]) : false;
  return { call, busy, error, setError, selectedId, selectedDevice, isOnline };
}
