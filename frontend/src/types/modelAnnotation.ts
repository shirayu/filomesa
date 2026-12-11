import type { ReactNode } from "react";
import type { ModelLabelDefinition, ModelSetting, ModelSettingUpdate } from "@/types/api/types.gen";
import type { ModelAnnotationKey } from "@/types/semantic-types.gen";
import type { ModelDetailInfo } from "@/utils/modelDetailInfo";

export type ModelAnnotationSubject = {
  modelId: string;
  modelName: string;
  currentPreference: ModelSetting | null;
  preferenceKey?: ModelAnnotationKey | null;
  labelDefinitions: ModelLabelDefinition[];
  model?: ModelDetailInfo | null;
};

export type ModelAnnotationPersistence = {
  onSave: (preference: ModelSettingUpdate, preferenceKey?: ModelAnnotationKey) => Promise<void> | void;
  onReloadLabelDefinitions?: () => Promise<void>;
};

export type ModelAnnotationPopoverProps = {
  subject: ModelAnnotationSubject;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  persistence: ModelAnnotationPersistence;
  children: ReactNode;
};
