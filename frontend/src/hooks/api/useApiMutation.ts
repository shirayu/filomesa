import {
  type MutateFunctionRest,
  type MutateOptions,
  type MutationFunctionContext,
  type UseMutationOptions,
  type UseMutationResult,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import { type AuthRecoveryPolicy, recoverAuthThenRetry } from "@/hooks/api/authRecovery";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useAuthRecoveryService } from "@/hooks/auth/authRecoveryContext";
import type { HttpValidationError } from "@/types/api/types.gen";
import type { QueryErrorNotificationMeta, ReasonSpecificOperationMessageOptIn } from "@/types/notificationQuery";
import type { NotificationSource } from "@/types/notifications";
import type { AuthSessionGeneration } from "@/types/semantic-types.gen";

export type ApiMutationFailurePolicy =
  | {
      kind: "report";
      source: NotificationSource;
      operationMessage: string;
      dedupeScope?: string;
      reasonSpecificOperationMessage?: ReasonSpecificOperationMessageOptIn;
    }
  | { kind: "handled" }
  | { kind: "silent" };

export const buildMutationFailureMeta = (
  meta: Record<string, unknown> | undefined,
  failurePolicy: ApiMutationFailurePolicy,
): QueryErrorNotificationMeta => ({
  ...(meta ?? {}),
  notificationPolicy: failurePolicy.kind === "silent" ? "silent" : "handled",
});

interface ApiMutationOptions<TData, TError = HttpValidationError, TVariables = void, TContext = unknown>
  extends Omit<UseMutationOptions<TData, TError, TVariables, TContext>, "mutationFn" | "onSuccess" | "onError"> {
  mutationFn: (variables: TVariables) => Promise<TData>;
  failurePolicy: ApiMutationFailurePolicy;
  authRecoveryPolicy: AuthRecoveryPolicy<TData>;
  successMessage?: string;
  onSuccess?: (data: TData, variables: TVariables, onMutateResult: TContext | undefined, context: unknown) => void;
  onError?: (error: TError, variables: TVariables, onMutateResult: TContext | undefined, context: unknown) => void;
}

type MutationContext<TContext> = {
  readonly guarded: boolean;
  readonly authSessionGeneration: AuthSessionGeneration;
  readonly onMutateResult: TContext | undefined;
};

export const useApiMutation = <TData, TError = HttpValidationError, TVariables = void, TContext = unknown>(
  options: ApiMutationOptions<TData, TError, TVariables, TContext>,
): UseMutationResult<TData, TError, TVariables, TContext> => {
  const queryClient = useQueryClient();
  const authRecoveryService = useAuthRecoveryService();
  const { handleSuccess } = useApiErrorHandler("api");

  const {
    failurePolicy,
    successMessage,
    onSuccess,
    onError,
    onMutate,
    onSettled,
    mutationFn,
    authRecoveryPolicy,
    meta,
    ...mutationOptions
  } = options;
  const reportSource = failurePolicy.kind === "report" ? failurePolicy.source : "api";
  const { handleError } = useApiErrorHandler(reportSource);

  const runErrorHandlers = (error: TError, vars: TVariables, onMutateResult: TContext | undefined) => {
    if (failurePolicy.kind === "report") {
      handleError(
        error,
        failurePolicy.operationMessage,
        failurePolicy.dedupeScope,
        failurePolicy.reasonSpecificOperationMessage,
      );
    }
    onError?.(error, vars, onMutateResult, undefined);
  };

  const isGenerationGuarded = authRecoveryPolicy.mode === "authenticated-only";
  const isStaleMutation = (context: MutationContext<TContext> | undefined): boolean =>
    Boolean(
      context?.guarded && context.authSessionGeneration !== authRecoveryService.getAuthSessionGenerationSnapshot(),
    );

  const mutation = useMutation<TData, TError, TVariables, MutationContext<TContext>>({
    ...mutationOptions,
    meta: buildMutationFailureMeta(meta, failurePolicy),
    mutationFn: (variables: TVariables) =>
      recoverAuthThenRetry(authRecoveryService, queryClient, () => mutationFn(variables), authRecoveryPolicy),
    onMutate: async (variables) => {
      const authSessionGeneration = authRecoveryService.getAuthSessionGenerationSnapshot();
      const mutationContext: MutationFunctionContext = {
        client: queryClient,
        meta,
        mutationKey: mutationOptions.mutationKey,
      };
      const onMutateResult = await onMutate?.(variables, mutationContext);
      return { guarded: isGenerationGuarded, authSessionGeneration, onMutateResult };
    },
    onError: (error, vars, context) => {
      if (!isStaleMutation(context)) {
        runErrorHandlers(error, vars, context?.onMutateResult);
      }
    },
    onSettled: (data, error, vars, context, mutationContext) => {
      if (!isStaleMutation(context)) {
        onSettled?.(data, error, vars, context?.onMutateResult, mutationContext);
      }
    },
    retry: false,
  });

  const runSuccessHandlers = (data: TData, vars: TVariables, onMutateResult: TContext | undefined) => {
    if (successMessage) {
      handleSuccess(successMessage);
    }
    onSuccess?.(data, vars, onMutateResult, undefined);
  };

  const wrapMutateOptions = (
    mutateOptions: MutateOptions<TData, TError, TVariables, TContext> | undefined,
  ): MutateOptions<TData, TError, TVariables, MutationContext<TContext>> => ({
    onSuccess: (data, vars, mutationContext, context) => {
      if (!isStaleMutation(mutationContext)) {
        runSuccessHandlers(data, vars, mutationContext?.onMutateResult);
        mutateOptions?.onSuccess?.(data, vars, mutationContext?.onMutateResult, context);
      }
    },
    onError: (error, vars, mutationContext, context) => {
      if (!isStaleMutation(mutationContext)) {
        mutateOptions?.onError?.(error, vars, mutationContext?.onMutateResult, context);
      }
    },
    onSettled: (data, error, vars, mutationContext, context) => {
      if (!isStaleMutation(mutationContext)) {
        mutateOptions?.onSettled?.(data, error, vars, mutationContext?.onMutateResult, context);
      }
    },
  });

  return {
    ...mutation,
    mutate: (...args: MutateFunctionRest<TData, TError, TVariables, TContext>) => {
      const mutationArgs = args as MutateFunctionRest<TData, TError, TVariables, MutationContext<TContext>>;
      mutationArgs[1] = wrapMutateOptions(args[1]);
      mutation.mutate(...mutationArgs);
    },
    mutateAsync: (...args: MutateFunctionRest<TData, TError, TVariables, TContext>) => {
      const mutationArgs = args as MutateFunctionRest<TData, TError, TVariables, MutationContext<TContext>>;
      mutationArgs[1] = wrapMutateOptions(args[1]);
      return mutation.mutateAsync(...mutationArgs);
    },
  } as UseMutationResult<TData, TError, TVariables, TContext>;
};
