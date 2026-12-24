import { type KeyboardEvent, useState } from "react";
import { Input } from "@/components/ui/input";
import { Slider } from "@/components/ui/slider";
import {
  bytesToGib,
  gibToBytes,
  MODEL_SIZE_RANGE_SLIDER_MAX_GIB,
  MODEL_SIZE_RANGE_SLIDER_MIN_GIB,
  type ModelSizeRange,
} from "@/utils/modelSelectorStorage";

interface ModelSizeRangeFilterProps {
  sizeRange: ModelSizeRange;
  includeUnknownSize: boolean;
  onSizeRangeChange: (sizeRange: ModelSizeRange) => void;
  onIncludeUnknownSizeChange: (includeUnknownSize: boolean) => void;
  t: (key: string) => string;
}

function clampGib(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, Math.round(value)));
}

const toLiveRange = (sizeRange: ModelSizeRange) => ({
  minGib: bytesToGib(sizeRange.minBytes),
  maxGib: bytesToGib(sizeRange.maxBytes),
});

const toInputRange = ({ minGib, maxGib }: { minGib: number; maxGib: number }) => ({
  minGib: String(minGib),
  maxGib: String(maxGib),
});

function SizeRangeSlider({
  sizeRange,
  onSizeRangeChange,
  minThumbLabel,
  maxThumbLabel,
}: {
  sizeRange: ModelSizeRange;
  onSizeRangeChange: (sizeRange: ModelSizeRange) => void;
  minThumbLabel: string;
  maxThumbLabel: string;
}) {
  const [syncedRange, setSyncedRange] = useState(sizeRange);
  const [liveRange, setLiveRange] = useState(() => toLiveRange(sizeRange));
  const [inputRange, setInputRange] = useState(() => toInputRange(liveRange));

  const showRange = (nextRange: { minGib: number; maxGib: number }) => {
    setLiveRange(nextRange);
    setInputRange(toInputRange(nextRange));
  };

  // Sync in place: remounting on a value change would drop focus from the control that committed it.
  if (sizeRange.minBytes !== syncedRange.minBytes || sizeRange.maxBytes !== syncedRange.maxBytes) {
    setSyncedRange(sizeRange);
    showRange(toLiveRange(sizeRange));
  }

  const commitRange = (minGib: number, maxGib: number) => {
    showRange({ minGib, maxGib });
    onSizeRangeChange({ minBytes: gibToBytes(minGib), maxBytes: gibToBytes(maxGib) });
  };

  const commitMinInput = () => {
    const parsed = Number.parseFloat(inputRange.minGib);
    commitRange(
      Number.isFinite(parsed) ? clampGib(parsed, MODEL_SIZE_RANGE_SLIDER_MIN_GIB, liveRange.maxGib) : liveRange.minGib,
      liveRange.maxGib,
    );
  };

  const commitMaxInput = () => {
    const parsed = Number.parseFloat(inputRange.maxGib);
    commitRange(
      liveRange.minGib,
      Number.isFinite(parsed) ? clampGib(parsed, liveRange.minGib, MODEL_SIZE_RANGE_SLIDER_MAX_GIB) : liveRange.maxGib,
    );
  };

  const handleNumberInputKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key !== "Enter") return;
    event.currentTarget.blur();
  };

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-1.5 text-xs text-foreground">
        <Input
          type="number"
          inputMode="numeric"
          aria-label={minThumbLabel}
          min={MODEL_SIZE_RANGE_SLIDER_MIN_GIB}
          max={MODEL_SIZE_RANGE_SLIDER_MAX_GIB}
          step={1}
          value={inputRange.minGib}
          onChange={(event) => setInputRange((current) => ({ ...current, minGib: event.target.value }))}
          onBlur={commitMinInput}
          onKeyDown={handleNumberInputKeyDown}
          className="h-7 w-14 px-2 text-xs"
        />
        <span className="text-muted-foreground">GiB</span>
        <span className="text-muted-foreground">-</span>
        <Input
          type="number"
          inputMode="numeric"
          aria-label={maxThumbLabel}
          min={MODEL_SIZE_RANGE_SLIDER_MIN_GIB}
          max={MODEL_SIZE_RANGE_SLIDER_MAX_GIB}
          step={1}
          value={inputRange.maxGib}
          onChange={(event) => setInputRange((current) => ({ ...current, maxGib: event.target.value }))}
          onBlur={commitMaxInput}
          onKeyDown={handleNumberInputKeyDown}
          className="h-7 w-14 px-2 text-xs"
        />
        <span className="text-muted-foreground">
          GiB{liveRange.maxGib >= MODEL_SIZE_RANGE_SLIDER_MAX_GIB ? "+" : ""}
        </span>
      </div>
      <Slider
        thumbLabels={[minThumbLabel, maxThumbLabel]}
        min={MODEL_SIZE_RANGE_SLIDER_MIN_GIB}
        max={MODEL_SIZE_RANGE_SLIDER_MAX_GIB}
        step={1}
        value={[liveRange.minGib, liveRange.maxGib]}
        onValueChange={([minGib, maxGib]) => showRange({ minGib, maxGib })}
        onValueCommit={([minGib, maxGib]) => commitRange(minGib, maxGib)}
      />
    </div>
  );
}

export const ModelSizeRangeFilter = ({
  sizeRange,
  includeUnknownSize,
  onSizeRangeChange,
  onIncludeUnknownSizeChange,
  t,
}: ModelSizeRangeFilterProps) => {
  return (
    <div className="flex items-start gap-2">
      <span className="w-20 shrink-0 pt-1 text-xs font-medium text-muted-foreground">
        {t("chat.models.sizeFilter")}
      </span>
      <div className="flex-1 space-y-2">
        <SizeRangeSlider
          sizeRange={sizeRange}
          onSizeRangeChange={onSizeRangeChange}
          minThumbLabel={t("chat.models.sizeMinThumb")}
          maxThumbLabel={t("chat.models.sizeMaxThumb")}
        />
        <label className="flex min-h-7 cursor-pointer items-center gap-2 text-xs text-foreground">
          <input
            type="checkbox"
            checked={includeUnknownSize}
            onChange={(event) => onIncludeUnknownSizeChange(event.target.checked)}
          />
          {t("chat.models.sizeIncludeUnknown")}
        </label>
      </div>
    </div>
  );
};
