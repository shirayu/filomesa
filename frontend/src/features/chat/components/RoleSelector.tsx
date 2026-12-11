import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  CHAT_ROLE_OPTIONS,
  CHAT_ROLE_ORDER,
  type ChatAuthoringMode,
  getChatRoleStyle,
} from "@/features/chat/shared/roles";
import { cn } from "@/lib/utils";

interface RoleSelectorProps {
  selectedRole: ChatAuthoringMode;
  onRoleChange: (role: ChatAuthoringMode) => void;
  disabled?: boolean;
  disabledRoles?: readonly ChatAuthoringMode[];
}

export const RoleSelector = ({
  selectedRole,
  onRoleChange,
  disabled = false,
  disabledRoles = [],
}: RoleSelectorProps) => {
  const { t } = useTranslation();
  const selectedRoleStyle = getChatRoleStyle(selectedRole);
  const Icon = selectedRoleStyle.iconComponent;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          disabled={disabled}
          size="icon-lg"
          className={selectedRoleStyle.trigger}
          title={t(CHAT_ROLE_OPTIONS[selectedRole].labelKey)}
        >
          <Icon className={cn("h-5 w-5", selectedRoleStyle.icon)} />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        {CHAT_ROLE_ORDER.map((roleKey) => {
          const roleStyle = getChatRoleStyle(roleKey);
          const RoleIcon = roleStyle.iconComponent;
          const { labelKey } = CHAT_ROLE_OPTIONS[roleKey];

          return (
            <DropdownMenuItem
              key={roleKey}
              onClick={() => onRoleChange(roleKey)}
              disabled={disabledRoles.includes(roleKey)}
              className={roleStyle.item}
            >
              <RoleIcon className={cn("h-4 w-4 mr-2", roleStyle.icon)} />
              {t(labelKey)}
            </DropdownMenuItem>
          );
        })}
      </DropdownMenuContent>
    </DropdownMenu>
  );
};
