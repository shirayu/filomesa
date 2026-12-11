import { useOptionalUserSetting, useUserSetting } from "@/hooks/useUserSetting";

type Timezone = ReturnType<typeof useUserSetting>["setting"]["settings"]["display"]["timezone"];

/**
 * Hook: Provides datetime formatting functions with user setting applied
 */
export function useDateTime() {
  const { setting } = useUserSetting();
  return buildDateTimeFormatters(setting.settings.display.timezone);
}

/**
 * For app-global components (e.g. the notification center) that render outside
 * UserSettingProvider and must still work for unauthenticated users.
 */
export function useOptionalDateTime() {
  const { setting } = useOptionalUserSetting();
  return buildDateTimeFormatters(setting.settings.display.timezone);
}

function buildDateTimeFormatters(timezone: Timezone) {
  const formatDisplay = (dateString: string) => {
    // Server sends UTC time with Z suffix (ISO 8601 format)
    const date = new Date(dateString);

    if (timezone === "UTC") {
      // Display UTC time as-is
      return `${date.toISOString().replace("T", " ").slice(0, 19)} UTC`;
    }

    // Convert UTC to local time and display
    return date.toLocaleString([], {
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  };

  const toInputValue = (isoString: string) => {
    // Server sends UTC time with Z suffix (ISO 8601 format)
    const date = new Date(isoString);

    if (timezone === "UTC") {
      // Display UTC time in input
      const year = date.getUTCFullYear();
      const month = String(date.getUTCMonth() + 1).padStart(2, "0");
      const day = String(date.getUTCDate()).padStart(2, "0");
      const hours = String(date.getUTCHours()).padStart(2, "0");
      const minutes = String(date.getUTCMinutes()).padStart(2, "0");
      return `${year}-${month}-${day}T${hours}:${minutes}`;
    }

    // Display local time in input
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    const hours = String(date.getHours()).padStart(2, "0");
    const minutes = String(date.getMinutes()).padStart(2, "0");
    return `${year}-${month}-${day}T${hours}:${minutes}`;
  };

  const fromInputValue = (inputValue: string) => {
    if (timezone === "UTC") {
      // Input is in UTC (from input type="datetime-local" or similar), so treat as UTC
      // Ensure input is parsed as UTC by appending 'Z' if not present
      const utcInput = inputValue.endsWith("Z") ? inputValue : `${inputValue}Z`;
      return new Date(utcInput).toISOString();
    }

    // Input is in local time, convert to UTC ISO string
    // new Date(inputValue) parses as local time, toISOString() returns UTC
    return new Date(inputValue).toISOString();
  };

  return {
    formatDisplay,
    toInputValue,
    fromInputValue,
    timezone,
  };
}
