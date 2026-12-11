import { ModelCapabilityDisplay } from "@/components/ModelCapabilityDisplay";
import { cn } from "@/lib/utils";
import type { ModelResponse } from "@/types/api/types.gen";
import type { ByteSize, TokenCount } from "@/types/semantic-types.gen";
import { trustedByteSize, trustedTokenCount } from "@/types/semantic-types.gen";
import { formatBytes } from "@/utils/formatBytes";
import { formatTokenCountCompactParts } from "@/utils/formatTokenCount";
import type { ModelCapabilityKey } from "@/utils/modelCapabilityPresentation";

const UNKNOWN_RESOURCE_VALUE = "?";
const UNKNOWN_RESOURCE_UNIT = "";

// Log-scale reference range; bar fill is clamped to [0, 1] against these fixed bounds, not the visible model list's
// min/max, so the same model always renders the same fill regardless of what else is in the dropdown.
const VRAM_METER_MIN_BYTES: ByteSize = trustedByteSize(512 * 1024 * 1024);
const VRAM_METER_MAX_BYTES: ByteSize = trustedByteSize(64 * 1024 * 1024 * 1024);
const CONTEXT_WINDOW_METER_MIN_TOKENS: TokenCount = trustedTokenCount(2_000);
const CONTEXT_WINDOW_METER_MAX_TOKENS: TokenCount = trustedTokenCount(256_000);

function logMeterRatio(value: number, minValue: number, maxValue: number): number {
  if (value <= minValue) return 0;
  const ratio = Math.log10(value / minValue) / Math.log10(maxValue / minValue);
  return Math.min(1, Math.max(0, ratio));
}

// Fixed hue per row (VRAM vs. context window); only opacity rises with ratio, so low values stay subtle and high
// values stand out.
const VRAM_METER_HUE = 210;
const CONTEXT_WINDOW_METER_HUE = 35;
const METER_FILL_ALPHA_LOW = 0.15;
const METER_FILL_ALPHA_HIGH = 0.85;

function meterFillColor(ratio: number, hue: number): string {
  const alpha = METER_FILL_ALPHA_LOW + (METER_FILL_ALPHA_HIGH - METER_FILL_ALPHA_LOW) * ratio;
  return `hsl(${hue} 85% 50% / ${alpha})`;
}

interface ModelResourceMeterProps {
  value: string;
  unit: string;
  ratio: number;
  hue: number;
  accessibleName: string;
  isUnknown: boolean;
}

const ModelResourceMeter = ({ value, unit, ratio, hue, accessibleName, isUnknown }: ModelResourceMeterProps) => (
  <span
    role="img"
    aria-label={accessibleName}
    title={accessibleName}
    className={cn(
      "relative flex h-3.5 w-14 items-center justify-center overflow-hidden rounded-full bg-muted",
      isUnknown && "max-md:sr-only",
    )}
  >
    <span
      className="absolute inset-y-0 left-0"
      style={{ width: `${ratio * 100}%`, backgroundColor: meterFillColor(ratio, hue) }}
    />
    <span className="relative tabular-nums text-foreground/80">
      {value}
      {unit}
    </span>
  </span>
);

export const ModelResourceIndicators = ({ model, t }: { model: ModelResponse; t: (key: string) => string }) => {
  const [vramValue, vramUnit] =
    model.estimated_vram_bytes != null
      ? formatBytes(model.estimated_vram_bytes).split(" ")
      : [UNKNOWN_RESOURCE_VALUE, UNKNOWN_RESOURCE_UNIT];
  const { value: contextValue, unit: contextUnit } =
    model.context_window_tokens != null
      ? formatTokenCountCompactParts(model.context_window_tokens)
      : { value: UNKNOWN_RESOURCE_VALUE, unit: UNKNOWN_RESOURCE_UNIT };
  const vramRatio =
    model.estimated_vram_bytes != null
      ? logMeterRatio(model.estimated_vram_bytes, VRAM_METER_MIN_BYTES, VRAM_METER_MAX_BYTES)
      : 0;
  const contextRatio =
    model.context_window_tokens != null
      ? logMeterRatio(model.context_window_tokens, CONTEXT_WINDOW_METER_MIN_TOKENS, CONTEXT_WINDOW_METER_MAX_TOKENS)
      : 0;
  const vramAccessibleName = `${t("chat.models.vram")}: ${model.estimated_vram_bytes != null ? `${vramValue} ${vramUnit}` : t("chat.models.vramUnknown")}`;
  const contextWindowAccessibleName = `${t("chat.models.contextWindow")}: ${model.context_window_tokens != null ? `${contextValue}${contextUnit}` : t("chat.models.contextWindowUnknown")}`;

  return (
    <span
      className="flex shrink-0 flex-col items-end gap-1 text-[10px] leading-none text-foreground/80 max-md:flex-row max-md:items-center max-md:opacity-60"
      data-testid="model-resource-indicators"
    >
      <ModelResourceMeter
        value={vramValue}
        unit={vramUnit}
        ratio={vramRatio}
        hue={VRAM_METER_HUE}
        accessibleName={vramAccessibleName}
        isUnknown={model.estimated_vram_bytes == null}
      />
      <ModelResourceMeter
        value={contextValue}
        unit={contextUnit}
        ratio={contextRatio}
        hue={CONTEXT_WINDOW_METER_HUE}
        accessibleName={contextWindowAccessibleName}
        isUnknown={model.context_window_tokens == null}
      />
    </span>
  );
};

export const ModelSelectIndicators = ({
  capabilities,
  capabilitySlotKeys,
  t,
}: {
  capabilities: ModelCapabilityKey[];
  capabilitySlotKeys: readonly ModelCapabilityKey[];
  t: (key: string) => string;
}) => {
  const indicatorSlotKeys = [...capabilitySlotKeys];
  const renderCapability = (capability: ModelCapabilityKey) =>
    capabilities.includes(capability) ? (
      <ModelCapabilityDisplay capability={capability} variant="compact" t={t} />
    ) : null;
  if (indicatorSlotKeys.length > 0) {
    return (
      <span
        data-testid="model-capability-indicators"
        className="flex w-max shrink-0 flex-wrap items-start justify-end gap-1 md:grid"
        style={{ gridTemplateColumns: `repeat(${indicatorSlotKeys.length}, 1.75rem)` }}
      >
        {indicatorSlotKeys.map((slotKey, slotIndex) => {
          const indicator = renderCapability(slotKey);
          return (
            <span
              key={slotKey}
              className={cn("flex items-start justify-center md:h-7 md:w-7", !indicator && "max-md:hidden")}
              style={{ gridColumn: slotIndex + 1 }}
            >
              {indicator}
            </span>
          );
        })}
      </span>
    );
  }

  if (capabilities.length > 0) {
    return (
      <span data-testid="model-capability-indicators" className="flex shrink-0 flex-wrap items-start justify-end gap-1">
        {capabilities.map((capability) => (
          <span key={capability}>{renderCapability(capability)}</span>
        ))}
      </span>
    );
  }

  return null;
};
