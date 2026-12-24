import {
  createContext,
  type ReactNode,
  type Ref,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";

interface ModalActivityContextValue {
  getSnapshot: () => number;
  register: () => () => void;
  subscribe: (listener: () => void) => () => void;
}

const ModalActivityContext = createContext<ModalActivityContextValue | null>(null);

export const ModalActivityProvider = ({ children }: { children: ReactNode }) => {
  const [store] = useState<ModalActivityContextValue>(() => {
    const tokens = new Set<symbol>();
    const listeners = new Set<() => void>();
    const emit = () => {
      for (const listener of listeners) listener();
    };
    return {
      getSnapshot: () => tokens.size,
      register: () => {
        const token = Symbol("modal-activity");
        tokens.add(token);
        emit();
        let registered = true;
        return () => {
          if (!registered) return;
          registered = false;
          tokens.delete(token);
          emit();
        };
      },
      subscribe: (listener) => {
        listeners.add(listener);
        return () => listeners.delete(listener);
      },
    };
  });
  return <ModalActivityContext.Provider value={store}>{children}</ModalActivityContext.Provider>;
};

const useModalActivityContext = (): ModalActivityContextValue => {
  const context = useContext(ModalActivityContext);
  if (!context) {
    throw new Error("Modal activity must be used within ModalActivityProvider");
  }
  return context;
};

export const useModalActivity = () => {
  const { getSnapshot, subscribe } = useModalActivityContext();
  const activeCount = useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
  return { activeCount, isModalActive: activeCount > 0 };
};

export const useRegisterModalActivity = (active = true) => {
  const { register } = useModalActivityContext();
  useEffect(() => {
    if (!active) return;
    return register();
  }, [active, register]);
};

const assignRef = <T,>(ref: Ref<T>, node: T | null) => {
  if (typeof ref === "function") {
    ref(node);
  } else if (ref) {
    ref.current = node;
  }
};

export const useModalActivityRegistrationRef = <T,>(forwardedRef: Ref<T>) => {
  const { register } = useModalActivityContext();
  const unregisterRef = useRef<(() => void) | null>(null);

  const registrationRef = useCallback(
    (node: T | null) => {
      assignRef(forwardedRef, node);

      if (node && !unregisterRef.current) {
        unregisterRef.current = register();
      } else if (!node && unregisterRef.current) {
        unregisterRef.current();
        unregisterRef.current = null;
      }
    },
    [forwardedRef, register],
  );

  useEffect(
    () => () => {
      unregisterRef.current?.();
      unregisterRef.current = null;
    },
    [],
  );

  return registrationRef;
};
