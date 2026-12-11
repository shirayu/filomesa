/**
 * Authentication related constants
 */
import { type DurationSeconds, trustedDurationMilliseconds, trustedDurationSeconds } from "@/types/semantic-types.gen";

export const REFRESH_IMMEDIATE_THRESHOLD: DurationSeconds = trustedDurationSeconds(60); // Refresh immediately if less than 60 seconds remaining
export const REFRESH_BEFORE_EXPIRY_SECONDS: DurationSeconds = trustedDurationSeconds(120); // Seconds before expiry to schedule refresh (2 minutes)
export const MIN_REFRESH_DELAY_SECONDS: DurationSeconds = trustedDurationSeconds(30); // Minimum delay in seconds
export const IDLE_CALLBACK_FALLBACK_MS = trustedDurationMilliseconds(100); // Fallback delay for browsers without requestIdleCallback
