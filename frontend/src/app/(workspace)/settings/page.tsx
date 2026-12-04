"use client";

import { Bell, Globe2, ShieldCheck, SlidersHorizontal } from "lucide-react";
import { useState } from "react";
import { PageHeader, ScenarioNote } from "@/components/ui";

export default function SettingsPage() {
  const [emailAlerts, setEmailAlerts] = useState(true);
  const [certificateAlerts, setCertificateAlerts] = useState(true);
  const [dailySummary, setDailySummary] = useState(false);

  return (
    <>
      <PageHeader
        eyebrow="WORKSPACE PREFERENCES"
        title="Settings"
        description="A preview of the small set of preferences relevant to the MVP dashboard."
      />
      <div className="settings-layout">
        <div className="settings-sections">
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
                <p>These controls are local preview state only.</p>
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
                <h2>Demo environment</h2>
                <p>Current safety and data boundaries.</p>
              </div>
            </div>
            <div className="settings-row">
              <div><strong>Data source</strong><span>Records are held in frontend mock state.</span></div>
              <div className="settings-value"><span className="demo-mode-chip">MOCK DATA</span></div>
            </div>
            <div className="settings-row">
              <div><strong>FDMS connection</strong><span>No external service requests are made.</span></div>
              <div className="settings-value">Not connected</div>
            </div>
            <div className="settings-row">
              <div><strong>Device model name & version</strong><span>Registered values are required before FDMS integration.</span></div>
              <div className="settings-value">Not configured</div>
            </div>
          </section>
        </div>
        <aside className="settings-aside">
          <div className="settings-aside-icon"><SlidersHorizontal size={19} /></div>
          <h3>Preferences are not saved</h3>
          <p>
            Settings are only interactive examples for the walkthrough. They
            reset when this page is refreshed and do not change any backend or
            notification behavior.
          </p>
          <ScenarioNote>
            Live settings and user access controls will be designed after the
            frontend walkthrough.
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
