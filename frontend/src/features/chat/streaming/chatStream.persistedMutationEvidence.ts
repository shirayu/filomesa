import type { PersistedMutationEvidenceByStep, PersistedMutationExecutionEvidence } from "@/types/api/contracts.gen";
import {
  PERSISTED_MUTATION_CALLER_KIND,
  PERSISTED_MUTATION_CONFLICT_POLICY,
  PERSISTED_MUTATION_ID,
  PERSISTED_MUTATION_REVISION_BATON_SOURCE,
  PERSISTED_MUTATION_STEP_KIND,
  PERSISTED_MUTATION_STREAM_KIND,
} from "@/types/api/contracts.gen";
import { parseMessageId, parseSessionId, parseSessionRevision } from "@/types/semantic-types.gen";

const PERSISTED_MUTATION_EVIDENCE_FIELDS = new Set([
  "mutation_id",
  "persisted_step_kind",
  "conflict_policy",
  "source",
  "caller_kind",
  "session_id",
  "session_revision",
  "message_id",
  "deleted_source_message_id",
  "stream_kind",
  "replayed",
]);

export const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);
export const hasOnlyAllowedFields = (value: Record<string, unknown>, allowedFields: ReadonlySet<string>): boolean =>
  Object.keys(value).every((field) => allowedFields.has(field));
const isClosedValue = <Value extends string>(value: unknown, values: Record<string, Value>): value is Value =>
  typeof value === "string" && Object.values(values).some((candidate) => candidate === value);

const parsePersistedMutationEvidenceHeader = (value: unknown) => {
  if (!isRecord(value) || !hasOnlyAllowedFields(value, PERSISTED_MUTATION_EVIDENCE_FIELDS)) return null;
  const mutationPolicy = value.mutation_id;
  const persistedStepKind = value.persisted_step_kind;
  const conflictPolicy = value.conflict_policy;
  const revisionBatonSource = value.source;
  const callerKind = value.caller_kind;
  const sessionId = value.session_id;
  const unvalidatedRevision = value.session_revision;
  const replayed = value.replayed;
  if (
    !isClosedValue(mutationPolicy, PERSISTED_MUTATION_ID) ||
    !isClosedValue(persistedStepKind, PERSISTED_MUTATION_STEP_KIND) ||
    !isClosedValue(conflictPolicy, PERSISTED_MUTATION_CONFLICT_POLICY) ||
    !isClosedValue(revisionBatonSource, PERSISTED_MUTATION_REVISION_BATON_SOURCE) ||
    !isClosedValue(callerKind, PERSISTED_MUTATION_CALLER_KIND) ||
    typeof sessionId !== "string" ||
    typeof unvalidatedRevision !== "number" ||
    typeof replayed !== "boolean"
  )
    return null;
  try {
    return {
      mutationPolicy,
      persistedStepKind,
      conflictPolicy,
      revisionBatonSource,
      callerKind,
      sessionId: parseSessionId(sessionId),
      sessionRevision: parseSessionRevision(unvalidatedRevision),
      replayed,
      record: value,
    };
  } catch {
    return null;
  }
};

export const parsePersistedMutationEvidence = (value: unknown): PersistedMutationExecutionEvidence | null => {
  const header = parsePersistedMutationEvidenceHeader(value);
  if (header === null) return null;
  try {
    const evidence: PersistedMutationExecutionEvidence = {
      // lint: primitive-type-exempt - generated persisted mutation policy field, not a domain identifier
      mutation_id: header.mutationPolicy,
      persisted_step_kind: header.persistedStepKind,
      conflict_policy: header.conflictPolicy,
      source: header.revisionBatonSource,
      caller_kind: header.callerKind,
      session_id: header.sessionId,
      session_revision: header.sessionRevision,
      replayed: header.replayed,
    };
    for (const field of ["message_id", "deleted_source_message_id"] as const) {
      if (!(field in header.record)) continue;
      const candidate = header.record[field];
      if (candidate === null) {
        evidence[field] = null;
        continue;
      }
      if (typeof candidate !== "string") return null;
      evidence[field] = parseMessageId(candidate);
    }
    if ("stream_kind" in header.record) {
      if (header.record.stream_kind === null) evidence.stream_kind = null;
      else if (isClosedValue(header.record.stream_kind, PERSISTED_MUTATION_STREAM_KIND))
        evidence.stream_kind = header.record.stream_kind;
      else return null;
    }
    return evidence;
  } catch {
    return null;
  }
};

export const parseEvidenceByStep = (value: unknown): PersistedMutationEvidenceByStep | null => {
  if (!isRecord(value)) return null;
  const evidenceByStep: PersistedMutationEvidenceByStep = {};
  for (const [step, candidate] of Object.entries(value)) {
    if (!isClosedValue(step, PERSISTED_MUTATION_STEP_KIND)) return null;
    const evidence = parsePersistedMutationEvidence(candidate);
    if (evidence === null || evidence.persisted_step_kind !== step) return null;
    evidenceByStep[step] = evidence;
  }
  return evidenceByStep;
};
