import { v5 as uuidV5 } from "uuid";
import {
  parseActionId,
  parseApiKeyId,
  parseAudioPartIdentity,
  parseAuditLogId,
  parseAuthSessionGeneration,
  parseAuthSessionId,
  parseByteSize,
  parseChatBoundaryKey,
  parseChatNotificationScopeId,
  parseClientAttachmentId,
  parseCookieName,
  parseCookieValue,
  parseCrossTabEventId,
  parseCrossTabSourceId,
  parseDurationMilliseconds,
  parseDurationSeconds,
  parseErrorId,
  parseExportJobId,
  parseGenerationEpisodeId,
  parseImagePartIdentity,
  parseMediaAssetId,
  parseMessageId,
  parseModelAnnotationKey,
  parseModelLabelGroupId,
  parseModelLabelId,
  parseModelMatchKey,
  parseOperationId,
  parseOrphanCandidateId,
  parsePartId,
  parseProviderId,
  parseReconciliationEpisodeGeneration,
  parseRefreshLeaseHolderId,
  parseRequestCorrelationId,
  parseSaveSequence,
  parseScanRunId,
  parseSessionId,
  parseSessionRevision,
  parseSettlementGeneration,
  parseTextAttachmentFilename,
  parseTextAttachmentIdentity,
  parseTokenCount,
  parseUserId,
  parseWireModelId,
  parseWorkflowId,
  parseWorkflowInteractionId,
  parseWorkflowPresetId,
  parseWorkflowRunId,
  parseWorkflowStepId,
} from "@/types/semantic-types.gen";

// This namespace is test-only. UUID builders domain-separate the semantic type from
// the label so equal labels cannot accidentally produce equal values for two brands.
const TEST_LABEL_UUID_NAMESPACE = "e6a780b2-6bfa-4e69-9d5a-2c9f6ad5e2c1";
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export const testLabelToUuid = (label: string): string => uuidV5(label, TEST_LABEL_UUID_NAMESPACE);

const semanticLabelToUuid = (semanticType: string, label: string): string =>
  testLabelToUuid(`${semanticType}:${label}`);

const buildUuid = <T>(semanticType: string, parse: (value: string) => T, value: string): T =>
  parse(UUID_PATTERN.test(value) ? value : semanticLabelToUuid(semanticType, value));

const normalizeLabel = (semanticType: string, value: string): string => {
  const normalized = value
    .trim()
    .replaceAll("/", "-")
    .replace(/[\p{Cc}]+/gu, "-")
    .replace(/\s+/gu, "-");
  return normalized || `${semanticType.toLowerCase()}-fixture`;
};

const buildString = <T>(semanticType: string, parse: (value: string) => T, value: string): T =>
  parse(normalizeLabel(semanticType, value));

export const buildSessionId = (value = "session-1") => buildUuid("SessionId", parseSessionId, value);
export const buildActionId = (value = "action-1") => buildUuid("ActionId", parseActionId, value);
export const buildErrorId = (value = "error-1") => buildUuid("ErrorId", parseErrorId, value);
export const buildExportJobId = (value = "export-job-1") => buildUuid("ExportJobId", parseExportJobId, value);
export const buildChatNotificationScopeId = (value = "chat-notification-scope-1") =>
  buildUuid("ChatNotificationScopeId", parseChatNotificationScopeId, value);
export const buildRequestCorrelationId = (value = "request-1") =>
  buildUuid("RequestCorrelationId", parseRequestCorrelationId, value);
export const buildMessageId = (value = "message-1") => buildUuid("MessageId", parseMessageId, value);
export const buildUserId = (value = "user-1") => buildUuid("UserId", parseUserId, value);
export const buildApiKeyId = (value = "api-key-1") => buildUuid("ApiKeyId", parseApiKeyId, value);
export const buildAuthSessionId = (value = "auth-session-1") => buildUuid("AuthSessionId", parseAuthSessionId, value);
export const buildWorkflowId = (value = "workflow-1") => buildUuid("WorkflowId", parseWorkflowId, value);
export const buildProviderId = (value = "provider-1") => buildString("ProviderId", parseProviderId, value);
export const buildWireModelId = (value = "gpt-4o-mini") => buildString("WireModelId", parseWireModelId, value);
export const buildQualifiedWireModelId = (provider = "provider", model = "model-1") =>
  parseWireModelId(`${provider}/${model}`);
