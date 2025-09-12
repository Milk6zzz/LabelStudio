import { SidebarMenu } from "../../components/SidebarMenu/SidebarMenu";
import { PeoplePage } from "./PeoplePage/PeoplePage";
import { WebhookPage } from "../WebhookPage/WebhookPage";
import { ProtectedRoute } from "../../components/RoleBasedAccessControl/RBACProvider";
import { NoAccess } from "../../components/NoAccess/NoAccess";

const ALLOW_ORGANIZATION_WEBHOOKS = window.APP_SETTINGS.flags?.allow_organization_webhooks;

const MenuLayout = ({ children, ...routeProps }) => {
  const menuItems = [PeoplePage];

  if (ALLOW_ORGANIZATION_WEBHOOKS) {
    menuItems.push(WebhookPage);
  }
  
  return (
    <ProtectedRoute 
      requiredRoles={['owner', 'admin']} 
      noAccessComponent={<NoAccess title="无权访问" description="只有组织的管理员或所有者才能访问组织管理页面" />}
    >
      <SidebarMenu menuItems={menuItems} path={routeProps.match.url} children={children} />
    </ProtectedRoute>
  );
};

const organizationPages = {};

if (ALLOW_ORGANIZATION_WEBHOOKS) {
  organizationPages[WebhookPage] = WebhookPage;
}

export const OrganizationPage = {
  title: "Organization",
  path: "/organization",
  exact: true,
  layout: MenuLayout,
  component: PeoplePage,
  pages: organizationPages,
};
