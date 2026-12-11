import { Navigate } from "react-router";
import { ROUTES } from "@/constants/routes.gen";

export function AdminMediaRootPage() {
  return <Navigate to={ROUTES.ADMIN_MEDIA_ORPHANS} replace />;
}
