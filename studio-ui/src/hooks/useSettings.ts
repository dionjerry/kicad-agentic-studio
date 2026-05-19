import { useCallback, useState } from "react";
import type { AppSettings } from "../types";

const STORAGE_KEY = "kicad_studio_settings";

const DEFAULT_SETTINGS: AppSettings = {
  apiProvider: "claude",
  apiKey: "",
  model: "claude-sonnet-4-6",
  agentBackendUrl: "http://localhost:3000",
  githubToken: "",
};

function loadSettings(): AppSettings {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return { ...DEFAULT_SETTINGS, ...(JSON.parse(raw) as AppSettings) };
  } catch {
    // ignore
  }
  return DEFAULT_SETTINGS;
}

export function useSettings() {
  const [settings, setSettingsState] = useState<AppSettings>(loadSettings);

  const saveSettings = useCallback((updated: Partial<AppSettings>) => {
    setSettingsState((prev) => {
      const next = { ...prev, ...updated };
      localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      return next;
    });
  }, []);

  return { settings, saveSettings };
}
