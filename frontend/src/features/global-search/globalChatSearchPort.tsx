import { createContext, type ReactNode, useContext } from "react";
import type { GlobalChatSearchPort } from "@/types/globalChatSearch";

const GlobalChatSearchPortContext = createContext<GlobalChatSearchPort | null>(null);

export const GlobalChatSearchPortProvider = ({
  value,
  children,
}: {
  value: GlobalChatSearchPort;
  children: ReactNode;
}) => <GlobalChatSearchPortContext.Provider value={value}>{children}</GlobalChatSearchPortContext.Provider>;

export const useGlobalChatSearchPort = (): GlobalChatSearchPort => {
  const port = useContext(GlobalChatSearchPortContext);
  if (!port) throw new Error("Global chat search port is unavailable outside its application composition");
  return port;
};
