import { createContext, type ReactNode, useContext } from "react";
import { type AuthRecoveryService, authRecoveryService } from "@/hooks/auth/authRecoveryService";

const AuthRecoveryServiceContext = createContext<AuthRecoveryService>(authRecoveryService);

interface AuthRecoveryProviderProps {
  children: ReactNode;
  service?: AuthRecoveryService;
}

export const AuthRecoveryProvider = ({ children, service = authRecoveryService }: AuthRecoveryProviderProps) => (
  <AuthRecoveryServiceContext.Provider value={service}>{children}</AuthRecoveryServiceContext.Provider>
);

export const useAuthRecoveryService = (): AuthRecoveryService => useContext(AuthRecoveryServiceContext);
