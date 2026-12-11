/**
 * Independently owned expectations for title generation Stop (Task 01-02).
 * Tests read these values; production code must not import this file.
 */

export const AUTO_TITLE_STOP_EXPECTATION = {
  saved: {
    // Observable as "a later trigger for the same session does not start another request".
    rerunsAutomatically: false,
    pendingIntentCleared: true,
    titleChanged: false,
    notified: false,
    progressVisibleAfterStop: false,
  },
  temporary: {
    rerunsAutomatically: false,
    titleChanged: false,
    notified: false,
    progressVisibleAfterStop: false,
  },
  afterSessionSwitch: { automaticGenerationRunsAgain: true },
} as const;

/** Phases in which Stop must end with no request sent, nothing applied, and no lease left behind. */
export const TITLE_STOP_PHASES = {
  modelStart: { requestSentAfterStop: false, resultApplied: false, leaseReleased: true, notified: false },
  httpWait: { requestSentAfterStop: true, resultApplied: false, leaseReleased: true, notified: false },
  lateResponse: { requestSentAfterStop: true, resultApplied: false, leaseReleased: true, notified: false },
} as const;
