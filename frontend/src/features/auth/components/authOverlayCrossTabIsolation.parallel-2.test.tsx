import { defineAuthOverlayCrossTabIsolationScenario } from "./authOverlayCrossTabIsolation.testUtils";

// Cross-tab bus-proxy consumption regression (docs/cross-cutting/multi-tab.md):
// one of several physically distinct files running the same scenario
// concurrently. See authOverlayCrossTabIsolation.testUtils.tsx for why this
// needs to be several separate files rather than one file with several `it`
// blocks.
defineAuthOverlayCrossTabIsolationScenario();
