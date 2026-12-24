import { act, render } from "@testing-library/react";
import { Suspense, startTransition, use, useLayoutEffect, useState } from "react";

interface Input<Props> {
  readonly props: Props;
  readonly gate: Promise<void> | null;
}

interface Controls<Props> {
  setInput: (input: Input<Props>) => void;
  interrupt: () => void;
}

interface HarnessProps<Props, Result> {
  readonly useHook: (props: Props) => Result;
  readonly initialProps: Props;
  readonly onCommit: (value: Result) => void;
  readonly onRender: (controls: Controls<Props>) => void;
}

const Gate = ({ gate }: { gate: Promise<void> | null }) => {
  if (gate) use(gate);
  return null;
};

const Harness = <Props, Result>({ useHook, initialProps, onCommit, onRender }: HarnessProps<Props, Result>) => {
  const [input, setInput] = useState<Input<Props>>({ props: initialProps, gate: null });
  const [, setInterruptions] = useState(0);
  onRender({ setInput, interrupt: () => setInterruptions((count) => count + 1) });
  // biome-ignore lint/nursery/useReactCompiler: the harness runs the hook under test, which is constant for each render
  const value = useHook(input.props);
  useLayoutEffect(() => {
    onCommit(value);
  });
  return <Gate gate={input.gate} />;
};

/**
 * Renders a hook so that a props change can be rendered and then thrown away by React, as happens
 * when a transition suspends. A plain rerender() always commits, so it cannot show state that leaks
 * out of a discarded render. `result.current` only ever holds a committed value.
 */
export const renderDiscardableHook = <Props, Result>(useHook: (props: Props) => Result, initialProps: Props) => {
  let committed: { readonly value: Result } | undefined;
  const result = {
    get current(): Result {
      if (!committed) throw new Error("The hook has not committed yet.");
      return committed.value;
    },
  };
  let controls: Controls<Props>;
  let release: () => void;

  render(
    <Suspense fallback={null}>
      <Harness
        useHook={useHook}
        initialProps={initialProps}
        onCommit={(value) => {
          committed = { value };
        }}
        onRender={(next) => {
          controls = next;
        }}
      />
    </Suspense>,
  );

  return {
    result,
    /** Renders `props` in a transition that stays suspended, so nothing from that render commits. */
    startSuspendedTransition: async (props: Props) => {
      const gate = new Promise<void>((resolve) => {
        release = resolve;
      });
      await act(async () => startTransition(() => controls.setInput({ props, gate })));
    },
    /** Commits an urgent update on the old props while the transition is still pending. */
    interruptWithUrgentUpdate: async () => {
      await act(async () => controls.interrupt());
    },
    finishTransition: async () => {
      await act(async () => release());
    },
  };
};
