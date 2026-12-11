/** CLI entrypoint for the assertion-quality inventory closure check (TypeScript rule slice). */

import { isCli, runCli } from "../../../lib/lint-runner";
import { runCheck } from "../../../packages/test_quality/assertion_inventory";

export { runCheck };

if (isCli(import.meta.url)) {
  void runCli(() => runCheck(), "Assertion inventory closure check passed.");
}
