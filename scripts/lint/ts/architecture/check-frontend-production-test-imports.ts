import { isCli, runCli } from "../../../lib/lint-runner";
import { runCheck } from "../../../packages/frontend_boundaries/production_test_imports";

export { runCheck };

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Production frontend sources do not import test-only modules.");
}
