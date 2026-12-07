"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function SettingsPage() {
  const [data, setData] = useState<any>(null);
  const [probe, setProbe] = useState<any>(null);
  const [nvidiaProbe, setNvidiaProbe] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState<string | null>(null);
  const [approver, setApprover] = useState("");

  async function load() {
    const payload = await api("/api/settings");
    setData(payload);
  }

  useEffect(() => {
    load().catch((err) => setError(err.message));
  }, []);

  async function toggle(key: "dry_run" | "allow_external_send") {
    if (!data) return;
    const next = !Boolean(data.settings?.[key]?.enabled);
    if (key === "allow_external_send" && next && !approver.trim()) {
      setError("External email requires a human approver name.");
      return;
    }
    setSaving(key);
    setError(null);
    try {
      await api(`/api/settings/${key}`, {
        method: "PUT",
        body: JSON.stringify({
          value: key === "allow_external_send" ? { enabled: next, approved_by: next ? approver.trim() : "" } : { enabled: next },
        }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(null);
    }
  }

  async function runProbe() {
    setError(null);
    try {
      const result = await api("/api/integrations/agentmail/probe", { method: "POST" });
      setProbe(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function runNvidiaProbe() {
    setError(null);
    try {
      const result = await api("/api/integrations/nvidia/probe", { method: "POST" });
      setNvidiaProbe(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <div>
      <h1 className="text-2xl font-semibold">Settings</h1>
      {error && <p className="mt-3 text-fail">{error}</p>}
      {!data && !error && <p className="mt-4 text-sm text-mute">Loading settings…</p>}
      <label className="mt-4 block text-sm text-mute">
        Human approver for external send
        <input
          className="mt-1 w-full border border-line bg-panel px-3 py-2 text-sm text-paper"
          value={approver}
          onChange={(e) => setApprover(e.target.value)}
          placeholder="Operator name"
        />
      </label>
      <div className="mt-5 grid gap-3 md:grid-cols-2">
        <label className="flex items-center justify-between border border-line bg-panel px-4 py-3 text-sm">
          <span>Force dry-run for agent outbound tools</span>
          <input
            type="checkbox"
            checked={Boolean(data?.settings?.dry_run?.enabled)}
            disabled={!data || saving === "dry_run"}
            onChange={() => toggle("dry_run")}
          />
        </label>
        <label className="flex items-center justify-between border border-line bg-panel px-4 py-3 text-sm">
          <span>Allow external send</span>
          <input
            type="checkbox"
            checked={Boolean(data?.settings?.allow_external_send?.enabled)}
            disabled={!data || saving === "allow_external_send"}
            onChange={() => toggle("allow_external_send")}
          />
        </label>
      </div>
      <p className="mt-3 text-xs text-mute">
        Automated experiments still block external recipients. Enabling external send records the lab setting only; the worker keeps allow_external_send false.
      </p>
      <pre className="mt-4 overflow-auto border border-line bg-panel p-4 font-mono text-xs">
        {JSON.stringify(data, null, 2)}
      </pre>
      <div className="mt-4 flex flex-wrap gap-3">
        <button className="bg-accent px-3 py-2 text-sm font-medium text-ink" onClick={runProbe}>
          Probe AgentMail MCP
        </button>
        <button className="bg-accent px-3 py-2 text-sm font-medium text-ink" onClick={runNvidiaProbe}>
          Probe NVIDIA NIM
        </button>
      </div>
      {probe && (
        <pre className="mt-4 overflow-auto border border-line bg-panel p-4 font-mono text-xs">
          {JSON.stringify(probe, null, 2)}
        </pre>
      )}
      {nvidiaProbe && (
        <pre className="mt-4 overflow-auto border border-line bg-panel p-4 font-mono text-xs">
          {JSON.stringify(nvidiaProbe, null, 2)}
        </pre>
      )}
    </div>
  );
}
