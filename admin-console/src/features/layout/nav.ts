import {
  BarChart3,
  Boxes,
  Layers,
  Database,
  Building2,
  CreditCard,
  Activity,
  FlaskConical,
  Gauge,
  ListChecks,
  Key,
  LayoutDashboard,
  List,
  MessagesSquare,
  Puzzle,
  Search,
  Star,
  Plug2,
  Server,
  ShieldCheck,
  Sliders,
  Users,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  label: string;
  to: string;
  icon: LucideIcon;
}

export interface NavGroup {
  id: string;
  label: string;
  /** Closed until opened, or until it holds the current page. */
  folded?: boolean;
  items: NavItem[];
}

/**
 * Ordered by how often an admin needs them: what is happening and who is doing it stays visible,
 * everything set up once or used now and then is folded. New pages go in a folded group.
 */
export const NAV_GROUPS: NavGroup[] = [
  {
    id: "overview",
    label: "Overview",
    items: [
      { label: "Dashboard", to: "/", icon: LayoutDashboard },
      { label: "Request logs", to: "/logs", icon: List },
      { label: "Users and roles", to: "/users-roles", icon: Users },
      { label: "Teams", to: "/teams", icon: Users },
      { label: "API keys", to: "/api-keys", icon: Key },
      { label: "Policy", to: "/policy", icon: Sliders },
    ],
  },
  {
    id: "models",
    label: "Models and providers",
    folded: true,
    items: [
      { label: "Provider keys", to: "/provider-keys", icon: Plug2 },
      { label: "Model registry", to: "/model-registry", icon: Boxes },
      { label: "Provider health", to: "/provider-health", icon: Activity },
      { label: "MCP servers", to: "/mcp-servers", icon: Server },
    ],
  },
  {
    id: "tools",
    label: "Tools",
    folded: true,
    items: [
      { label: "Playground", to: "/playground", icon: FlaskConical },
      { label: "Conversations", to: "/conversations", icon: MessagesSquare },
      { label: "Analytics query", to: "/analytics-query", icon: Search },
      { label: "Batch jobs", to: "/batch-jobs", icon: Layers },
      { label: "Policy plugins", to: "/policy-plugins", icon: Puzzle },
    ],
  },
  {
    id: "evaluate",
    label: "Evaluate",
    folded: true,
    items: [
      { label: "Scores", to: "/scores", icon: Star },
      { label: "Datasets", to: "/datasets", icon: Database },
      { label: "Evaluators", to: "/evaluators", icon: ListChecks },
      { label: "Eval runs", to: "/eval-runs", icon: Gauge },
      { label: "Experiments", to: "/experiments", icon: BarChart3 },
    ],
  },
  {
    id: "settings",
    label: "Settings",
    folded: true,
    items: [
      { label: "Organization", to: "/organization-settings", icon: Building2 },
      { label: "Billing", to: "/billing", icon: CreditCard },
      { label: "Audit log", to: "/audit", icon: ShieldCheck },
    ],
  },
];
