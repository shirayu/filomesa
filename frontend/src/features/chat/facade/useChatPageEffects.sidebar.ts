import { MEDIA_QUERIES } from "@/constants/breakpoints";
import { useMediaQuery } from "@/hooks/useMediaQuery";

interface UseResponsiveSidebarEffectParams {
  setIsParametersSidebarOpen: (value: boolean) => void;
}

export const useResponsiveSidebarEffect = ({ setIsParametersSidebarOpen }: UseResponsiveSidebarEffectParams) => {
  useMediaQuery(MEDIA_QUERIES.lg, {
    onChange: (matches) => {
      if (!matches) {
        setIsParametersSidebarOpen(false);
      }
    },
  });
};
