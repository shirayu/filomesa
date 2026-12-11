import { Ellipsis, KeyRound, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { PageSection, PageState, TableStateRow } from "@/components/layout/body";
import { getAdminDashboardBackLink, ListPageTemplate, PageTemplateSection } from "@/components/layout/page-templates";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DeleteTriggerButton } from "@/components/ui/delete-trigger-button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { SurfaceIconButton } from "@/components/ui/surface-icon-button";
import { StickyTableHeader, Table, TableBody, TableCell, TableHead, TableRow } from "@/components/ui/table";
import { PAGINATION } from "@/constants";
import { getRouteDisplayIcon, getRouteDisplayTone } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { CreateUserDialog } from "@/features/users/components/CreateUserDialog";
import { DeleteUserDialog } from "@/features/users/components/DeleteUserDialog";
import { EditUserDialog } from "@/features/users/components/EditUserDialog";
import { ResetUserPasswordDialog } from "@/features/users/components/ResetUserPasswordDialog";
import { UserExpirationCell } from "@/features/users/components/UserExpirationCell";
import { UserIdCopyButton } from "@/features/users/components/UserIdCopyButton";
import { useUsers } from "@/hooks/api/useUsers";
import { useAuth } from "@/hooks/auth/useAuth";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useDateTime } from "@/lib/datetime";
import { USER_ROLE, type UserRole } from "@/types/api/contracts.gen";
import type { AdminUserResponse } from "@/types/api/types.gen";

type User = AdminUserResponse;

const getRoleBadgeVariant = (role: UserRole) => (role === USER_ROLE.ADMIN ? "destructive" : "secondary");
const getStatusBadgeVariant = (isActive: boolean) => (isActive ? "default" : "outline");

