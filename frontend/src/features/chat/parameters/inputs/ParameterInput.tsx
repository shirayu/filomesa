import { RotateCcw, Settings } from "lucide-react";
import { useId } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { JsonEditor } from "@/components/ui/json-editor";
import { Label } from "@/components/ui/label";

export interface BaseParameterConfig {
  key: string;
  labelKey: string;
  descriptionKey: string;
  visible: boolean;
  onToggleVisibility: () => void;
}

export interface NumberParameterConfig extends BaseParameterConfig {
  type: "number";
  value: number | undefined;
  onChange: (value: number | undefined) => void;
  min?: number;
  max?: number;
  step?: number;
  defaultValue?: number;
  placeholder?: string;
}

export interface BooleanParameterConfig extends BaseParameterConfig {
  type: "boolean";
  value: boolean | undefined;
  onChange: (value: boolean) => void;
  defaultValue?: boolean;
}

export interface TextareaParameterConfig extends BaseParameterConfig {
  type: "textarea";
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
}

export type ParameterConfig = NumberParameterConfig | BooleanParameterConfig | TextareaParameterConfig;

interface ParameterInputProps {
  config: ParameterConfig;
  className?: string;
}

export const ParameterInput = ({ config, className = "" }: ParameterInputProps) => {
  const { t } = useTranslation();
  // lint: primitive-type-exempt - DOM control identifier
  const inputId = useId();
  const parameterName = t(config.labelKey);

  // Check if value is unset
  const isValueUnset = () => {
    switch (config.type) {
      case "number":
        return config.value === undefined;
      case "boolean":
        return config.value === undefined;
      case "textarea":
        return config.value === "";
      default:
        return false;
    }
  };

  const handleLabelClick = () => {
    // If value is unset and parameter is not visible, toggle visibility (same as gear button)
    if (isValueUnset() && !config.visible) {
      config.onToggleVisibility();
    }
  };

  const renderInput = () => {
    switch (config.type) {
      case "number": {
        const numberConfig = config;
        return (
          <Input
            id={inputId}
            type="number"
            min={numberConfig.min}
            max={numberConfig.max}
            step={numberConfig.step}
            placeholder={numberConfig.placeholder}
            value={numberConfig.value ?? numberConfig.defaultValue ?? ""}
            onChange={(e) => {
              const value = e.target.value;
              if (value === "") {
                numberConfig.onChange(undefined);
              } else {
                const parsed =
                  numberConfig.step && numberConfig.step < 1 ? Number.parseFloat(value) : Number.parseInt(value, 10);
                numberConfig.onChange(parsed || 0);
              }
            }}
            className="w-20"
          />
        );
      }
      case "boolean": {
        const booleanConfig = config;
        return (
          <div className="flex items-center space-x-2">
            <Checkbox
              id={inputId}
              checked={booleanConfig.value ?? booleanConfig.defaultValue ?? false}
              onCheckedChange={(checked) => booleanConfig.onChange(checked === true)}
            />
            <Label htmlFor={inputId}>{t(booleanConfig.labelKey)}</Label>
          </div>
        );
      }
      case "textarea": {
        const textareaConfig = config;
        return (
          <JsonEditor
            className="flex-[2]"
            placeholder={textareaConfig.placeholder ? t(textareaConfig.placeholder) : undefined}
            value={textareaConfig.value}
            onChange={textareaConfig.onChange}
            ariaLabel={parameterName}
          />
        );
      }
    }
  };

  return (
    <div className={`grid gap-2 ${className}`}>
      <div className="flex items-center gap-2">
        {config.type !== "boolean" && (
          <Label
            htmlFor={config.visible && config.type === "number" ? inputId : undefined}
            className={`flex-1 ${isValueUnset() && !config.visible ? "cursor-pointer hover:bg-accent/90 hover:rounded-md hover:pr-2 hover:py-1" : ""}`}
            onClick={handleLabelClick}
          >
            {parameterName}
          </Label>
        )}
        {config.visible && config.type !== "boolean" && renderInput()}
        {config.type === "boolean" && renderInput()}
        {config.type !== "boolean" && (
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={config.onToggleVisibility}
            aria-label={
              config.visible
                ? t("chat.parameters.resetParameter", { name: parameterName })
                : t("chat.parameters.showParameter", { name: parameterName })
            }
          >
            {config.visible ? <RotateCcw className="h-4 w-4" /> : <Settings className="h-4 w-4" />}
          </Button>
        )}
      </div>
      {config.visible && config.type !== "boolean" && (
        <p className="text-xs text-muted-foreground">{t(config.descriptionKey)}</p>
      )}
      {config.visible && config.type === "boolean" && (
        <p className="text-xs text-muted-foreground">{t(config.descriptionKey)}</p>
      )}
    </div>
  );
};
