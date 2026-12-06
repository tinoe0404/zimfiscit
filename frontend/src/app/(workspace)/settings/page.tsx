"use client";

import { Bell, Globe2, KeyRound, ShieldCheck, SlidersHorizontal } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { EmptyState, PageHeader, ScenarioNote, StatusBadge } from "@/components/ui";
import { useDashboard } from "@/components/dashboard-provider";
import { formatDateTime } from "@/lib/format";
import type { ApiKeyCreated, ApiKeySummary } from "@/lib/types";

function errorMessage(payload: unknown, fallback: string): string {
  if (
    typeof payload === "object" &&
    payload !== null &&
    !Array.isArray(payload) &&
    "error" in payload &&
    typeof payload.error === "string"
  ) {
    return payload.error;
  }
  return fallback;
}

async function readJson(response: Response): Promise<unknown> {
  if (response.status === 204) return null;
  try {
    return await response.json();
  } catch {
    throw new Error("The dashboard returned an invalid response.");
  }
}

export default function SettingsPage() {
  const { data, mode } = useDashboard();
  const [emailAlerts, setEmailAlerts] = useState(true);
  const [certificateAlerts, setCertificateAlerts] = useState(true);
  const [dailySummary, setDailySummary] = useState(false);

  const [keys, setKeys] = useState<ApiKeySummary[]>([]);
  const [keysLoading, setKeysLoading] = useState(mode === "live");
  const [keysError, setKeysError] = useState("");
  const [name, setName] = useState("");
  const [scope, setScope] = useState<"business" | "device">("business");
  const [deviceId, setDeviceId] = useState("");
  const [creating, setCreating] = useState(false);
  const [createdToken, setCreatedToken] = useState<ApiKeyCreated | null>(null);
  const [busyKeyId, setBusyKeyId] = useState<string | null>(null);
  const [notice, setNotice] = useState("");

  const loadKeys = useCallback(async () => {
    if (mode !== "live") return;
    const response = await fetch("/api/api-keys", { cache: "no-store" });
    const payload = await readJson(response);
    if (!response.ok) {
      throw new Error(errorMessage(payload, "API keys could not be loaded."));
    }
    if (!Array.isArray(payload)) {
      throw new Error("The dashboard returned an invalid API key list.");
    }
    return payload as ApiKeySummary[];
  }, [mode]);

  useEffect(() => {
    if (mode !== "live") return;
    let active = true;
    void loadKeys()
      .then((result) => {
        if (!active || !result) return;
        setKeys(result);
        setKeysError("");
      })
      .catch((error: unknown) => {
        if (!active) return;
        setKeysError(
          error instanceof Error ? error.message : "API keys could not be loaded.",
        );
      })
      .finally(() => {
        if (active) setKeysLoading(false);
      });
    return () => {
      active = false;
    };
  }, [loadKeys, mode]);

  async function createKey() {
    setCreating(true);
    setKeysError("");
    setNotice("");
    try {
      const response = await fetch("/api/api-keys", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name,
          scope,
          ...(scope === "device" ? { deviceId } : {}),
        }),
      });
      const payload = await readJson(response);
      if (!response.ok) {
        throw new Error(errorMessage(payload, "The API key could not be created."));
      }
      const created = payload as ApiKeyCreated;
      setCreatedToken(created);
      setName("");
      setScope("business");
      setDeviceId("");
      setNotice("API key created. Copy the token now; it will not be shown again.");
      const refreshed = await loadKeys();
      if (refreshed) setKeys(refreshed);
    } catch (error) {
      setKeysError(
        error instanceof Error ? error.message : "The API key could not be created.",
      );
    } finally {
      setCreating(false);
    }
  }

  async function revokeKey(apiKeyId: string) {
    setBusyKeyId(apiKeyId);
    setKeysError("");
    setNotice("");
    try {
      const response = await fetch(`/api/api-keys/${encodeURIComponent(apiKeyId)}`, {
        method: "DELETE",
      });
      const payload = await readJson(response);
      if (!response.ok) {
        throw new Error(errorMessage(payload, "The API key could not be revoked."));
      }
      setNotice("API key revoked.");
      const refreshed = await loadKeys();
      if (refreshed) setKeys(refreshed);
    } catch (error) {
      setKeysError(
        error instanceof Error ? error.message : "The API key could not be revoked.",
      );
    } finally {
      setBusyKeyId(null);
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="WORKSPACE PREFERENCES"
        title="Settings"
        description={
          mode === "local-demo"
            ? "A preview of the small set of preferences relevant to the MVP dashboard."
            : "Manage integration keys and review workspace boundaries."
        }
      />
      <div className="settings-layout">
        <div className="settings-sections">
          {mode === "live" && (
            <section className="panel settings-panel">
              <div className="settings-section-heading">
                <div className="settings-icon settings-icon-green"><KeyRound size={18} /></div>
                <div>
                  <h2>API keys</h2>
                  <p>Create business or device-scoped keys for POS/ERP integrations. Tokens are shown once.</p>
                </div>
              </div>

              {keysError && <div className="form-error" role="alert">{keysError}</div>}
              {notice && <div className="inline-hint" role="status">{notice}</div>}

              {createdToken && (
                <div className="api-key-token-card" role="status">
                  <div className="api-key-token-header">
                    <strong>New API key token</strong>
                    <span>Shown once</span>
                  </div>
                  <code className="api-key-token">{createdToken.token}</code>
                  <p className="api-key-token-note">
                    Store this token securely. The dashboard will not show it again.
                  </p>
                  <button
                    className="button button-secondary button-table"
                    onClick={async () => {
                      try {
                        await navigator.clipboard.writeText(createdToken.token);
                        setNotice("Token copied to clipboard.");
                      } catch {
                        setNotice("Copy failed. Select and copy the token manually.");
                      }
                    }}
                    type="button"
                  >
                    Copy token
                  </button>
                </div>
              )}

              <div className="api-key-create">
                <label className="form-label">
                  Key name
                  <input
                    className="text-input"
                    maxLength={100}
                    onChange={(event) => setName(event.target.value)}
                    placeholder="e.g. Harare POS"
                    value={name}
                  />
                </label>
                <label className="form-label">
                  Scope
                  <select
                    className="text-input"
                    onChange={(event) =>
                      setScope(event.target.value === "device" ? "device" : "business")
                    }
                    value={scope}
                  >
                    <option value="business">Business</option>
                    <option value="device">Device</option>
                  </select>
                </label>
                {scope === "device" && (
                  <label className="form-label">
                    Device
                    <select
                      className="text-input"
                      onChange={(event) => setDeviceId(event.target.value)}
                      value={deviceId}
                    >
                      <option value="">Select a device</option>
                      {data.devices.map((device) => (
                        <option key={device.id} value={device.id}>
                          {device.name} · {device.serialNumber}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <div className="api-key-create-actions">
                  <button
                    className="button button-primary"
                    disabled={
                      creating ||
                      name.trim().length === 0 ||
                      (scope === "device" && deviceId === "")
                    }
                    onClick={() => void createKey()}
                    type="button"
                  >
                    {creating ? "Creating…" : "Create API key"}
                  </button>
                </div>
              </div>

              <div className="api-key-list">
                {keysLoading ? (
                  <div className="inline-hint" aria-busy="true">Loading API keys…</div>
                ) : keys.length === 0 ? (
                  <EmptyState
                    description="Create a key when you are ready to connect a POS or ERP integration."
                    title="No API keys yet"
                  />
                ) : (
                  <div className="table-scroll">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Name</th>
                          <th>Scope</th>
                          <th>Created</th>
                          <th>Last used</th>
                          <th>Status</th>
                          <th>Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        {keys.map((key) => (
                          <tr key={key.id}>
                            <td>
                              <div className="table-main-cell">{key.name}</div>
                              <div className="table-sub-cell mono-cell">{key.keyPrefix}…</div>
                            </td>
                            <td className="muted-cell">
                              {key.scope === "device"
                                ? `Device · ${
                                    data.devices.find((device) => device.id === key.deviceId)
                                      ?.name ?? key.deviceId?.slice(0, 8) ?? "Unknown"
                                  }`
                                : "Business"}
                            </td>
                            <td className="muted-cell">{formatDateTime(key.createdAt)}</td>
                            <td className="muted-cell">
                              {key.lastUsedAt ? formatDateTime(key.lastUsedAt) : "Never"}
                            </td>
                            <td>
                              {key.revokedAt ? (
                                <span className="muted-cell">Revoked</span>
                              ) : (
                                <StatusBadge status="Active" />
                              )}
                            </td>
                            <td>
                              {key.revokedAt ? (
                                <span className="muted-cell">Revoked</span>
                              ) : (
                                <button
                                  className="button button-table button-danger-quiet"
                                  disabled={busyKeyId === key.id}
                                  onClick={() => void revokeKey(key.id)}
                                  type="button"
                                >
                                  {busyKeyId === key.id ? "Revoking…" : "Revoke"}
                                </button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </section>
          )}

          <section className="panel settings-panel">
            <div className="settings-section-heading">
              <div className="settings-icon"><Globe2 size={18} /></div>
              <div>
                <h2>Regional preferences</h2>
                <p>How dates, times, and amounts appear in the dashboard.</p>
              </div>
            </div>
            <div className="settings-row">
              <div><strong>Timezone</strong><span>Used for fiscal-day schedules and timestamps.</span></div>
              <div className="settings-value">Africa/Harare <span>CAT · UTC+2</span></div>
            </div>
            <div className="settings-row">
              <div><strong>Currency display</strong><span>Sample totals may use more than one currency.</span></div>
              <div className="settings-value">Show transaction currency</div>
            </div>
            <div className="settings-row">
              <div><strong>Date format</strong><span>Displayed consistently across dashboard views.</span></div>
              <div className="settings-value">4 Dec 2026</div>
            </div>
          </section>

          <section className="panel settings-panel">
            <div className="settings-section-heading">
              <div className="settings-icon settings-icon-blue"><Bell size={18} /></div>
              <div>
                <h2>Alert preferences</h2>
                <p>
                  {mode === "local-demo"
                    ? "These controls are local preview state only."
                    : "These controls are local-only previews and do not change live alert delivery."}
                </p>
              </div>
            </div>
            <SettingToggle
              checked={emailAlerts}
              description="Receive a notification when a critical demo alert is created."
              label="Critical alerts"
              onChange={setEmailAlerts}
            />
            <SettingToggle
              checked={certificateAlerts}
              description="Show reminders when a sample certificate is near expiry."
              label="Certificate reminders"
              onChange={setCertificateAlerts}
            />
            <SettingToggle
              checked={dailySummary}
              description="Preview a daily activity summary in the demo."
              label="Daily summary"
              onChange={setDailySummary}
            />
          </section>

          <section className="panel settings-panel">
            <div className="settings-section-heading">
              <div className="settings-icon settings-icon-purple"><ShieldCheck size={18} /></div>
              <div>
                <h2>{mode === "local-demo" ? "Demo environment" : "Environment and data boundary"}</h2>
                <p>Current safety and data boundaries.</p>
              </div>
            </div>
            <div className="settings-row">
              <div>
                <strong>Data source</strong>
                <span>
                  {mode === "local-demo"
                    ? "Records are held in frontend mock state."
                    : "Business data is loaded through the protected backend API."}
                </span>
              </div>
              <div className="settings-value">
                <span className="demo-mode-chip">
                  {mode === "local-demo" ? "MOCK DATA" : "API READS"}
                </span>
              </div>
            </div>
            <div className="settings-row">
              <div>
                <strong>FDMS connection</strong>
                <span>No FDMS receipt or fiscal-day requests are enabled.</span>
              </div>
              <div className="settings-value">Disabled</div>
            </div>
            <div className="settings-row">
              <div><strong>Device model name & version</strong><span>Registered values are required before FDMS integration.</span></div>
              <div className="settings-value">Not configured</div>
            </div>
          </section>
        </div>
        <aside className="settings-aside">
          <div className="settings-aside-icon"><SlidersHorizontal size={19} /></div>
          <h3>{mode === "live" ? "Key safety" : "Preferences are not saved"}</h3>
          <p>
            {mode === "live"
              ? "API keys are shown only once at creation. Revoke a key immediately if it is exposed or no longer needed."
              : "Settings are only interactive examples for the walkthrough. They reset when this page is refreshed and do not change any backend or notification behavior."}
          </p>
          <ScenarioNote>
            {mode === "local-demo"
              ? "Live settings and user access controls will be designed after the frontend walkthrough."
              : "Alert preferences are local previews. API key changes affect backend authentication for integrations."}
          </ScenarioNote>
        </aside>
      </div>
    </>
  );
}

function SettingToggle({
  checked,
  description,
  label,
  onChange,
}: {
  checked: boolean;
  description: string;
  label: string;
  onChange(checked: boolean): void;
}) {
  return (
    <div className="settings-row settings-toggle-row">
      <div><strong>{label}</strong><span>{description}</span></div>
      <label className="toggle-control">
        <span className="sr-only">{label}</span>
        <input
          checked={checked}
          onChange={(event) => onChange(event.target.checked)}
          type="checkbox"
        />
        <span aria-hidden="true" className="toggle-track" />
      </label>
    </div>
  );
}
