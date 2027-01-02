import {
  Activity,
  AppWindow,
  Archive,
  BarChart3,
  Bell,
  BellRing,
  Bot,
  Boxes,
  Cable,
  Building2,
  ClipboardCheck,
  CreditCard,
  Database,
  DoorOpen,
  Eye,
  Factory,
  FileSearch,
  FileText,
  FlaskConical,
  FolderSearch,
  Gauge,
  History,
  Grid2x2,
  House,
  Inbox,
  Key,
  Layers,
  LayoutDashboard,
  List,
  ListChecks,
  Lock,
  MessagesSquare,
  Plug2,
  Puzzle,
  Radio,
  Route,
  Search,
  Server,
  Settings,
  ShieldCheck,
  Siren,
  Sliders,
  Star,
  Swords,
  UserRound,
  Users,
  Wallet,
  Webhook,
  Workflow,
  Wrench,
  Waypoints,
  type LucideIcon,
  Network,
  TriangleAlert,
  Library,
  FileCode,
} from "lucide-react";

import { showSamples } from "../../samples";
import { SCREEN_PATHS } from "../screens/paths";

export interface NavItem {
  label: string;
  to: string;
  icon: LucideIcon;
  /** The module that gates this page when it is not the one it is listed under. */
  module?: string;
  /** A page reached from another page: in the palette and breadcrumbs, not in the sidebar. */
  hidden?: boolean;
}

export interface NavGroup {
  id: string;
  label: string;
  items: NavItem[];
}

export interface Product {
  /** Module key, as the API reports it, or one of the BASE_KEYS every organization has. */
  key: string;
  name: string;
  /** The label under the icon in the module rail. */
  short: string;
  icon: LucideIcon;
  home: string;
  groups: NavGroup[];
}

/** Areas that are not modules: nobody can be locked out of them. */
export const BASE_KEYS = ["home", "gateway", "settings"];

const item = (label: string, to: string, icon: LucideIcon, extra: Partial<NavItem> = {}): NavItem => ({ label, to, icon, ...extra });

/** A product with one section, named after itself. */
function product(key: string, name: string, short: string, icon: LucideIcon, items: NavItem[]): Product {
  return { key, name, short, icon, home: items[0].to, groups: [{ id: key, label: name, items }] };
}

const overview = (key: string): NavItem => item("Overview", `/p/${key}`, LayoutDashboard);

const GATEWAY: Product = {
  key: "gateway",
  name: "Gateway",
  short: "Gateway",
  icon: Waypoints,
  home: "/users-roles",
  groups: [
    {
      id: "access",
      label: "Access and rules",
      items: [
        item("Users and roles", "/users-roles", Users),
        item("Teams", "/teams", Users),
        item("API keys", "/api-keys", Key),
        item("Policy", "/policy", Sliders),
        item("Policy as code", "/policy-file", FileCode),
        item("Policy plugins", "/policy-plugins", Puzzle, { module: "dlp" }),
      ],
    },
    {
      id: "models",
      label: "Models and tools",
      items: [
        item("Provider keys", "/provider-keys", Plug2),
        item("Model registry", "/model-registry", Boxes),
        item("Provider health", "/provider-health", Activity),
        item("MCP servers", "/mcp-servers", Server),
        item("Connectors", "/connectors", Cable, { module: "ai_factory" }),
        item("Routing and caching", "/routing", Route),
      ],
    },
    {
      id: "use",
      label: "Use",
      items: [
        item("Channels", "/channels", Radio),
        item("Playground", "/playground", FlaskConical),
        item("Company chat", "/conversations", MessagesSquare),
        item("Assistant chat", "/assistant-chat", Bot),
        item("Batch jobs", "/batch-jobs", Layers),
      ],
    },
  ],
};

