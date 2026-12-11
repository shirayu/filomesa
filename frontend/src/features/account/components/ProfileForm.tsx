import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { useUpdateMe } from "@/hooks/api/useAccount";
import type { UpdateMeRequest, UserResponse } from "@/types/api/types.gen";
import { zUpdateMeRequest } from "@/types/api/zod.gen";

interface ProfileFormProps {
  user: UserResponse;
}

export function ProfileForm({ user }: ProfileFormProps) {
  const { t } = useTranslation();
  const updateMeMutation = useUpdateMe();
  const { control, handleSubmit, reset } = useForm<UpdateMeRequest>({
    resolver: zodResolver(zUpdateMeRequest),
    defaultValues: {
      username: user.username,
      email: user.email ?? "",
    },
  });

  useEffect(() => {
    reset({ username: user.username, email: user.email ?? "" });
  }, [reset, user.email, user.username]);

  const onSubmit = (data: UpdateMeRequest) => {
    updateMeMutation.mutate({
      username: data.username,
      email: data.email?.trim() ? data.email : null,
    });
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
        <Button type="submit" disabled={updateMeMutation.isPending}>
          {updateMeMutation.isPending ? t("common.states.saving") : t("userSettings.account.actions.saveProfile")}
        </Button>
      </div>
    </form>
  );
}