export const buildPartId = (value = "part-1") => buildUuid("PartId", parsePartId, value);
export const buildTextAttachmentFilename = (value = "fixture.txt") =>
  buildString("TextAttachmentFilename", parseTextAttachmentFilename, value);
export const buildMediaAssetId = (value = "media-asset-1") => buildUuid("MediaAssetId", parseMediaAssetId, value);
export const buildOperationId = (value = "operation-1") => buildUuid("OperationId", parseOperationId, value);
export const buildAuditLogId = (value = "audit-log-1") => buildUuid("AuditLogId", parseAuditLogId, value);
export const buildScanRunId = (value = "scan-run-1") => buildUuid("ScanRunId", parseScanRunId, value);
export const buildOrphanCandidateId = (value = "orphan-candidate-1") =>
  buildString("OrphanCandidateId", parseOrphanCandidateId, value);
export const buildWorkflowRunId = (value = "workflow-run-1") => buildString("WorkflowRunId", parseWorkflowRunId, value);
export const buildWorkflowStepId = (value = "workflow-step-1") =>
  buildString("WorkflowStepId", parseWorkflowStepId, value);
export const buildWorkflowInteractionId = (value = "workflow-interaction-1") =>
  buildString("WorkflowInteractionId", parseWorkflowInteractionId, value);
export const buildWorkflowPresetId = (value = "workflow/preset-1") =>
  parseWorkflowPresetId(`test/${normalizeLabel("WorkflowPresetId", value)}`);
export const buildModelAnnotationKey = (value = "annotation-1") =>
  buildString("ModelAnnotationKey", parseModelAnnotationKey, value);
export const buildModelMatchKey = (value = "match-1") => buildString("ModelMatchKey", parseModelMatchKey, value);
export const buildModelLabelId = (value = "label-1") => buildString("ModelLabelId", parseModelLabelId, value);
export const buildModelLabelGroupId = (value = "group-1") =>
  buildString("ModelLabelGroupId", parseModelLabelGroupId, value);

export const buildByteSize = (value = 1024) => parseByteSize(value);
export const buildDurationSeconds = (value = 30) => parseDurationSeconds(value);
export const buildTokenCount = (value = 1) => parseTokenCount(value);
export const buildSessionRevision = (value = 1) => parseSessionRevision(value);
export const buildSettlementGeneration = (value = 1) => parseSettlementGeneration(value);
export const buildDurationMilliseconds = (value = 1000) => parseDurationMilliseconds(value);
export const buildAuthSessionGeneration = (value = 1) => parseAuthSessionGeneration(value);
export const buildReconciliationEpisodeGeneration = (value = 1) => parseReconciliationEpisodeGeneration(value);

export const buildCrossTabEventId = (value = "cross-tab-event-1") =>
  buildString("CrossTabEventId", parseCrossTabEventId, value);
export const buildCrossTabSourceId = (value = "cross-tab-source-1") =>
  buildString("CrossTabSourceId", parseCrossTabSourceId, value);
export const buildGenerationEpisodeId = (value = "generation-episode-1") =>
  buildString("GenerationEpisodeId", parseGenerationEpisodeId, value);
export const buildRefreshLeaseHolderId = (value = "refresh-lease-holder-1") =>
  buildString("RefreshLeaseHolderId", parseRefreshLeaseHolderId, value);
export const buildCookieName = (value = "session") => buildString("CookieName", parseCookieName, value);
export const buildCookieValue = (value = "fixture-cookie") => buildString("CookieValue", parseCookieValue, value);
export const buildClientAttachmentId = (value = "client-attachment-1") =>
  buildString("ClientAttachmentId", parseClientAttachmentId, value);
export const buildTextAttachmentIdentity = (value = "text-attachment-1") =>
  buildString("TextAttachmentIdentity", parseTextAttachmentIdentity, value);
export const buildImagePartIdentity = (value = "image-part-1") =>
  buildString("ImagePartIdentity", parseImagePartIdentity, value);
export const buildAudioPartIdentity = (value = "audio-part-1") =>
  buildString("AudioPartIdentity", parseAudioPartIdentity, value);
export const buildChatBoundaryKey = (value = "session-1") =>
  parseChatBoundaryKey(`chat-boundary:${normalizeLabel("ChatBoundaryKey", value)}`);
