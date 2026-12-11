import { z } from "zod";
import { ROUTES } from "@/constants";
import { parseWorkflowId } from "@/types/semantic-types.gen";
import { fromWorkflowMini62IdCsvSafe, isWorkflowMini62Id, toWorkflowMini62Id } from "@/utils/workflowMini62Id";

export type ChatUrlParams = {
  temp?: true;
  model?: string;
  workflow?: string;
  messageId?: string;
};

export const CHAT_STATE_PARAMS = ["model", "workflow", "messageId"] as const satisfies readonly (keyof ChatUrlParams)[];

const chatUrlParamsSchema = z
  .object({
    temp: z.literal("true").optional(),
    model: z.string().trim().min(1).optional(),
    workflow: z.string().trim().min(1).optional(),
    messageId: z.string().trim().min(1).optional(),
  })
  .partial();

const KNOWN_PARAM_ORDER: Array<keyof ChatUrlParams> = ["model", "temp", "workflow", "messageId"];

const isKnownChatUrlParam = (value: string): value is keyof ChatUrlParams =>
  KNOWN_PARAM_ORDER.some((parameter) => parameter === value);

export const parseChatUrlParams = (searchParams: URLSearchParams): ChatUrlParams => {
  const candidate = {
    temp: searchParams.get("temp") ?? undefined,
    model: searchParams.get("model") ?? undefined,
    workflow: searchParams.get("workflow") ?? undefined,
    messageId: searchParams.get("messageId") ?? undefined,
  };

  const result = chatUrlParamsSchema.safeParse(candidate);
  if (!result.success) {
    return {};
  }

  const { temp, model, workflow, messageId } = result.data;

  return {
    temp: temp === "true" ? true : undefined,
    model: model ?? undefined,
    workflow: workflow ? fromWorkflowMini62IdCsvSafe(workflow) : undefined,
    messageId: messageId ?? undefined,
  };
};

export const toWorkflowQueryValue = (workflow: string): string => {
  const tokens = workflow
    .split(",")
    .map((value) => value.trim())
    .filter((value) => value.length > 0);

  return tokens
    .map((token) => {
      if (isWorkflowMini62Id(token)) {
        return token;
      }
      return toWorkflowMini62Id(parseWorkflowId(token));
    })
    .join(",");
};

export const buildSortedSearchParams = (base: URLSearchParams, params: ChatUrlParams): URLSearchParams => {
  const next = new URLSearchParams();

  Array.from(base.entries())
    .filter(([key]) => !isKnownChatUrlParam(key))
    .sort(([a], [b]) => a.localeCompare(b))
    .forEach(([key, value]) => {
      next.append(key, value);
    });

  KNOWN_PARAM_ORDER.forEach((key) => {
    if (!params[key]) {
      return;
    }
    if (key === "temp") {
      next.append("temp", "true");
      return;
    }
    const value = params[key];
    if (value) {
      if (key === "workflow") {
        next.append(key, toWorkflowQueryValue(value));
        return;
      }
      next.append(key, value);
    }
  });

  return next;
};

export const getSortedChatSearchParams = (params: ChatUrlParams): URLSearchParams => {
  return buildSortedSearchParams(new URLSearchParams(), params);
};

export interface BuildChatUrlOptions {
  basePath?: string;
  temp?: boolean;
  model?: string;
  workflow?: string;
  messageId?: string;
}

export const buildChatUrl = ({
  basePath = ROUTES.CHAT,
  temp,
  model,
  workflow,
  messageId,
}: BuildChatUrlOptions = {}): string => {
  const params: ChatUrlParams = {};

  if (temp) {
    params.temp = true;
  }

  if (model) {
    params.model = model;
  }
  if (workflow) {
    params.workflow = workflow;
  }
  if (messageId) {
    params.messageId = messageId;
  }

  const searchParams = getSortedChatSearchParams(params);
  const query = searchParams.toString();

  return query ? `${basePath}?${query}` : basePath;
};
