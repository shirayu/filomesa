import { Star } from "lucide-react";
import { type MouseEvent, useState } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export const ModelSelectFavoriteButton = ({
  isFavorite,
  onToggleFavorite,
  t,
}: {
  isFavorite: boolean;
  onToggleFavorite?: (favorite: boolean) => Promise<void> | void;
  t: (key: string) => string;
}) => {
  const [isSaving, setIsSaving] = useState(false);
  const addLabel = t("chat.models.favoriteAdd");
  const removeLabel = t("chat.models.favoriteRemove");
  const label = isFavorite ? removeLabel : addLabel;

  const handleClick = (event: MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation();
    if (!onToggleFavorite || isSaving) return;

    setIsSaving(true);
    void Promise.resolve(onToggleFavorite(!isFavorite))
      // The existing model-annotation save handler reports failures to the user.
      .catch(() => undefined)
      .finally(() => setIsSaving(false));
  };

  return (
    <Button
      type="button"
      variant="ghost"
      size="icon-sm"
      className="group shrink-0 hover:text-amber-500 focus-visible:text-amber-500"
      aria-label={label}
      aria-pressed={isFavorite}
      title={label}
      disabled={!onToggleFavorite || isSaving}
      onPointerDown={(event) => event.stopPropagation()}
      onClick={handleClick}
    >
      <Star
        className={cn(
          "h-4 w-4 transition-colors group-hover:text-amber-500 group-focus-visible:text-amber-500",
          isFavorite &&
            "fill-amber-400 text-amber-500 group-hover:fill-amber-500 group-hover:text-amber-600 group-focus-visible:fill-amber-500 group-focus-visible:text-amber-600",
        )}
      />
    </Button>
  );
};
