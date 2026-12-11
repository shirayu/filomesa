import { parentPort, workerData } from "node:worker_threads";

const { channelName, mode } = workerData;
const channel = new BroadcastChannel(channelName);

if (mode === "receiver") {
  channel.onmessage = (event) => {
    parentPort.postMessage(`received:${event.data}`);
    channel.close();
    parentPort.postMessage("done");
  };
} else {
  channel.postMessage("hello-from-sender");
  channel.close();
  parentPort.postMessage("done");
}
