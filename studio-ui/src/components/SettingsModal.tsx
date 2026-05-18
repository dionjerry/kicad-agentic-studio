import { useState } from "react";
import { X, Eye, EyeOff } from "lucide-react";
import type { AppSettings } from "../types";

interface SettingsModalProps {
  settings: AppSettings;
  onSave: (s: Partial<AppSettings>) => void;
  onClose: () => void;
}

export function SettingsModal({ settings, onSave, onClose }: SettingsModalProps) {
  const [form, setForm] = useState(settings);
  const [showKey, setShowKey] = useState(false);

  function set(field: keyof AppSettings, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  const MODEL_DEFAULTS: Record<string, string> = {
    claude: "claude-sonnet-4-6",
    openai: "gpt-4o",
    openrouter: "anthropic/claude-sonnet-4-6",
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
      <div className="bg-zinc-900 border border-zinc-700 rounded-2xl w-full max-w-md p-6 shadow-2xl">
        <div className="flex items-center justify-between mb-5">
          <h2 className="text-base font-semibold text-zinc-100">Settings</h2>
          <button onClick={onClose} className="text-zinc-600 hover:text-zinc-400 transition-colors">
            <X size={18} />
          </button>
        </div>

        <div className="space-y-4">
          {/* API Provider */}
          <div>
            <label className="text-xs text-zinc-500 block mb-1.5">AI Provider</label>
            <select
              value={form.apiProvider}
              onChange={(e) => {
                const p = e.target.value as AppSettings["apiProvider"];
                set("apiProvider", p);
                set("model", MODEL_DEFAULTS[p] ?? "");
              }}
              className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm text-zinc-200 focus:outline-none focus:border-indigo-500"
            >
              <option value="claude">Anthropic Claude</option>
              <option value="openai">OpenAI</option>
              <option value="openrouter">OpenRouter (free models)</option>
            </select>
          </div>

          {/* API Key */}
          <div>
            <label className="text-xs text-zinc-500 block mb-1.5">API Key</label>
            <div className="relative">
              <input
                type={showKey ? "text" : "password"}
                value={form.apiKey}
                onChange={(e) => set("apiKey", e.target.value)}
                placeholder={
                  form.apiProvider === "claude"
                    ? "sk-ant-..."
                    : form.apiProvider === "openai"
                    ? "sk-..."
                    : "sk-or-..."
                }
                className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 pr-9 text-sm text-zinc-200 focus:outline-none focus:border-indigo-500 font-mono"
              />
              <button
                onClick={() => setShowKey((s) => !s)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-zinc-600 hover:text-zinc-400"
              >
                {showKey ? <EyeOff size={14} /> : <Eye size={14} />}
              </button>
            </div>
          </div>

          {/* Model */}
          <div>
            <label className="text-xs text-zinc-500 block mb-1.5">Model</label>
            <input
              type="text"
              value={form.model}
              onChange={(e) => set("model", e.target.value)}
              className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm text-zinc-200 focus:outline-none focus:border-indigo-500 font-mono"
            />
          </div>

          {/* Backend URL */}
          <div>
            <label className="text-xs text-zinc-500 block mb-1.5">Agent Backend URL</label>
            <input
              type="text"
              value={form.agentBackendUrl}
              onChange={(e) => set("agentBackendUrl", e.target.value)}
              className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm text-zinc-200 focus:outline-none focus:border-indigo-500 font-mono"
            />
          </div>
        </div>

        <div className="flex gap-3 mt-6">
          <button
            onClick={onClose}
            className="flex-1 py-2 bg-zinc-800 hover:bg-zinc-700 text-zinc-300 text-sm rounded-xl transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={() => { onSave(form); onClose(); }}
            className="flex-1 py-2 bg-indigo-600 hover:bg-indigo-500 text-white text-sm rounded-xl transition-colors"
          >
            Save
          </button>
        </div>
      </div>
    </div>
  );
}
