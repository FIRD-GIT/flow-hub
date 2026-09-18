export const COLORS = {
  bg: "#0a0e1a",
  surface: "#111827",
  blue: "#00d9ff",
  green: "#00ff88",
  red: "#ff3366",
  text: "#ffffff",
  muted: "#a0a0a0",
};

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export const TRADING_SYMBOLS = ["BTCUSDT", "ETHUSDT", "XAUUSD", "EURUSD"];

export const JOB_SOURCES = [
  "adzuna",
  "reed",
  "github_jobs",
  "gradcracker",
  "indeed",
  "manual",
];