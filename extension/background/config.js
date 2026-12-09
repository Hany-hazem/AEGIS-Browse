// The one place for the API address (brief Task 4 §6). A dev build can override it:
//   browser.storage.local.set({api_base: "http://127.0.0.1:8200"})
const AEGIS_CONFIG = {
  API_BASE: "https://aegis-agent-1qo0.onrender.com",
  CLASSIFY_TIMEOUT_MS: 25000,   // brief: 15 s + server FIFO queue wait, then fail closed
  CLASSIFY_CONCURRENCY: 2,      // client-side FIFO + active-tab queue matching server concurrency
  REPORT_EVERY_MIN: 10,
  FEED_REFRESH_MIN: 360,
  EVENT_DAYS: 7,
  VAULT_DAYS: 14,
  FEEDS: {
    urlhaus: "https://urlhaus.abuse.ch/downloads/text_online/",
    openphish: "https://openphish.com/feed.txt",
  },
};
