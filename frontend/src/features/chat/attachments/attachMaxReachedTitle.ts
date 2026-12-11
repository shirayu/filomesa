import type { TFunction } from "i18next";
import { IMAGE_MAX_PER_MESSAGE } from "@/types/api/contracts.gen";

interface AttachMaxReachedTitleInput {
  isAttachDisabled: boolean;
  imageAttachDisabled: boolean;
  isSettingLoading: boolean;
  t: TFunction;
}

/**
 * Explains a disabled attach button only when the image limit is the cause: a loading setting or an
 * unsupported image input already disables it for another reason.
 */
export const getAttachMaxReachedTitle = ({
  isAttachDisabled,
  imageAttachDisabled,
  isSettingLoading,
  t,
}: AttachMaxReachedTitleInput): string | undefined =>
  isAttachDisabled && !imageAttachDisabled && !isSettingLoading
    ? t("chat.attachment.maxReached", { max: IMAGE_MAX_PER_MESSAGE })
    : undefined;
