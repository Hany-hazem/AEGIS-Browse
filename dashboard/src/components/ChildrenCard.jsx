import React, { useState } from "react";

const OS = { win: "Windows", linux: "Linux", mac: "macOS", android: "Android", cros: "ChromeOS" };

function day(iso) {
  return iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "—";
}

// Children & devices: rename a child, name a device, move it to another child (a reinstall or a second computer),
// or remove it. A removed device is signed out; its history stays with the child.
export default function ChildrenCard({ client, kids, t, onChanged }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function run(fn) {
    setBusy(true);
    setError("");
    try {
      await fn();
      await onChanged();
    } catch {
      setError(t("childrenSaveError"));
    } finally {
      setBusy(false);
    }
  }

  function rename(k) {
    const name = window.prompt(t("childRenamePrompt"), k.name);
    if (name && name.trim() && name.trim() !== k.name) run(() => client.renameChild(k.child_id, name.trim().slice(0, 40)));
  }

  function label(d) {
    const v = window.prompt(t("deviceLabelPrompt"), d.label || "");
    if (v !== null) run(() => client.updateDevice(d.device_id, { label: v.trim().slice(0, 40) }));
  }

  function retire(d) {
    if (window.confirm(t("deviceRetireConfirm"))) run(() => client.updateDevice(d.device_id, { active: false }));
  }

  return (
    <div className="card">
      <h2 style={{ marginTop: 0 }}>{t("childrenTitle")}</h2>
      <p className="muted" style={{ marginTop: 0 }}>{t("childrenDesc")}</p>
      {error ? <div className="error-box" role="alert">{error}</div> : null}
      {kids.map((k) => (
        <div key={k.child_id} className="child-block">
          <div className="child-head">
            <strong>{k.name}</strong> <span className="muted">({k.age_band})</span>
            <button type="button" className="btn btn-sm" disabled={busy} onClick={() => rename(k)}>
              {t("childRenameBtn")}
            </button>
          </div>
          <ul className="device-list">
            {k.devices.map((d) => (
              <li key={d.device_id} className={d.active ? "" : "device-retired"}>
                <div>
                  <div>
                    {d.label || OS[d.platform] || t("deviceUnnamed")}
                    {!d.active ? <span className="muted"> · {t("deviceRetired")}</span> : null}
                  </div>
                  <div className="muted" style={{ fontSize: "0.82rem" }}>
                    {t("devicePaired")} {day(d.paired_at)} · {t("deviceLastSeen")} {day(d.last_seen)} ·{" "}
                    <span className="code-tag">{d.device_id.slice(0, 8)}</span>
                  </div>
                </div>
                <div className="device-actions">
                  <button type="button" className="btn btn-sm" disabled={busy} onClick={() => label(d)}>
                    {t("deviceLabelBtn")}
                  </button>
                  {kids.length > 1 ? (
                    <select
                      className="select"
                      style={{ width: "auto" }}
                      disabled={busy}
                      value={k.child_id}
                      aria-label={t("deviceMoveLabel")}
                      onChange={(e) => run(() => client.updateDevice(d.device_id, { child_id: e.target.value }))}
                    >
                      {kids.map((o) => (
                        <option key={o.child_id} value={o.child_id}>
                          {o.child_id === k.child_id ? t("deviceBelongsTo") : t("deviceMoveTo")} {o.name}
                        </option>
                      ))}
                    </select>
                  ) : null}
                  {d.active ? (
                    <button type="button" className="btn btn-sm" disabled={busy} onClick={() => retire(d)}>
                      {t("deviceRetireBtn")}
                    </button>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}
