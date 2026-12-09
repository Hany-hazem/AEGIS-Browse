import React, { useEffect, useState } from "react";
import { fetchVersion, VERSION_FALLBACK } from "../api/client";

const httpsOnly = (u) => (/^https:\/\//.test(u || "") ? u : undefined);

// Download the AEGIS browser (beta) for the teen's computer: Windows or Linux.
export default function DownloadCard({ t }) {
  const [v, setV] = useState(VERSION_FALLBACK);

  useEffect(() => {
    let live = true;
    fetchVersion().then((x) => live && x && setV(x));
    return () => {
      live = false;
    };
  }, []);

  return (
    <div className="card download-card">
      <div className="download-head">
        <h2 style={{ margin: 0 }}>{t("downloadTitle")}</h2>
        <span className="status-badge badge-yellow">{t("betaBadge")}{v.latest ? ` · ${v.latest}` : ""}</span>
      </div>
      <p className="muted" style={{ margin: "6px 0 12px" }}>{t("downloadBody")}</p>
      <div className="download-actions">
        <a className="btn btn-primary" href={httpsOnly(v.downloads?.windows)} rel="noopener noreferrer">
          {t("downloadWindows")}
        </a>
        <a className="btn" href={httpsOnly(v.downloads?.linux)} rel="noopener noreferrer">
          {t("downloadLinux")}
        </a>
        <a className="btn btn-sm" href={httpsOnly(v.download_page)} target="_blank" rel="noopener noreferrer">
          {t("downloadAll")}
        </a>
      </div>
      <p className="muted" style={{ margin: "10px 0 0", fontSize: "0.86rem" }}>{t("downloadNote")}</p>
    </div>
  );
}
