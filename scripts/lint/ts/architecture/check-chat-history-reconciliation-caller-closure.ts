import { isCli, runCli } from "../../../lib/lint-runner";
import { runCheck } from "../../../packages/chat_history_reconciliation_caller_closure/check";

export { runCheck };

if (isCli(import.meta.url)) {
  void runCli(
    runCheck,
    "Chat history reconciliation accepted-apply caller inventory is closed and every caller routes through the exact-acceptance port.",
  );
}