export const UsersPage = () => {
  const { t } = useTranslation();
  usePageTitle(t("users.title"));
  const { user: currentUser } = useAuth();
  const { formatDisplay } = useDateTime();
  const [createDialogOpen, setCreateDialogOpen] = useState(false);
  const [editDialogOpen, setEditDialogOpen] = useState(false);
  const [resetDialogOpen, setResetDialogOpen] = useState(false);
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [selectedUser, setSelectedUser] = useState<User | null>(null);
  const [page, setPage] = useState<number>(PAGINATION.DEFAULT_PAGE);
  const tone = getRouteDisplayTone(ROUTES.ADMIN_USERS);
  const UsersIcon = getRouteDisplayIcon(ROUTES.ADMIN_USERS);
  const backLink = getAdminDashboardBackLink(t("admin.dashboard.back"));
  const header = {
    title: t("users.title"),
    icon: UsersIcon,
    iconClassName: tone.icon,
    iconSurfaceClassName: tone.surface,
  };
  const { data: usersData, isLoading, error, refetch } = useUsers({ page, limit: PAGINATION.DEFAULT_PAGE_SIZE });

  const handleEdit = (user: User) => {
    setSelectedUser(user);
    setEditDialogOpen(true);
  };

  const handleDelete = (user: User) => {
    setSelectedUser(user);
    setDeleteDialogOpen(true);
  };

  const handleResetPassword = (user: User) => {
    setSelectedUser(user);
    setResetDialogOpen(true);
  };

  const handleSuccess = () => {
    refetch();
    setCreateDialogOpen(false);
    setEditDialogOpen(false);
    setResetDialogOpen(false);
    setDeleteDialogOpen(false);
    setSelectedUser(null);
  };

  const renderDesktopUserActions = (user: User) => (
    <div className="hidden flex-wrap justify-end gap-2 sm:flex">
      <SurfaceIconButton
        size="sm"
        onClick={() => handleEdit(user)}
        aria-label={t("common.actions.edit")}
        title={t("common.actions.edit")}
        data-testid="user-edit-button"
      >
        <Pencil className="h-4 w-4" />
      </SurfaceIconButton>
      <SurfaceIconButton
        size="sm"
        onClick={() => handleResetPassword(user)}
        aria-label={t("users.reset.action", { username: user.username })}
        title={t("users.reset.action", { username: user.username })}
        data-testid="user-reset-password-button"
      >
        <KeyRound className="h-4 w-4" />
      </SurfaceIconButton>
      <DeleteTriggerButton
        size="sm"
        onClick={() => handleDelete(user)}
        disabled={currentUser?.id === user.id}
        aria-label={t("common.actions.delete")}
        title={currentUser?.id === user.id ? t("users.delete.cannotDeleteSelf") : t("common.actions.delete")}
        data-testid="user-delete-button"
      />
    </div>
  );

  const renderMobileUserActions = (user: User) => {
    const isCurrentUser = currentUser?.id === user.id;
    const actionsLabel = t("common.labels.actions");

    return (
      <div className="flex justify-end sm:hidden">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              variant="ghost"
              size="icon"
              aria-label={actionsLabel}
              title={actionsLabel}
              data-testid="user-actions-menu"
            >
              <Ellipsis className="size-4" aria-hidden="true" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onSelect={() => handleEdit(user)}>
              <Pencil />
              {t("common.actions.edit")}
            </DropdownMenuItem>
            <DropdownMenuItem onSelect={() => handleResetPassword(user)}>
              <KeyRound />
              {t("users.reset.action", { username: user.username })}
            </DropdownMenuItem>
            <DropdownMenuItem
              disabled={isCurrentUser}
              onSelect={() => handleDelete(user)}
              title={isCurrentUser ? t("users.delete.cannotDeleteSelf") : t("common.actions.delete")}
            >
              <Trash2 />
              {t("common.actions.delete")}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    );
  };

  if (error) {
    return (
      <ListPageTemplate backLink={backLink} header={header}>
        <PageTemplateSection>
          <PageSection>
            <PageState variant="error">Error loading users: {error.detail?.[0]?.msg || "Unknown error"}</PageState>
          </PageSection>
        </PageTemplateSection>
      </ListPageTemplate>
    );
  }

  return (
    <ListPageTemplate
      backLink={backLink}
      header={header}
      actions={
        <Button onClick={() => setCreateDialogOpen(true)} data-testid="users-create-button">
          <Plus className="h-4 w-4 mr-2" />
          Add User
        </Button>
      }
    >
      <PageTemplateSection>
        <PageSection>
          {isLoading ? (
            <PageState variant="loading">Loading users...</PageState>
          ) : (
            <>
              <Table data-testid="users-table" responsiveMode="adaptive" stickyHeader>
                <StickyTableHeader>
                  <TableRow>
                    <TableHead className="hidden break-words sm:table-cell">{t("users.columns.id")}</TableHead>
                    <TableHead className="px-2 sm:px-4">{t("users.columns.username")}</TableHead>
                    <TableHead className="hidden md:table-cell">{t("users.columns.email")}</TableHead>
                    <TableHead className="w-16 px-2 sm:w-auto sm:px-4">{t("users.columns.role")}</TableHead>
                    <TableHead className="w-20 px-2 sm:w-auto sm:px-4">{t("users.columns.status")}</TableHead>
                    <TableHead className="hidden lg:table-cell">{t("users.columns.createdAt")}</TableHead>
                    <TableHead className="hidden lg:table-cell">{t("users.columns.expiresAt")}</TableHead>
                    <TableHead className="w-12 px-1 text-right sm:w-auto sm:px-4">
                      {t("users.columns.actions")}
                    </TableHead>
                  </TableRow>
                </StickyTableHeader>
                <TableBody>
                  {usersData?.users?.length ? (
                    usersData.users.map((user) => (
                      <TableRow key={user.id} data-testid="user-row" data-user-id={user.id}>
                        <TableCell className="hidden whitespace-nowrap font-medium sm:table-cell">
                          {user.id ? <UserIdCopyButton id={user.id} /> : "-"}
                        </TableCell>
                        <TableCell className="min-w-0 break-words px-2 sm:px-4">{user.username}</TableCell>
                        <TableCell className="hidden break-all md:table-cell">{user.email || "-"}</TableCell>
                        <TableCell className="w-16 whitespace-nowrap px-2 sm:w-auto sm:px-4">
                          <Badge variant={getRoleBadgeVariant(user.role)}>{user.role}</Badge>
                        </TableCell>
                        <TableCell className="w-20 whitespace-nowrap px-2 sm:w-auto sm:px-4">
                          <Badge variant={getStatusBadgeVariant(user.is_active)}>
                            {user.is_active ? "Active" : "Inactive"}
                          </Badge>
                        </TableCell>
                        <TableCell className="hidden lg:table-cell">
                          {user.created_at ? formatDisplay(user.created_at) : "N/A"}
                        </TableCell>
                        <TableCell className="hidden lg:table-cell">
                          <UserExpirationCell
                            expiresAt={user.expires_at}
                            formatDisplay={formatDisplay}
                            neverLabel={t("users.expiration.never")}
                            expiredLabel={t("users.expiration.expired")}
                          />
                        </TableCell>
                        <TableCell className="w-12 whitespace-nowrap px-1 text-right sm:w-auto sm:px-4">
                          {renderDesktopUserActions(user)}
                          {renderMobileUserActions(user)}
                        </TableCell>
                      </TableRow>
                    ))
                  ) : (
                    <TableStateRow colSpan={8} variant="empty">
                      {t("users.empty")}
                    </TableStateRow>
                  )}
                </TableBody>
              </Table>

              {usersData && usersData.total_pages > 1 && (
                <div className="mt-4 flex items-center justify-between">
                  <div className="text-sm text-muted-foreground">
                    {t("users.listSummary", { count: usersData.users.length, total: usersData.total })}
                  </div>
                  <div className="flex space-x-2">
                    <Button variant="outline" size="sm" onClick={() => setPage(page - 1)} disabled={page === 0}>
                      Previous
                    </Button>
                    <span className="px-3 py-2 text-sm">
                      {t("users.pagination", { page: page + 1, total: usersData.total_pages })}
                    </span>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setPage(page + 1)}
                      disabled={page === usersData.total_pages - 1}
                    >
                      Next
                    </Button>
                  </div>
                </div>
              )}
            </>
          )}
        </PageSection>
      </PageTemplateSection>

      {/* Dialogs */}
      <CreateUserDialog open={createDialogOpen} onOpenChange={setCreateDialogOpen} onSuccess={handleSuccess} />

      {selectedUser && (
        <>
          <EditUserDialog
            open={editDialogOpen}
            onOpenChange={setEditDialogOpen}
            user={selectedUser}
            onSuccess={handleSuccess}
          />
          <ResetUserPasswordDialog
            open={resetDialogOpen}
            onOpenChange={setResetDialogOpen}
            user={selectedUser}
            onSuccess={handleSuccess}
          />
          <DeleteUserDialog
            open={deleteDialogOpen}
            onOpenChange={setDeleteDialogOpen}
            user={selectedUser}
            onSuccess={handleSuccess}
          />
        </>
      )}
    </ListPageTemplate>
  );
};
