import { v7 as uuidv7 } from "uuid";
import {
  type ClientAttachmentId,
  trustedClientAttachmentId as trustedGeneratedClientAttachmentId,
} from "./semantic-types.gen";

export type { ClientAttachmentId } from "./semantic-types.gen";

export const trustedClientAttachmentId = trustedGeneratedClientAttachmentId;

export const createClientAttachmentId = (): ClientAttachmentId => trustedClientAttachmentId(uuidv7());
