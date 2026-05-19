import { useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { AppSettings } from "../types";

interface SettingsModalProps {
  settings: AppSettings;
  onSave: (s: Partial<AppSettings>) => void;
  onClose: () => void;
}

const MODEL_DEFAULTS: Record<string, string> = {
  claude: "claude-sonnet-4-6",
  openai: "gpt-4o",
  openrouter: "anthropic/claude-sonnet-4-6",
};

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <label className="text-xs text-muted-foreground font-medium">{label}</label>
      {children}
    </div>
  );
}

export function SettingsModal({ settings, onSave, onClose }: SettingsModalProps) {
  const [form, setForm] = useState(settings);
  const [showKey, setShowKey] = useState(false);
  const [showGithub, setShowGithub] = useState(false);

  function set<K extends keyof AppSettings>(field: K, value: AppSettings[K]) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Settings</DialogTitle>
        </DialogHeader>

        <div className="space-y-4 py-2">
          <Field label="AI Provider">
            <Select
              value={form.apiProvider}
              onValueChange={(v) => {
                const p = v as AppSettings["apiProvider"];
                set("apiProvider", p);
                set("model", MODEL_DEFAULTS[p] ?? "");
              }}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="claude">Anthropic Claude</SelectItem>
                <SelectItem value="openai">OpenAI</SelectItem>
                <SelectItem value="openrouter">OpenRouter (free models)</SelectItem>
              </SelectContent>
            </Select>
          </Field>

          <Field label="API Key">
            <div className="relative">
              <Input
                type={showKey ? "text" : "password"}
                value={form.apiKey}
                onChange={(e) => set("apiKey", e.target.value)}
                placeholder={
                  form.apiProvider === "claude" ? "sk-ant-…" :
                  form.apiProvider === "openai" ? "sk-…" : "sk-or-…"
                }
                className="pr-9 font-mono text-sm"
              />
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="absolute right-1 top-1/2 -translate-y-1/2 h-7 w-7 text-muted-foreground"
                onClick={() => setShowKey((s) => !s)}
              >
                {showKey ? <EyeOff size={13} /> : <Eye size={13} />}
              </Button>
            </div>
          </Field>

          <Field label="Model">
            <Input
              value={form.model}
              onChange={(e) => set("model", e.target.value)}
              className="font-mono text-sm"
            />
          </Field>

          <Field label="Agent Backend URL">
            <Input
              value={form.agentBackendUrl}
              onChange={(e) => set("agentBackendUrl", e.target.value)}
              className="font-mono text-sm"
            />
          </Field>

          <Field label="GitHub Token (optional)">
            <div className="relative">
              <Input
                type={showGithub ? "text" : "password"}
                value={form.githubToken ?? ""}
                onChange={(e) => set("githubToken", e.target.value)}
                placeholder="ghp_… (raises 3D model search from 60 to 5000 req/hr)"
                className="pr-9 font-mono text-sm"
              />
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="absolute right-1 top-1/2 -translate-y-1/2 h-7 w-7 text-muted-foreground"
                onClick={() => setShowGithub((s) => !s)}
              >
                {showGithub ? <EyeOff size={13} /> : <Eye size={13} />}
              </Button>
            </div>
          </Field>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button
            onClick={async () => {
              onSave(form);
              // Persist to backend config so MCP subprocess picks up the GitHub token
              try {
                await fetch(`${form.agentBackendUrl}/settings/setup`, {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({
                    provider: form.apiProvider,
                    api_key: form.apiKey,
                    model: form.model,
                    github_token: form.githubToken || null,
                  }),
                });
              } catch {
                // Backend may not be running yet — settings still saved locally
              }
              onClose();
            }}
          >
            Save
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
