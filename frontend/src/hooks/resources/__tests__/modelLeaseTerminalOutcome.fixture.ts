export const MODEL_LEASE_TERMINAL_OUTCOMES = [
  { terminal: "success", execution: "resolve", result: { streamStatus: "finished" } },
  { terminal: "stop", execution: "resolve", result: { streamStatus: "aborted" } },
  { terminal: "abort", execution: "reject", result: new Error("stream aborted") },
  { terminal: "stream error", execution: "resolve", result: { streamStatus: "error" } },
  { terminal: "chat route departure", execution: "reject", result: new Error("route departure aborted stream") },
] as const;
