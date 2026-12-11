import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { z } from "zod";
import { parseErrorResponse } from "@/types/errorResponse";
import { getSetupStatusSetupStatusGet, postSetupCompleteSetupCompletePost } from "@/types/setup-api/sdk.gen";
import { zCompleteSetupRequestWritable } from "@/types/setup-api/zod.gen";
import { setupApiClient } from "./api";
import { ComposeEngineProvider } from "./ComposeEngineSelector";
import type { SetupClaim } from "./claim";
import { parseSetupClaimCode } from "./claim";
import { clearSetupCompleted, markSetupCompleted, readSetupCompleted } from "./completion";
import { StatusCard } from "./components";
import { navigateToLogin } from "./navigation";
import { pollNormalAppReadiness } from "./readiness";
import { SetupCompletionDetails } from "./SetupCompletionDetails";
import { type SetupFields, SetupForm } from "./SetupForm";
import { SetupRecoveryDetails } from "./SetupRecoveryDetails";

type SetupPhase = "loading" | "form" | "submitting" | "handoff" | "timeout" | "error";

const initialFields = (claim: SetupClaim | null): SetupFields => ({
  claim_generation: claim ? String(claim.generation) : "",
  claim_token: claim?.token ?? "",
  admin_username: "",
  admin_email: "",
  admin_password: "",
});

const claimFieldsFromInput = (value: string): Pick<SetupFields, "claim_generation" | "claim_token"> => {
  const claim = parseSetupClaimCode(value);
  return claim === null
    ? { claim_generation: "", claim_token: value }
    : { claim_generation: String(claim.generation), claim_token: claim.token };
};

const fieldSchema = z.object({
  claim_generation: z.coerce.number(),
  claim_token: z.string(),
  admin_username: z.string(),
  admin_email: z.string().optional(),
  admin_password: z.string(),
});

interface SetupAppProps {
  readonly initialClaim: SetupClaim | null;
}

function SetupHandoffStatus({ phase, onCheck }: { phase: "handoff" | "timeout"; onCheck: () => void }) {
  const { t } = useTranslation();
  const waiting = phase === "handoff";
  const message = waiting ? t("setup.states.handoff") : t("setup.handoff.timeout");

  return (
    <StatusCard
      title={t("setup.handoff.title")}
      message={message}
      detail={<SetupCompletionDetails />}
      action={t("setup.handoff.check")}
      onAction={onCheck}
      kind={waiting ? "loading" : "success"}
    />
  );
}

const handleSetupStatusFailure = (cancelled: boolean, beginHandoff: () => void, showError: () => void): void => {
  if (cancelled) return;
  if (readSetupCompleted()) beginHandoff();
  else showError();
};

function SetupStatusView({ phase, onCheck }: { phase: Exclude<SetupPhase, "form">; onCheck: () => void }) {
  const { t } = useTranslation();

  if (phase === "handoff" || phase === "timeout") {
    return <SetupHandoffStatus phase={phase} onCheck={onCheck} />;
  }
  if (phase === "loading" || phase === "submitting") {
    return <StatusCard message={phase === "submitting" ? t("setup.states.submitting") : t("common.states.loading")} />;
  }
  return (
    <StatusCard
      title={t("setup.errors.title")}
      message={t("setup.errors.status")}
      kind="error"
      detail={<SetupRecoveryDetails />}
      action={t("common.actions.refresh")}
      onAction={() => window.location.reload()}
    />
  );
}

function SetupAppContent({ initialClaim }: SetupAppProps) {
  const { t } = useTranslation();
  const [phase, setPhase] = useState<SetupPhase>("loading");
  const [fields, setFields] = useState<SetupFields>(() => initialFields(initialClaim));
  const [confirmation, setConfirmation] = useState("");
  const [errorCode, setErrorCode] = useState<string | null>(null);
  const [errorDetail, setErrorDetail] = useState<string | null>(null);
  const handoffController = useRef<AbortController | null>(null);

  const beginHandoff = useCallback(() => {
    handoffController.current?.abort();
    setPhase("handoff");
    const controller = new AbortController();
    handoffController.current = controller;
    void pollNormalAppReadiness({ signal: controller.signal }).then((result) => {
      if (controller.signal.aborted) return;
      if (result === "ready") {
        navigateToLogin();
      } else {
        setPhase("timeout");
      }
    });
  }, []);

  useEffect(() => {
    return () => handoffController.current?.abort();
  }, []);

  useEffect(() => {
    let cancelled = false;
    void getSetupStatusSetupStatusGet({ client: setupApiClient })
      .then((response) => {
        if (cancelled) return;
        if (response.data?.installation_status === "COMPLETED") {
          markSetupCompleted();
          beginHandoff();
        } else {
          clearSetupCompleted();
          setPhase("form");
        }
      })
      .catch(() => {
        handleSetupStatusFailure(cancelled, beginHandoff, () => setPhase("error"));
      });
    return () => {
      cancelled = true;
    };
  }, [beginHandoff]);

  const updateField = (field: keyof SetupFields, value: string) => {
    setFields((current) => ({ ...current, [field]: value }));
    setErrorCode(null);
    setErrorDetail(null);
  };

  const updateClaim = (value: string) => {
    setFields((current) => ({ ...current, ...claimFieldsFromInput(value) }));
    setErrorCode(null);
    setErrorDetail(null);
  };

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (phase === "submitting") return;
    setErrorCode(null);
    setErrorDetail(null);
    const parsed = fieldSchema.safeParse(fields);
    const request = parsed.success
      ? zCompleteSetupRequestWritable.safeParse({
          ...parsed.data,
          admin_email: parsed.data.admin_email || undefined,
        })
      : parsed;
    if (!request.success || fields.admin_password !== confirmation) {
      setErrorCode("validation");
      return;
    }

    setPhase("submitting");
    try {
      await postSetupCompleteSetupCompletePost({
        client: setupApiClient,
        body: request.data,
      });
      markSetupCompleted();
      setFields((current) => ({ ...current, claim_token: "", admin_password: "" }));
      setConfirmation("");
      beginHandoff();
    } catch (error) {
      const response = parseErrorResponse(error);
      setErrorCode(response?.error_code ?? "unknown");
      setErrorDetail(response?.detail ?? null);
      setPhase("form");
    }
  };

  if (phase !== "form") return <SetupStatusView phase={phase} onCheck={beginHandoff} />;

  const errorMessage =
    errorCode === "validation"
      ? t("setup.errors.validation")
      : errorDetail?.trim() || (errorCode ? t("setup.errors.complete") : null);
  const requiredFieldsComplete =
    fields.claim_generation.trim() !== "" &&
    fields.claim_token.trim() !== "" &&
    fields.admin_username.trim() !== "" &&
    fields.admin_password !== "" &&
    confirmation !== "" &&
    fields.admin_password === confirmation;
  const passwordMismatch = confirmation !== "" && fields.admin_password !== confirmation;
  return (
    <SetupForm
      state={{ fields, confirmation, errorMessage, requiredFieldsComplete, passwordMismatch }}
      actions={{
        onFieldChange: updateField,
        onClaimChange: updateClaim,
        onSubmit: submit,
        onConfirmationChange: setConfirmation,
      }}
    />
  );
}

export function SetupApp(props: SetupAppProps) {
  return (
    <ComposeEngineProvider>
      <SetupAppContent {...props} />
    </ComposeEngineProvider>
  );
}
