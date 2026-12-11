import type { CrossTabEvent, CrossTabEventHandler, CrossTabEventService, CrossTabEventType } from "./crossTabEvents";

let activeCrossTabEventService: CrossTabEventService | null = null;

type CrossTabEventBusWarningState = {
  duplicateRegistration: boolean;
  unregisteredPublish: boolean;
  unregisteredSubscribe: boolean;
};

const warningState: CrossTabEventBusWarningState = {
  duplicateRegistration: false,
  unregisteredPublish: false,
  unregisteredSubscribe: false,
};

const resetWarningState = (): void => {
  warningState.duplicateRegistration = false;
  warningState.unregisteredPublish = false;
  warningState.unregisteredSubscribe = false;
};

const warnOnceInDevelopment = (warningKey: keyof CrossTabEventBusWarningState, message: string): void => {
  if (!import.meta.env.DEV || warningState[warningKey]) {
    return;
  }

  warningState[warningKey] = true;
  console.warn(message);
};

export const registerCrossTabEventService = (service: CrossTabEventService): (() => void) => {
  if (activeCrossTabEventService !== null) {
    warnOnceInDevelopment(
      "duplicateRegistration",
      "Multiple CrossTabEventProvider instances registered a service; the latest service is active.",
    );
  }
  activeCrossTabEventService = service;
  return () => {
    if (activeCrossTabEventService === service) {
      activeCrossTabEventService = null;
      resetWarningState();
    }
  };
};

export const crossTabEventService = {
  publish<TEvent extends CrossTabEvent>(event: TEvent): void {
    if (activeCrossTabEventService === null) {
      warnOnceInDevelopment(
        "unregisteredPublish",
        "crossTabEventService.publish() was called before CrossTabEventProvider registered a service.",
      );
    }
    activeCrossTabEventService?.publish(event);
  },
  subscribe<TType extends CrossTabEventType>(type: TType, handler: CrossTabEventHandler<TType>): () => void {
    if (activeCrossTabEventService === null) {
      warnOnceInDevelopment(
        "unregisteredSubscribe",
        "crossTabEventService.subscribe() was called before CrossTabEventProvider registered a service.",
      );
    }
    return activeCrossTabEventService?.subscribe(type, handler) ?? (() => undefined);
  },
};
