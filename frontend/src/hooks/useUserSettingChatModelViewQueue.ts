import type { UpdateChatSettingRequest, UserSettingResponse } from "@/types/api/types.gen";
import {
  applyChatModelViewPatch,
  type ChatModelViewPatch,
  type ChatModelViewSettings,
  fromApiChatModelView,
  toApiChatModelView,
} from "@/utils/modelMeta";
import { mapSettingResponse, type UserSetting } from "./userSettingState";

export type ChatModelViewSave = (request: UpdateChatSettingRequest) => Promise<UserSettingResponse | undefined>;

export type ChatModelViewSaveFailure = (error: unknown) => void;

export type QueuedChatModelViewPatch = {
  patch: ChatModelViewPatch;
  save: ChatModelViewSave;
  onError: ChatModelViewSaveFailure;
};

export type ChatModelViewSaveBatch = QueuedChatModelViewPatch[];

export type ChatModelViewSaveState = {
  acknowledgedSettings: ChatModelViewSettings;
  pendingPatches: QueuedChatModelViewPatch[];
  inFlightBatches: ChatModelViewSaveBatch[];
  saveTimer: ReturnType<typeof setTimeout> | null;
  saveChain: Promise<void>;
  externalSnapshotPending: boolean;
};

export const applyQueuedChatModelViewPatches = (
  settings: ChatModelViewSettings,
  inFlightBatches: ChatModelViewSaveBatch[],
  pendingPatches: QueuedChatModelViewPatch[],
): ChatModelViewSettings =>
  [...inFlightBatches.flat(), ...pendingPatches].reduce(
    (current, queued) => applyChatModelViewPatch(current, queued.patch),
    settings,
  );

const removeChatModelViewBatch = (saveState: ChatModelViewSaveState, batch: ChatModelViewSaveBatch): void => {
  saveState.inFlightBatches = saveState.inFlightBatches.filter((candidate) => candidate !== batch);
};

export const hasActiveChatModelViewSave = (saveState: ChatModelViewSaveState): boolean =>
  saveState.pendingPatches.length > 0 || saveState.inFlightBatches.length > 0 || saveState.saveTimer !== null;

export type SetSetting = (updater: (current: UserSetting) => UserSetting) => void;

export function applyChatModelViewSaveSuccess(
  saveState: ChatModelViewSaveState,
  batch: ChatModelViewSaveBatch,
  savedSetting: UserSettingResponse | undefined,
  mounted: boolean,
  setSetting: SetSetting,
): void {
  const nextSettings = applyQueuedChatModelViewPatches(saveState.acknowledgedSettings, [], batch);
  const savedSettings = fromApiChatModelView(
    savedSetting?.settings?.chat?.chat_model_view ?? toApiChatModelView(nextSettings),
  );
  saveState.acknowledgedSettings = savedSettings;
  removeChatModelViewBatch(saveState, batch);
  if (!mounted) return;

  const queuedSettings = applyQueuedChatModelViewPatches(
    savedSettings,
    saveState.inFlightBatches,
    saveState.pendingPatches,
  );
  const mappedSetting = savedSetting ? mapSettingResponse(savedSetting) : null;
  setSetting((current) => ({
    ...(mappedSetting ?? current),
    chat_model_view: toApiChatModelView(queuedSettings),
  }));
}

export function applyChatModelViewSaveFailure(
  saveState: ChatModelViewSaveState,
  batch: ChatModelViewSaveBatch,
  error: unknown,
  mounted: boolean,
  setSetting: SetSetting,
): void {
  removeChatModelViewBatch(saveState, batch);
  if (mounted) {
    const queuedSettings = applyQueuedChatModelViewPatches(
      saveState.acknowledgedSettings,
      saveState.inFlightBatches,
      saveState.pendingPatches,
    );
    setSetting((current) => ({ ...current, chat_model_view: toApiChatModelView(queuedSettings) }));
  }
  batch[0].onError(error);
}
