const localBackend =
  typeof window !== "undefined" &&
  ["localhost", "127.0.0.1"].includes(window.location.hostname) &&
  window.location.port === "3000"
    ? `${window.location.protocol}//${window.location.hostname}:8000`
    : null;

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.trim().replace(/\/+$/, "") ||
  localBackend ||
  (typeof window === "undefined" ? "http://localhost:8000" : window.location.origin);
