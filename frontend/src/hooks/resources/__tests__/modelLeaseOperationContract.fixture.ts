export const MODEL_LEASE_OPERATION_CONTRACT = {
  operationStarted: {
    currentOwnerLease: true,
    protected: true,
  },
  oneOfTwoOperationsEnded: {
    currentOwnerLease: true,
    protected: true,
    releaseCalls: 0,
  },
  allOperationsEnded: {
    currentOwnerLease: false,
    protected: false,
    releaseCalls: 1,
  },
  userLockOutlivesOperation: {
    currentOwnerLease: true,
    protected: true,
    releaseCalls: 0,
  },
  operationAfterExplicitUnlock: {
    currentOwnerLease: true,
    protected: true,
    acquireCalls: 1,
  },
  otherTabLease: {
    currentOwnerLease: false,
    protected: true,
    isLocked: true,
  },
  suppressedOperationAfterUnlock: {
    currentOwnerLease: false,
    protected: false,
    acquireCalls: 0,
    releaseCalls: 1,
  },
  leaseAcquiredAfterSuppression: {
    currentOwnerLease: false,
    protected: false,
    operationContinues: true,
    releaseCalls: 1,
  },
} as const;
