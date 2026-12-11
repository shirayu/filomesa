/** CLI entrypoint for the TypeScript trivial expectation check. */

import { isCli, runCli } from "../../../lib/lint-runner";
import { runCheck } from "../../../packages/test_quality/trivial_expect";

export { runCheck };

if (isCli(import.meta.url)) {
  void runCli(() => runCheck(), "Trivial expectation check passed.");
}
