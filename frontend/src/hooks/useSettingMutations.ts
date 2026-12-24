import { useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";
import { recoverAuthThenRetry } from "@/hooks/api/authRecovery";
import { useAuthRecoveryService } from "@/hooks/auth/authRecoveryContext";
import { mapSettingResponse } from "@/hooks/userSettingState";
import { useUserSetting } from "@/hooks/useUserSetting";
import { apiClient } from "@/lib/api-client";
import { crossTabEventService } from "@/services/crossTabEventBus";
import { CROSS_TAB_EVENT_TYPE } from "@/services/crossTabEvents";
import {
  updateAttachmentsSettingsApiUsersMeSettingsAttachmentsPut,
  updateChatSettingsApiUsersMeSettingsChatPut,
  updateDisplaySettingsApiUsersMeSettingsDisplayPut,
  updateMediaCleanupSettingsApiUsersMeSettingsMediaCleanupPut,
  updateModelRuntimeSettingsApiUsersMeSettingsModelRuntimePut,
  updateModelUserMetadataApiUsersMeModelsMetadataPut,
  updateNotificationsSettingsApiUsersMeSettingsNotificationsPut,
} from "@/types/api";
import type {
  UpdateAttachmentsSettingRequest,
  UpdateChatSettingRequest,
  UpdateDisplaySettingRequest,
  UpdateMediaCleanupSettingRequest,
  UpdateModelRuntimeSettingRequest,
  UpdateModelUserMetadataRequest,
  UpdateNotificationsSettingRequest,
  UserSettingResponse,
} from "@/types/api/types.gen";

const definedBody = <T extends Record<string, unknown>>(body: T): T => {
  const filtered = { ...body };
  for (const key of Object.keys(filtered)) {
    if (filtered[key] === undefined) {
      delete filtered[key];
    }
  }
  return filtered;
};

export const useSettingMutations = () => {
  const { syncSetting } = useUserSetting();
  const queryClient = useQueryClient();
  const authRecoveryService = useAuthRecoveryService();

  const syncSavedSetting = useCallback(
    <T extends { data?: UserSettingResponse }>(response: T) => {
      if (response.data) {
        syncSetting(response.data);
        crossTabEventService.publish({
          type: CROSS_TAB_EVENT_TYPE.SETTINGS_CHANGED,
          payload: {},
        });
      }
      return response.data ? mapSettingResponse(response.data) : undefined;
    },
    [syncSetting],
  );

  return {
    updateDisplaySetting: useCallback(
      async (body: UpdateDisplaySettingRequest) => {
        const response = await recoverAuthThenRetry(
          authRecoveryService,
          queryClient,
          () =>
            updateDisplaySettingsApiUsersMeSettingsDisplayPut({
              client: apiClient,
              body: definedBody(body),
            }),
          { mode: "authenticated-only" },
        );
        return syncSavedSetting(response);
      },
      [authRecoveryService, queryClient, syncSavedSetting],
    ),
    updateChatSetting: useCallback(
      async (body: UpdateChatSettingRequest) => {
        const response = await recoverAuthThenRetry(
          authRecoveryService,
          queryClient,
          () =>
            updateChatSettingsApiUsersMeSettingsChatPut({
              client: apiClient,
              body: definedBody(body),
            }),
          { mode: "authenticated-only" },
        );
        return syncSavedSetting(response);
      },
      [authRecoveryService, queryClient, syncSavedSetting],
    ),
    updateAttachmentsSetting: useCallback(
      async (body: UpdateAttachmentsSettingRequest) => {
        const response = await recoverAuthThenRetry(
          authRecoveryService,
          queryClient,
          () =>
            updateAttachmentsSettingsApiUsersMeSettingsAttachmentsPut({
              client: apiClient,
              body: definedBody(body),
            }),
          { mode: "authenticated-only" },
        );
        return syncSavedSetting(response);
      },
      [authRecoveryService, queryClient, syncSavedSetting],
    ),
    updateNotificationsSetting: useCallback(
      async (body: UpdateNotificationsSettingRequest) => {
        const response = await recoverAuthThenRetry(
          authRecoveryService,
          queryClient,
          () =>
            updateNotificationsSettingsApiUsersMeSettingsNotificationsPut({
              client: apiClient,
              body: definedBody(body),
            }),
          { mode: "authenticated-only" },
        );
        return syncSavedSetting(response);
      },
      [authRecoveryService, queryClient, syncSavedSetting],
    ),
    updateMediaCleanupSetting: useCallback(
      async (body: UpdateMediaCleanupSettingRequest) => {
        const response = await recoverAuthThenRetry(
          authRecoveryService,
          queryClient,
          () =>
            updateMediaCleanupSettingsApiUsersMeSettingsMediaCleanupPut({
              client: apiClient,
              body: definedBody(body),
            }),
          { mode: "authenticated-only" },
        );
        return syncSavedSetting(response);
      },
      [authRecoveryService, queryClient, syncSavedSetting],
    ),
    updateModelRuntimeSetting: useCallback(
      async (body: UpdateModelRuntimeSettingRequest) => {
        const response = await recoverAuthThenRetry(
          authRecoveryService,
          queryClient,
          () =>
            updateModelRuntimeSettingsApiUsersMeSettingsModelRuntimePut({
              client: apiClient,
              body: definedBody(body),
            }),
          { mode: "authenticated-only" },
        );
        return syncSavedSetting(response);
      },
      [authRecoveryService, queryClient, syncSavedSetting],
    ),
    updateModelUserMetadata: useCallback(
      async (body: UpdateModelUserMetadataRequest) => {
        const response = await recoverAuthThenRetry(
          authRecoveryService,
          queryClient,
          () =>
            updateModelUserMetadataApiUsersMeModelsMetadataPut({
              client: apiClient,
              body: definedBody(body),
            }),
          { mode: "authenticated-only" },
        );
        return syncSavedSetting(response);
      },
      [authRecoveryService, queryClient, syncSavedSetting],
    ),
  };
};
