import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { ActionList, ActionListItem, DetailModalTemplate, ModalState } from "@/components/layout/modal-templates";
import { ROUTES } from "@/constants/routes.gen";
import { useMediaReferences } from "@/features/media/hooks/useUserMedia";
import { buildChatUrl } from "@/lib/chatUrl";
import { useDateTime } from "@/lib/datetime";
import type { MediaResponseItem } from "@/types/api/types.gen";

interface MediaReferencesDialogProps {
  item: MediaResponseItem | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

function MediaReferencesList({ item, open }: { item: MediaResponseItem; open: boolean }) {
  const { t } = useTranslation();
  const { formatDisplay } = useDateTime();
  const { data: references, isLoading, isError } = useMediaReferences(item.media_asset_id, { enabled: open });

  if (isLoading) {
    return <ModalState variant="loading">{t("media.references.loading")}</ModalState>;
  }

  if (isError) {
    return <ModalState variant="error">{t("media.references.loadError")}</ModalState>;
  }

  if (!references?.length) {
    return <ModalState variant="empty">{t("media.references.empty")}</ModalState>;
  }

  return (
    <ActionList>
      {references.map((reference) => (
        <Link
          key={reference.message_id}
          to={buildChatUrl({
            basePath: `${ROUTES.CHAT}/${reference.session_id}`,
            messageId: reference.message_id,
          })}
          className="block rounded-md focus:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
        >
          <ActionListItem
            label={{ title: reference.session_title ?? t("media.references.untitledSession") }}
            meta={formatDisplay(reference.created_at)}
          />
        </Link>
      ))}
    </ActionList>
  );
}

export function MediaReferencesDialog({ item, open, onOpenChange }: MediaReferencesDialogProps) {
  const { t } = useTranslation();

  if (!item) {
    return null;
  }

  return (
    <DetailModalTemplate
      open={open}
      onOpenChange={onOpenChange}
      route={ROUTES.MEDIA}
      title={t("media.references.title")}
      width="sm"
    >
      <MediaReferencesList item={item} open={open} />
    </DetailModalTemplate>
  );
}
