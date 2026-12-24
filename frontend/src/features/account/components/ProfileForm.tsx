import { zodResolver } from "@hookform/resolvers/zod";
import { useMemo } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { useUpdateMe } from "@/hooks/api/useAccount";
import { useSynchronizedFormDraft } from "@/hooks/useSynchronizedFormDraft";
import type { UpdateMeRequest, UserResponse } from "@/types/api/types.gen";
import { zUpdateMeRequest } from "@/types/api/zod.gen";

interface ProfileFormProps {
  user: UserResponse;
}

export function ProfileForm({ user }: ProfileFormProps) {
  const { t } = useTranslation();
  const { mutateAsync, isPending } = useUpdateMe();
  const { control, handleSubmit, reset, getValues } = useForm<UpdateMeRequest>({
    resolver: zodResolver(zUpdateMeRequest),
    defaultValues: {
      username: user.username,
      email: user.email ?? "",
    },
  });
  const savedValues = useMemo(
    () => ({ username: user.username, email: user.email ?? "" }),
    [user.email, user.username],
  );
  const { save } = useSynchronizedFormDraft({ values: savedValues, getValues, reset });

  const onSubmit = async (data: UpdateMeRequest) => {
    await save(
      () =>
        mutateAsync({
          username: data.username,
          email: data.email?.trim() ? data.email : null,
        }),
      (savedUser) => ({ username: savedUser.username, email: savedUser.email ?? "" }),
    );
  };

  return (
    <form className="space-y-4" onSubmit={handleSubmit(onSubmit)}>
      <FormField
        control={control}
        name="username"
        type="text"
        label={t("common.labels.username")}
        autoComplete="username"
        requiredMessage={t("userSettings.account.validation.usernameRequired")}
      />
      <FormField
        control={control}
        name="email"
        type="email"
        label={t("common.labels.email")}
        autoComplete="email"
        placeholder={t("common.labels.optional")}
        normalize={(value) => (value === "" ? null : value)}
      />
      <div className="flex justify-end">
        <Button type="submit" disabled={isPending}>
          {isPending ? t("common.states.saving") : t("userSettings.account.actions.saveProfile")}
        </Button>
      </div>
    </form>
  );
}