export const buildSaveSequence = (value = 1) => parseSaveSequence(value);

export type SemanticTypeBuilderCase = {
  readonly type: string;
  readonly build: (label: string) => unknown;
};

// This is the exported test surface consumed by the semantic type builder contract test.
export const semanticTypeBuilderCases = [
  { type: "SessionId", build: buildSessionId },
  { type: "ActionId", build: buildActionId },
  { type: "ErrorId", build: buildErrorId },
  {
    type: "ChatNotificationScopeId",
    build: buildChatNotificationScopeId,
  },
  {
    type: "RequestCorrelationId",
    build: buildRequestCorrelationId,
  },
  { type: "MessageId", build: buildMessageId },
  { type: "UserId", build: buildUserId },
  { type: "ApiKeyId", build: buildApiKeyId },
  { type: "AuthSessionId", build: buildAuthSessionId },
  { type: "WorkflowId", build: buildWorkflowId },
  { type: "ProviderId", build: buildProviderId },
  { type: "WireModelId", build: buildWireModelId },
  { type: "PartId", build: buildPartId },
  {
    type: "TextAttachmentFilename",
    build: buildTextAttachmentFilename,
  },
  { type: "MediaAssetId", build: buildMediaAssetId },
  { type: "OperationId", build: buildOperationId },
  { type: "AuditLogId", build: buildAuditLogId },
  { type: "ScanRunId", build: buildScanRunId },
  { type: "ExportJobId", build: buildExportJobId },
  {
    type: "OrphanCandidateId",
    build: buildOrphanCandidateId,
  },
  { type: "WorkflowRunId", build: buildWorkflowRunId },
  { type: "WorkflowStepId", build: buildWorkflowStepId },
  {
    type: "WorkflowInteractionId",
    build: buildWorkflowInteractionId,
  },
  {
    type: "WorkflowPresetId",
    build: buildWorkflowPresetId,
  },
  {
    type: "ModelAnnotationKey",
    build: buildModelAnnotationKey,
  },
  { type: "ModelMatchKey", build: buildModelMatchKey },
  { type: "ModelLabelId", build: buildModelLabelId },
  {
    type: "ModelLabelGroupId",
    build: buildModelLabelGroupId,
  },
  {
    type: "ByteSize",
    build: (label) => buildByteSize(Number(label)),
  },
  {
    type: "DurationSeconds",
    build: (label) => buildDurationSeconds(Number(label)),
  },
  {
    type: "TokenCount",
    build: (label) => buildTokenCount(Number(label)),
  },
  {
    type: "SessionRevision",
    build: (label) => buildSessionRevision(Number(label)),
  },
  {
    type: "SettlementGeneration",
    build: (label) => buildSettlementGeneration(Number(label)),
  },
  {
    type: "DurationMilliseconds",
    build: (label) => buildDurationMilliseconds(Number(label)),
  },
  {
    type: "AuthSessionGeneration",
    build: (label) => buildAuthSessionGeneration(Number(label)),
  },
  {
    type: "ReconciliationEpisodeGeneration",
    build: (label) => buildReconciliationEpisodeGeneration(Number(label)),
  },
  {
    type: "CrossTabEventId",
    build: buildCrossTabEventId,
  },
  {
    type: "CrossTabSourceId",
    build: buildCrossTabSourceId,
  },
  {
    type: "GenerationEpisodeId",
    build: buildGenerationEpisodeId,
  },
  {
    type: "RefreshLeaseHolderId",
    build: buildRefreshLeaseHolderId,
  },
  { type: "CookieName", build: buildCookieName },
  { type: "CookieValue", build: buildCookieValue },
  {
    type: "ClientAttachmentId",
    build: buildClientAttachmentId,
  },
  {
    type: "TextAttachmentIdentity",
    build: buildTextAttachmentIdentity,
  },
  {
    type: "ImagePartIdentity",
    build: buildImagePartIdentity,
  },
  {
    type: "AudioPartIdentity",
    build: buildAudioPartIdentity,
  },
  {
    type: "ChatBoundaryKey",
    build: buildChatBoundaryKey,
  },
  {
    type: "SaveSequence",
    build: (label) => buildSaveSequence(Number(label)),
  },
] satisfies readonly SemanticTypeBuilderCase[];
