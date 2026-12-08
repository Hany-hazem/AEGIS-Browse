import React, { useEffect, useState } from "react";

export default function HealthBadge({ client, t }) {
  const [health, setHealth] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const res = await client.getHealth();
        if (active) {
          setHealth(res);
          setFailed(false);
        }
      } catch {
        if (active) setFailed(true);
      }
    }
    load();
    const timer = setInterval(load, 30000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [client]);

  if (!health && !failed) {
    return (
      <span className="health-pill">
        <span className="dot dot-muted" />
        <span>{t("healthChecking")}</span>
      </span>
    );
  }

  const online = !failed && health?.worker === "online";
  const fallbackKey =
    health?.openrouter === "enabled"
      ? "healthFallbackEnabled"
      : health?.openrouter === "quota_exhausted"
        ? "healthFallbackQuota"
        : "healthFallbackDisabled";

  return (
    <span
      className="health-pill"
      title={health ? t("healthFallback", { state: t(fallbackKey) }) : ""}
    >
      <span className={`dot ${online ? "dot-green" : "dot-red"}`} />
      <span>{online ? t("healthOnline") : t("healthOffline")}</span>
      {!online && health?.openrouter === "enabled" ? (
        <span className="muted">({t("healthFallback", { state: t(fallbackKey) })})</span>
      ) : null}
    </span>
  );
}
