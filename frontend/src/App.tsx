import { QueryClientProvider } from "@tanstack/react-query";
import { Suspense, useEffect } from "react";
import { useTranslation } from "react-i18next";
import { BrowserRouter as Router, useLocation, useNavigate } from "react-router";
import { AppRoutes } from "@/AppRoutes";
import { ViewportContractProvider } from "@/components/layout/ViewportContractProvider";
import { ModalActivityProvider } from "@/components/ui/modal-activity";
import { NotificationSystemProvider } from "@/features/notifications/NotificationSystemProvider";
import { AuthRecoveryProvider } from "@/hooks/auth/authRecoveryContext";
import { AuthProvider } from "@/hooks/auth/useAuth";
import { ModelRuntimeProvider } from "@/hooks/resources/ModelRuntimeProvider";
import { TempChatResetProvider } from "@/hooks/useTempChatReset";
import { Toaster } from "@/lazyPages";
import { createQueryClient } from "@/lib/query-client";
import { CrossTabEventProvider } from "@/services/CrossTabEventProvider";

const queryClient = createQueryClient();

function TrailingSlashRedirect() {
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    if (location.pathname !== "/" && location.pathname.endsWith("/")) {
      const newPath = location.pathname.slice(0, -1) + location.search + location.hash;
      void navigate(newPath, { replace: true });
    }
  }, [location, navigate]);

  return null;
}

function App() {
  const { t } = useTranslation();

  return (
    <QueryClientProvider client={queryClient}>
      <ViewportContractProvider>
        <ModalActivityProvider>
          <NotificationSystemProvider>
            <TempChatResetProvider>
              <CrossTabEventProvider>
                <AuthRecoveryProvider>
                  <Router>
                    <TrailingSlashRedirect />
                    <AuthProvider>
                      <ModelRuntimeProvider>
                        <div className="bg-background">
                          <Suspense
                            fallback={
                              <div className="app-viewport flex items-center justify-center">
                                {t("common.states.loading")}
                              </div>
                            }
                          >
                            <AppRoutes />
                          </Suspense>
                        </div>
                      </ModelRuntimeProvider>
                    </AuthProvider>
                    <Suspense fallback={null}>
                      <Toaster />
                    </Suspense>
                  </Router>
                </AuthRecoveryProvider>
              </CrossTabEventProvider>
            </TempChatResetProvider>
          </NotificationSystemProvider>
        </ModalActivityProvider>
      </ViewportContractProvider>
    </QueryClientProvider>
  );
}

export default App;
