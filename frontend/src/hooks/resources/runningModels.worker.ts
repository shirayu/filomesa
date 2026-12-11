import { openRunningModelsConnection } from "./runningModelsConnection";
import { createRunningModelsHub, type RunningModelsHubPort } from "./runningModelsHub";

// The shared worker's entry: every tab of the origin connects here, and the hub holds the single stream.
const hub = createRunningModelsHub(openRunningModelsConnection);

addEventListener("connect", (event) => {
  if (!(event instanceof MessageEvent)) return;
  const [port] = event.ports;
  if (port) hub.attach(port satisfies RunningModelsHubPort);
});