export const PRODUCTS: Product[] = [
  product("home", "Home", "Home", House, [item("Overview", "/", LayoutDashboard), item("Get started", "/get-started", DoorOpen)]),
  GATEWAY,
  product("governance", "Workforce Governance", "Governance", UserRound, [
    overview("governance"),
    item("AI apps", "/ai-apps", AppWindow),
    item("Inventory", "/inventory", Archive),
    item("Governance center", "/governance-center", ClipboardCheck),
    item("Risk register", "/risks", TriangleAlert),
    item("Frameworks", "/frameworks", Library),
    item("Access rules", "/access-rules", Lock),
    item("Budgets", "/budgets", Wallet),
    item("Analytics query", "/analytics-query", Search),
  ]),
  product("dlp", "Omni DLP", "DLP", ShieldCheck, [
    overview("dlp"),
    item("Incidents", "/incidents", Siren),
    item("Rules", "/rules", ListChecks),
    item("Tool rules", "/tool-rules", Wrench),
    item("Rule replay", "/rule-replay", History),
    item("What employees see", "/employee-view", Eye),
    item("RAG protection", "/rag-protection", FileSearch),
    item("Data discovery", "/data-discovery", FolderSearch),
  ]),
  product("observability", "360 Observability", "Observe", Activity, [
    item("Request logs", "/logs", List, { module: "gateway" }),
    item("Performance", "/performance", Gauge),
    item("Security posture", "/posture", ShieldCheck),
    item("Agents", "/agents", Bot),
    item("Alert rules", "/alert-rules", BellRing),
    item("Dependency map", "/dependency-map", Network),
  ]),
  product("conversation_intelligence", "Conversation Intelligence", "Intel", Star, [
    overview("conversation_intelligence"),
    item("Scores", "/scores", BarChart3),
    item("Evaluators", "/evaluators", ListChecks),
    item("Review queue", "/review-queue", Inbox),
    item("User context", "/user-context", UserRound),
  ]),
  product("knowledge_foundry", "Knowledge Foundry", "Foundry", Database, [
    item("Pipeline", "/p/knowledge_foundry", LayoutDashboard),
    item("Sources", "/knowledge-sources", FolderSearch),
    item("Approved knowledge", "/knowledge", ClipboardCheck),
    item("Datasets", "/datasets", Database, { hidden: true }),
  ]),
  product("assurance", "Assurance and Investigation", "Assure", ClipboardCheck, [
    item("Eval runs", "/eval-runs", Gauge),
    item("Experiments", "/experiments", FlaskConical),
    item("Investigate", "/investigate", FileSearch),
    item("Security tests", "/security-tests", Swords),
  ]),
  product("aidr", "AI Detection and Response", "Detect", Bell, [
    item("Alerts", "/p/aidr", Bell),
    item("Cases", "/cases", Archive),
    item("Baselines", "/baselines", BarChart3),
    item("Reports", "/reports", FileText),
  ]),
  product("ai_factory", "AI Factory", "Factory", Factory, [
    item("Assistants", "/p/ai_factory", Bot),
    item("Orchestrator", "/orchestrator", Workflow),
  ]),
  product("settings", "Settings", "Settings", Settings, [
    item("Organization", "/organization-settings", Building2),
    item("Company sign-in", "/company-sign-in", DoorOpen),
    item("Data and privacy", "/data-privacy", Lock),
    item("Integrations", "/integrations", Webhook),
    item("Billing", "/billing", CreditCard),
    item("Audit log", "/audit", ShieldCheck),
    item("Platform", "/platform", Grid2x2),
  ]),
];

export const NAV_GROUPS: NavGroup[] = PRODUCTS.flatMap((entry) => entry.groups);

/** A page built only on sample data. */
const isSample = (to: string): boolean => (SCREEN_PATHS as readonly string[]).includes(to.slice(1));

/** The products and pages this build offers: sample screens are left out of production. */
export function visibleProducts(): Product[] {
  if (showSamples()) return PRODUCTS;
  return PRODUCTS.flatMap((product) => {
    const groups = product.groups
      .map((group) => ({ ...group, items: group.items.filter((entry) => !isSample(entry.to)) }))
      .filter((group) => group.items.length > 0);
    if (groups.length === 0) return [];
    return [{ ...product, groups, home: isSample(product.home) ? groups[0].items[0].to : product.home }];
  });
}

const owns = (pathname: string, to: string): boolean => (to === "/" ? pathname === "/" : pathname === to || pathname.startsWith(`${to}/`));

/** The sidebar page this path is, or sits under. */
export function itemForPath(pathname: string): { product: Product; group: NavGroup; item: NavItem } | null {
  let best: { product: Product; group: NavGroup; item: NavItem } | null = null;
  for (const entry of visibleProducts()) {
    for (const group of entry.groups) {
      for (const candidate of group.items) {
        if (owns(pathname, candidate.to) && (!best || candidate.to.length > best.item.to.length)) best = { product: entry, group, item: candidate };
      }
    }
  }
  return best;
}

/** The product whose sidebar holds this path. Unknown paths belong to Home. */
export function productForPath(pathname: string): Product {
  return itemForPath(pathname)?.product ?? PRODUCTS[0];
}

/** Which module has to be in the plan to open this path. */
export function moduleForPath(pathname: string): Product {
  const found = itemForPath(pathname);
  if (!found) return PRODUCTS[0];
  const key = found.item.module;
  return (key && PRODUCTS.find((entry) => entry.key === key)) || found.product;
}

export const isAvailable = (key: string, has: (moduleKey: string) => boolean): boolean => BASE_KEYS.includes(key) || has(key);
