"use client";

import {
  ArrowLeft,
  ArrowRight,
  Building2,
  Check,
  CircleHelp,
  Laptop,
  ShieldCheck,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { useDashboard } from "@/components/dashboard-provider";
import { PageHeader, ScenarioNote } from "@/components/ui";

const steps = ["Branch", "Device details", "Review"];

export default function NewDevicePage() {
  const router = useRouter();
  const { data, mode, addDevice } = useDashboard();
  const [step, setStep] = useState(0);
  const business = data.business;
  const [branch, setBranch] = useState("");
  const [name, setName] = useState("");
  const [serialNumber, setSerialNumber] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  function advance() {
    setError("");
    if (step === 0 && !branch.trim()) {
      setError("Enter a branch name.");
      return;
    }
    if (step === 1 && (!name.trim() || !serialNumber.trim())) {
      setError("Enter a device name and serial number.");
      return;
    }
    setStep((current) => Math.min(current + 1, steps.length - 1));
  }

  async function finish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim() || !branch.trim() || !serialNumber.trim()) {
      setError("Complete each required field before continuing.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      await addDevice({
        name: name.trim(),
        branch: branch.trim(),
        serialNumber: serialNumber.trim(),
      });
      router.push("/devices");
    } catch (actionError) {
      setError(
        actionError instanceof Error
          ? actionError.message
          : "The simulated setup could not be completed.",
      );
    } finally {
      setSaving(false);
    }
  }

  if (mode === "live") {
    return (
      <>
        <PageHeader
          eyebrow="DEVICE ONBOARDING"
          title="Device registration is unavailable"
          description="Live device lifecycle operations are not enabled in this integration."
        />
        <ScenarioNote>
          This form is limited to local demo mode. Production onboarding requires
          verified taxpayer, device, and certificate workflows.
        </ScenarioNote>
        <Link className="button button-secondary" href="/devices">
          <ArrowLeft size={16} /> Back to devices
        </Link>
      </>
    );
  }

  return (
    <>
      <PageHeader
        eyebrow="DEVICE ONBOARDING · DEMO"
        title="Add a fiscal device"
        description="Explore the setup flow. This does not register a device or contact ZIMRA."
      />
      <div className="wizard-layout">
        <section className="panel wizard-panel">
          <div className="wizard-steps" aria-label="Onboarding progress">
            {steps.map((label, index) => (
              <div
                aria-current={index === step ? "step" : undefined}
                className={`wizard-step ${index <= step ? "wizard-step-active" : ""}`}
                key={label}
              >
                <span className="wizard-step-number">
                  {index < step ? <Check size={15} /> : index + 1}
                </span>
                <span>{label}</span>
              </div>
            ))}
          </div>

          <form onSubmit={finish}>
            {step === 0 && (
              <div className="wizard-step-content">
                <div className="wizard-step-icon"><Building2 size={21} /></div>
                <h2>Choose a branch</h2>
                <p>This device will belong to your business account.</p>
                <label className="form-field">
                  <span>Branch name <span className="required-mark">*</span></span>
                  <input
                    onChange={(event) => setBranch(event.target.value)}
                    placeholder="e.g. Borrowdale"
                    required
                    value={branch}
                  />
                </label>
              </div>
            )}

            {step === 1 && (
              <div className="wizard-step-content">
                <div className="wizard-step-icon"><Laptop size={21} /></div>
                <h2>Device details</h2>
                <p>Use sample identifiers only. No activation key is needed here.</p>
                <label className="form-field">
                  <span>Device name <span className="required-mark">*</span></span>
                  <input
                    onChange={(event) => setName(event.target.value)}
                    placeholder="e.g. Borrowdale counter"
                    required
                    value={name}
                  />
                </label>
                <label className="form-field">
                  <span>Serial number <span className="required-mark">*</span></span>
                  <input
                    onChange={(event) => setSerialNumber(event.target.value)}
                    placeholder="e.g. DEMO-DEVICE-001"
                    required
                    value={serialNumber}
                  />
                </label>
              </div>
            )}

            {step === 2 && (
              <div className="wizard-step-content">
                <div className="wizard-step-icon wizard-step-icon-success">
                  <ShieldCheck size={21} />
                </div>
                <h2>Review demo setup</h2>
                <p>Confirm the sample details before adding this device to the demo.</p>
                <div className="review-card">
                  <div><span>Business account</span><strong>{business?.name || "Not available"}</strong></div>
                  <div><span>Branch</span><strong>{branch || "Not provided"}</strong></div>
                  <div><span>Device name</span><strong>{name || "Not provided"}</strong></div>
                  <div><span>Serial number</span><strong>{serialNumber || "Not provided"}</strong></div>
                  <div><span>Registration status</span><strong className="review-demo-status">Demo only · not registered</strong></div>
                </div>
                <ScenarioNote>
                  The device will appear as an unregistered demo device. No taxpayer
                  information, activation key, certificate, or FDMS request is used.
                </ScenarioNote>
              </div>
            )}

            {error && <div className="form-error" role="alert">{error}</div>}
            <div className="wizard-actions">
              {step > 0 ? (
                <button
                  className="button button-secondary"
                  onClick={() => {
                    setError("");
                    setStep((current) => current - 1);
                  }}
                  type="button"
                >
                  <ArrowLeft size={16} />
                  Back
                </button>
              ) : (
                <Link className="button button-quiet" href="/devices">
                  Cancel
                </Link>
              )}
              {step < steps.length - 1 ? (
                <button className="button button-primary" onClick={advance} type="button">
                  Continue <ArrowRight size={16} />
                </button>
              ) : (
                <button className="button button-primary" disabled={saving} type="submit">
                  {saving ? "Adding demo device…" : "Add demo device"}
                  <Check size={16} />
                </button>
              )}
            </div>
          </form>
        </section>

        <aside className="wizard-aside">
          <div className="wizard-aside-icon"><CircleHelp size={20} /></div>
          <h3>What would happen in the real flow?</h3>
          <p>
            A production flow would verify taxpayer details, create a certificate,
            and register with FDMS. Those steps are deliberately not simulated as
            successful here.
          </p>
          <Link className="text-link" href="/devices">
            Back to device list <ArrowRight size={14} />
          </Link>
        </aside>
      </div>
    </>
  );
}
