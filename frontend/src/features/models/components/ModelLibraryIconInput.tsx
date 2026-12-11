import EmojiPicker, { type EmojiClickData, EmojiStyle, Theme } from "emoji-picker-react";
import { Keyboard, Smile, X } from "lucide-react";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

type ModelLibraryIconInputProps = {
  label: string;
  value: string;
  onChange: (value: string) => void;
  inputAriaLabel: string;
  placeholder?: string;
  maxLength?: number;
};

export const ModelLibraryIconInput = ({
  label,
  value,
  onChange,
  inputAriaLabel,
  placeholder,
  maxLength,
}: ModelLibraryIconInputProps) => {
  const { t } = useTranslation();
  // lint: primitive-type-exempt - DOM control identifier
  const inputId = useId();
  const [textInput, setTextInput] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);

  const handleEmojiClick = (emojiData: EmojiClickData) => {
    onChange(emojiData.emoji);
    setPickerOpen(false);
  };

  const handleModeToggle = () => {
    const nextTextInput = !textInput;
    setTextInput(nextTextInput);
    setPickerOpen(!nextTextInput);
  };

  const modeToggleLabel = textInput ? t("models.library.labels.iconPicker") : t("models.library.labels.iconTextInput");

  const clearButton = value ? (
    <Button
      type="button"
      variant="ghost"
      size="icon"
      aria-label={t("models.library.labels.clearIcon")}
      title={t("models.library.labels.clearIcon")}
      onClick={() => onChange("")}
    >
      <X className="h-4 w-4" />
    </Button>
  ) : null;

  const modeToggleButton = (
    <Button
      type="button"
      variant="ghost"
      size="icon"
      aria-label={modeToggleLabel}
      title={modeToggleLabel}
      onClick={handleModeToggle}
    >
      {textInput ? <Smile className="h-4 w-4" /> : <Keyboard className="h-4 w-4" />}
    </Button>
  );

  return (
    <div className="flex min-w-0 flex-col items-start gap-2">
      <Label htmlFor={inputId}>{label}</Label>
      {textInput ? (
        <div className="relative w-full min-w-[144px]">
          <Input
            id={inputId}
            value={value}
            onChange={(event) => onChange(event.target.value)}
            aria-label={inputAriaLabel}
            placeholder={placeholder}
            maxLength={maxLength}
            className="w-full pr-20"
          />
          {value ? <div className="absolute right-9 top-1/2 -translate-y-1/2">{clearButton}</div> : null}
          <div className="absolute right-0 top-1/2 -translate-y-1/2">{modeToggleButton}</div>
        </div>
      ) : (
        <div className="flex items-center gap-1">
          <Popover open={pickerOpen} onOpenChange={setPickerOpen}>
            <PopoverTrigger asChild>
              <Button
                id={inputId}
                type="button"
                variant="ghost"
                size="icon"
                aria-label={t("models.library.labels.iconPicker")}
              >
                {value ? <span aria-hidden>{value}</span> : <Smile className="h-4 w-4" />}
              </Button>
            </PopoverTrigger>
            <PopoverContent className="w-[min(340px,calc(100vw-2rem))] p-0" align="start">
              <EmojiPicker
                width="100%"
                height={360}
                emojiStyle={EmojiStyle.NATIVE}
                theme={Theme.AUTO}
                previewConfig={{ showPreview: false }}
                onEmojiClick={handleEmojiClick}
              />
            </PopoverContent>
          </Popover>
          {clearButton}
          {modeToggleButton}
        </div>
      )}
    </div>
  );
};
