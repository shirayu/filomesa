import { isCli, runCli } from "../../../lib/lint-runner";
import { runCheck } from "../../../packages/cast_inventory/never_casts";

export { runCheck };

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No TypeScript assertions to `never` found.");
}
