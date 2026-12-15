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
  const [environment, setEnvironment] = useState<"test" | "production">("test");
  const [zimraDeviceId, setZimraDeviceId] = useState("");
  const [modelName, setModelName] = useState("Server");
  const [modelVersion, setModelVersion] = useState("v1");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const isLive = mode === "live";

  function advance() {
    setError("");
    if (step === 0 && !branch.trim()) {
      setError("Enter a branch name.");
      return;
    }
    if (step === 1) {
      if (!serialNumber.trim()) {
        setError("Enter a serial number.");
        return;
      }
      if (!isLive && !name.trim()) {
        setError("Enter a device name and serial number.");
        return;
      }
      if (isLive) {
        const parsedId = Number(zimraDeviceId);
        if (!Number.isInteger(parsedId) || parsedId <= 0) {
          setError("Enter a positive integer FDMS device ID.");
          return;
        }
        if (!modelName.trim() || !modelVersion.trim()) {
          setError("Enter a model name and version.");
          return;
        }
      }
    }
    setStep((current) => Math.min(current + 1, steps.length - 1));
  }

  async function finish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!branch.trim() || !serialNumber.trim()) {
      setError("Complete each required field before continuing.");
      return;
    }
    if (!isLive && !name.trim()) {
      setError("Complete each required field before continuing.");
      return;
    }
    let parsedDeviceId: number | undefined;
    if (isLive) {
      parsedDeviceId = Number(zimraDeviceId);
      if (!Number.isInteger(parsedDeviceId) || parsedDeviceId <= 0) {
        setError("Enter a positive integer FDMS device ID.");
        return;
      }
      if (!modelName.trim() || !modelVersion.trim()) {
        setError("Enter a model name and version.");
        return;
      }
    }

    setSaving(true);
    setError("");
    try {
      await addDevice({
        name: (isLive ? branch : name).trim(),
        branch: branch.trim(),
        serialNumber: serialNumber.trim(),
        ...(isLive
          ? {
              environment,
              zimraDeviceId: parsedDeviceId,
              modelName: modelName.trim(),
              modelVersion: modelVersion.trim(),
            }
          : {}),
      });
      router.push("/devices");
    } catch (actionError) {
      setError(
        actionError instanceof Error
          ? actionError.message
          : "The device could not be saved.",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <PageHeader
        eyebrow={isLive ? "DEVICE SETUP · LOCAL ONLY" : "DEVICE ONBOARDING · DEMO"}
        title="Add a fiscal device"
        description={
          isLive
            ? "Save local device metadata. This does not register the device or contact ZIMRA."
            : "Explore the setup flow. This does not register a device or contact ZIMRA."
        }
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
                {isLive && (
                  <label className="form-field">
                    <span>Environment</span>
                    <select
                      onChange={(event) =>
                        setEnvironment(
                          event.target.value === "production" ? "production" : "test",
                        )
                      }
                      value={environment}
                    >
                      <option value="test">Test</option>
                      <option value="production">Production</option>
                    </select>
                  </label>
                )}
              </div>
            )}

            {step === 1 && (
              <div className="wizard-step-content">
                <div className="wizard-step-icon"><Laptop size={21} /></div>
                <h2>Device details</h2>
                <p>
                  {isLive
                    ? "Enter local device metadata. No activation key or certificate is submitted to ZIMRA."
                    : "Use sample identifiers only. No activation key is needed here."}
                </p>
                {isLive ? (
                  <>
                    <label className="form-field">
                      <span>FDMS device ID <span className="required-mark">*</span></span>
                      <input
                        inputMode="numeric"
                        min={1}
                        onChange={(event) => setZimraDeviceId(event.target.value)}
                        placeholder="e.g. 10002"
                        required
                        type="number"
                        value={zimraDeviceId}
                      />
                    </label>
                    <label className="form-field">
                      <span>Model name <span className="required-mark">*</span></span>
                      <input
                        onChange={(event) => setModelName(event.target.value)}
                        placeholder="e.g. Server"
                        required
                        value={modelName}
                      />
                    </label>
                    <label className="form-field">
                      <span>Model version <span className="required-mark">*</span></span>
                      <input
                        onChange={(event) => setModelVersion(event.target.value)}
                        placeholder="e.g. v1"
                        required
                        value={modelVersion}
                      />
                    </label>
                  </>
                ) : (
                  <label className="form-field">
                    <span>Device name <span className="required-mark">*</span></span>
                    <input
                      onChange={(event) => setName(event.target.value)}
                      placeholder="e.g. Borrowdale counter"
                      required
                      value={name}
                    />
                  </label>
                )}
                <label className="form-field">
                  <span>Serial number <span className="required-mark">*</span></span>
                  <input
                    maxLength={20}
                    onChange={(event) => setSerialNumber(event.target.value)}
                    placeholder="e.g. DEV-001"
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
                <h2>{isLive ? "Review local device metadata" : "Review demo setup"}</h2>
                <p>
                  {isLive
                    ? "Confirm the details before saving this device record locally."
                    : "Confirm the sample details before adding this device to the demo."}
                </p>
                <div className="review-card">
                  <div><span>Business account</span><strong>{business?.name || "Not available"}</strong></div>
                  <div><span>Branch</span><strong>{branch || "Not provided"}</strong></div>
                  {isLive ? (
                    <>
                      <div><span>Environment</span><strong>{environment}</strong></div>
                      <div><span>FDMS device ID</span><strong>{zimraDeviceId || "Not provided"}</strong></div>
                      <div><span>Model</span><strong>{modelName} {modelVersion}</strong></div>
                    </>
                  ) : (
                    <div><span>Device name</span><strong>{name || "Not provided"}</strong></div>
                  )}
                  <div><span>Serial number</span><strong>{serialNumber || "Not provided"}</strong></div>
                  <div>
                    <span>Registration status</span>
                    <strong className="review-demo-status">
                      {isLive
                        ? "Pending · not registered with ZIMRA"
                        : "Demo only · not registered"}
                    </strong>
                  </div>
                </div>
                <ScenarioNote>
                  {isLive
                    ? "This device will be saved locally as pending and is not registered with ZIMRA. No activation key, certificate, or FDMS request is used."
                    : "The device will appear as an unregistered demo device. No taxpayer information, activation key, certificate, or FDMS request is used."}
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
                  {saving
                    ? isLive
                      ? "Saving device…"
                      : "Adding demo device…"
                    : isLive
                      ? "Save local device"
                      : "Add demo device"}
                  <Check size={16} />
                </button>
              )}
            </div>
          </form>
        </section>

        <aside className="wizard-aside">
          <div className="wizard-aside-icon"><CircleHelp size={20} /></div>
          <h3>What happens during ZIMRA registration?</h3>
          <p>
            A full registration flow verifies taxpayer details, issues a device
            certificate, and syncs configuration with FDMS. Those steps are
            deliberately blocked until ZIMRA test access and vectors are available.
          </p>
          <Link className="text-link" href="/devices">
            Back to device list <ArrowRight size={14} />
          </Link>
        </aside>
      </div>
    </>
  );
}
