import type { ChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";

type SaveOperation<T> = () => Promise<T>;

const queues = new Map<ChatBoundaryKey, Promise<void>>();

// Legacy boundary ordering for save callers that already enter the revision-aware service path.
// It must not own or supply expected revisions for existing persisted session mutations.
export const runSerializedChatSave = <T>(boundaryKey: ChatBoundaryKey, operation: SaveOperation<T>): Promise<T> => {
  const previous = queues.get(boundaryKey);
  const result = previous ? previous.catch(() => undefined).then(operation) : operation();
  const tail = result.then(
    () => undefined,
    () => undefined,
  );
  queues.set(boundaryKey, tail);

  void tail.then(() => {
    if (queues.get(boundaryKey) === tail) {
      queues.delete(boundaryKey);
    }
  });
  return result;
};

export const resetSerializedChatSaveQueueForTest = (): void => {
  queues.clear();
};
