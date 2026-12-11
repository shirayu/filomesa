/** CLI entrypoint for the fixed-inventory call-index coupling check. */

import { isCli, runCli } from "../../../lib/lint-runner";
import { runCheck } from "../../../packages/test_quality/call_index_coupling";

export { runCheck };

if (isCli(import.meta.url)) {
  void runCli(() => runCheck(), "Call-index coupling inventory has no violations.");
}
