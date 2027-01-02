import { Suspense, lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { Toaster } from "sonner";

import { AdminLayout } from "./features/layout/AdminLayout";
import { LoadingState } from "./components/LoadingState";
import { OnboardingModal } from "./features/onboarding/OnboardingModal";
import { SCREEN_PATHS } from "./features/screens/paths";
import { showSamples } from "./samples";
import { useAuth } from "./state/AuthContext";

// Each page is its own chunk: the console no longer ships every screen (and recharts) up front.
const HomePage = lazy(() => import("./features/home/HomePage").then((m) => ({ default: m.HomePage })));
const GetStartedPage = lazy(() => import("./features/home/GetStartedPage").then((m) => ({ default: m.GetStartedPage })));
const BudgetsPage = lazy(() => import("./features/governance/BudgetsPage").then((m) => ({ default: m.BudgetsPage })));
const AgentsPage = lazy(() => import("./features/agents/AgentsPage").then((m) => ({ default: m.AgentsPage })));
const ReviewQueuePage = lazy(() => import("./features/review/ReviewQueuePage").then((m) => ({ default: m.ReviewQueuePage })));
const SourcesPage = lazy(() => import("./features/knowledge/SourcesPage").then((m) => ({ default: m.SourcesPage })));
const KnowledgePage = lazy(() => import("./features/review/KnowledgePage").then((m) => ({ default: m.KnowledgePage })));
const SecurityTestsPage = lazy(() => import("./features/redteam/SecurityTestsPage").then((m) => ({ default: m.SecurityTestsPage })));
const ReplayPage = lazy(() => import("./features/dlp/ReplayPage").then((m) => ({ default: m.ReplayPage })));
const InventoryPage = lazy(() => import("./features/governance/InventoryPage").then((m) => ({ default: m.InventoryPage })));
const IncidentsPage = lazy(() => import("./features/dlp/IncidentsPage").then((m) => ({ default: m.IncidentsPage })));
const RulesPage = lazy(() => import("./features/dlp/RulesPage").then((m) => ({ default: m.RulesPage })));
const RulePage = lazy(() => import("./features/dlp/RulePage").then((m) => ({ default: m.RulePage })));
const PerformancePage = lazy(() => import("./features/observability/PerformancePage").then((m) => ({ default: m.PerformancePage })));
const DependencyMapPage = lazy(() => import("./features/observability/DependencyMapPage").then((m) => ({ default: m.DependencyMapPage })));
const AlertRulesPage = lazy(() => import("./features/observability/AlertRulesPage").then((m) => ({ default: m.AlertRulesPage })));
const RoutingPage = lazy(() => import("./features/gateway/RoutingPage").then((m) => ({ default: m.RoutingPage })));
const ChannelsPage = lazy(() => import("./features/gateway/ChannelsPage").then((m) => ({ default: m.ChannelsPage })));
const CompanySignInPage = lazy(() => import("./features/settings/CompanySignInPage").then((m) => ({ default: m.CompanySignInPage })));
const DataPrivacyPage = lazy(() => import("./features/settings/DataPrivacyPage").then((m) => ({ default: m.DataPrivacyPage })));
const IntegrationsPage = lazy(() => import("./features/settings/IntegrationsPage").then((m) => ({ default: m.IntegrationsPage })));
const AlertsPage = lazy(() => import("./features/detection/AlertsPage").then((m) => ({ default: m.AlertsPage })));
const CasesPage = lazy(() => import("./features/detection/CasesPage").then((m) => ({ default: m.CasesPage })));
const BaselinesPage = lazy(() => import("./features/detection/BaselinesPage").then((m) => ({ default: m.BaselinesPage })));
const PosturePage = lazy(() => import("./features/posture/PosturePage").then((m) => ({ default: m.PosturePage })));
const GovernancePage = lazy(() => import("./features/posture/GovernancePage").then((m) => ({ default: m.GovernancePage })));
const PolicyFilePage = lazy(() => import("./features/policy/PolicyFilePage").then((m) => ({ default: m.PolicyFilePage })));
const RisksPage = lazy(() => import("./features/compliance/RisksPage").then((m) => ({ default: m.RisksPage })));
const FrameworksPage = lazy(() => import("./features/compliance/FrameworksPage").then((m) => ({ default: m.FrameworksPage })));
const AiAppsPage = lazy(() => import("./features/shadow/AiAppsPage").then((m) => ({ default: m.AiAppsPage })));
const ToolRulesPage = lazy(() => import("./features/dlp/ToolRulesPage").then((m) => ({ default: m.ToolRulesPage })));
const InvestigatePage = lazy(() => import("./features/redteam/InvestigatePage").then((m) => ({ default: m.InvestigatePage })));
const DiscoveryPage = lazy(() => import("./features/dlp/DiscoveryPage").then((m) => ({ default: m.DiscoveryPage })));
const RetrievalPage = lazy(() => import("./features/dlp/RetrievalPage").then((m) => ({ default: m.RetrievalPage })));
const OrchestratorPage = lazy(() => import("./features/factory/OrchestratorPage").then((m) => ({ default: m.OrchestratorPage })));
const UserContextPage = lazy(() => import("./features/intelligence/UserContextPage").then((m) => ({ default: m.UserContextPage })));
const StaffChatPage = lazy(() => import("./features/chat/StaffChatPage").then((m) => ({ default: m.StaffChatPage })));
const AssistantsPage = lazy(() => import("./features/factory/AssistantsPage").then((m) => ({ default: m.AssistantsPage })));
const AccessRulesPage = lazy(() => import("./features/shadow/AccessRulesPage").then((m) => ({ default: m.AccessRulesPage })));
const ReportsPage = lazy(() => import("./features/detection/ReportsPage").then((m) => ({ default: m.ReportsPage })));
const ScreenRoute = lazy(() => import("./features/screens/ScreenRoute").then((m) => ({ default: m.ScreenRoute })));
const DashboardPage = lazy(() => import("./features/dashboard/DashboardPage").then((m) => ({ default: m.DashboardPage })));
const RequestTracePage = lazy(() => import("./features/logs/RequestTracePage").then((m) => ({ default: m.RequestTracePage })));
const LogsPage = lazy(() => import("./features/logs/LogsPage").then((m) => ({ default: m.LogsPage })));
const ApiKeysPage = lazy(() => import("./features/keys/ApiKeysPage").then((m) => ({ default: m.ApiKeysPage })));
const LoginPage = lazy(() => import("./features/auth/LoginPage").then((m) => ({ default: m.LoginPage })));
const SignupPage = lazy(() => import("./features/auth/SignupPage").then((m) => ({ default: m.SignupPage })));
const SSOCallbackPage = lazy(() => import("./features/auth/SSOCallbackPage").then((m) => ({ default: m.SSOCallbackPage })));
const AcceptInvitePage = lazy(() => import("./features/auth/AcceptInvitePage").then((m) => ({ default: m.AcceptInvitePage })));
const OrganizationSettingsPage = lazy(() => import("./features/settings/OrganizationSettingsPage").then((m) => ({ default: m.OrganizationSettingsPage })));
const UsersRolesPage = lazy(() => import("./features/users/UsersRolesPage").then((m) => ({ default: m.UsersRolesPage })));
const TeamsPage = lazy(() => import("./features/teams/TeamsPage").then((m) => ({ default: m.TeamsPage })));
const ProviderHealthPage = lazy(() => import("./features/providers/ProviderHealthPage").then((m) => ({ default: m.ProviderHealthPage })));
const ModelRegistryPage = lazy(() => import("./features/modelregistry/ModelRegistryPage").then((m) => ({ default: m.ModelRegistryPage })));
const ProviderKeysPage = lazy(() => import("./features/providerkeys/ProviderKeysPage").then((m) => ({ default: m.ProviderKeysPage })));
const ExperimentsPage = lazy(() => import("./features/experiments/ExperimentsPage").then((m) => ({ default: m.ExperimentsPage })));
const ConversationsPage = lazy(() => import("./features/conversations/ConversationsPage").then((m) => ({ default: m.ConversationsPage })));
const PolicyPluginsPage = lazy(() => import("./features/govern/PolicyPluginsPage").then((m) => ({ default: m.PolicyPluginsPage })));
const BatchJobsPage = lazy(() => import("./features/govern/BatchJobsPage").then((m) => ({ default: m.BatchJobsPage })));
const AnalyticsQueryPage = lazy(() => import("./features/govern/AnalyticsQueryPage").then((m) => ({ default: m.AnalyticsQueryPage })));
const ScoresPage = lazy(() => import("./features/evaluation/ScoresPage").then((m) => ({ default: m.ScoresPage })));
const DatasetsPage = lazy(() => import("./features/evaluation/DatasetsPage").then((m) => ({ default: m.DatasetsPage })));
const EvaluatorsPage = lazy(() => import("./features/evaluation/EvaluatorsPage").then((m) => ({ default: m.EvaluatorsPage })));
const EvalRunsPage = lazy(() => import("./features/evaluation/EvalRunsPage").then((m) => ({ default: m.EvalRunsPage })));
const PolicyConfigPage = lazy(() => import("./features/policy/PolicyConfigPage").then((m) => ({ default: m.PolicyConfigPage })));
const AuditLogPage = lazy(() => import("./features/audit/AuditLogPage").then((m) => ({ default: m.AuditLogPage })));
const BillingPage = lazy(() => import("./features/billing/BillingPage").then((m) => ({ default: m.BillingPage })));
const PlaygroundPage = lazy(() => import("./features/playground/PlaygroundPage").then((m) => ({ default: m.PlaygroundPage })));
const PlatformPage = lazy(() => import("./features/platform/PlatformPage").then((m) => ({ default: m.PlatformPage })));
const ProductHome = lazy(() => import("./features/platform/ProductHome").then((m) => ({ default: m.ProductHome })));
const ConnectorsPage = lazy(() => import("./features/connectors/ConnectorsPage").then((m) => ({ default: m.ConnectorsPage })));
const McpServersPage = lazy(() => import("./features/mcp/McpServersPage").then((m) => ({ default: m.McpServersPage })));

export function App() {
  const { token, isRestoring } = useAuth();

  if (isRestoring) {
    return (
      <div className="page-loading">
        <div className="loader" />
      </div>
    );
  }

  return (
    <>
      <Toaster
        position="top-center"
        toastOptions={{
          style: {
            background: "var(--surface)",
            border: "1px solid var(--line)",
            color: "var(--text)",
            fontFamily: "var(--font-sans)",
          },
        }}
      />
      {!token ? (
        <Suspense fallback={<LoadingState label="Loading…" />}>
        <Routes>
          <Route path="/signup" element={<SignupPage />} />
          <Route path="/sso-callback" element={<SSOCallbackPage />} />
          <Route path="/accept-invite" element={<AcceptInvitePage />} />
          <Route path="*" element={<LoginPage />} />
        </Routes>
        </Suspense>
      ) : (
        <>
        <OnboardingModal />
        <Routes>
          <Route path="/" element={<AdminLayout />}>
            <Route index element={<HomePage />} />
            <Route path="get-started" element={<GetStartedPage />} />
            <Route path="p/governance" element={<DashboardPage />} />
            <Route path="budgets" element={<BudgetsPage />} />
            <Route path="inventory" element={<InventoryPage />} />
            <Route path="agents" element={<AgentsPage />} />
            <Route path="security-tests" element={<SecurityTestsPage />} />
            <Route path="rule-replay" element={<ReplayPage />} />
            <Route path="review-queue" element={<ReviewQueuePage />} />
            <Route path="knowledge" element={<KnowledgePage />} />
            <Route path="knowledge-sources" element={<SourcesPage />} />
            <Route path="incidents" element={<IncidentsPage />} />
            <Route path="incidents/:id" element={<IncidentsPage />} />
            <Route path="rules" element={<RulesPage />} />
            <Route path="rules/:ruleId" element={<RulePage />} />
            <Route path="performance" element={<PerformancePage />} />
            <Route path="alert-rules" element={<AlertRulesPage />} />
            <Route path="dependency-map" element={<DependencyMapPage />} />
            <Route path="routing" element={<RoutingPage />} />
            <Route path="channels" element={<ChannelsPage />} />
            <Route path="company-sign-in" element={<CompanySignInPage />} />
            <Route path="data-privacy" element={<DataPrivacyPage />} />
            <Route path="integrations" element={<IntegrationsPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="ai-apps" element={<AiAppsPage />} />
            <Route path="access-rules" element={<AccessRulesPage />} />
            <Route path="p/ai_factory" element={<AssistantsPage />} />
            <Route path="user-context" element={<UserContextPage />} />
            <Route path="orchestrator" element={<OrchestratorPage />} />
            <Route path="assistant-chat" element={<StaffChatPage />} />
            <Route path="data-discovery" element={<DiscoveryPage />} />
            <Route path="investigate" element={<InvestigatePage />} />
            <Route path="tool-rules" element={<ToolRulesPage />} />
            <Route path="rag-protection" element={<RetrievalPage />} />
            <Route path="posture" element={<PosturePage />} />
            <Route path="governance-center" element={<GovernancePage />} />
            <Route path="policy-file" element={<PolicyFilePage />} />
            <Route path="risks" element={<RisksPage />} />
            <Route path="frameworks" element={<FrameworksPage />} />
            <Route path="p/aidr" element={<AlertsPage />} />
            <Route path="cases" element={<CasesPage />} />
            <Route path="cases/:id" element={<CasesPage />} />
            <Route path="baselines" element={<BaselinesPage />} />
            {(showSamples() ? SCREEN_PATHS : []).map((path) => (
              <Route key={path} path={path} element={<ScreenRoute />} />
            ))}
            <Route path="platform" element={<PlatformPage />} />
            <Route path="p/:productKey" element={<ProductHome />} />
            <Route path="logs" element={<LogsPage />} />
            <Route path="logs/:id" element={<RequestTracePage />} />
            <Route path="api-keys" element={<ApiKeysPage />} />
            <Route path="provider-keys" element={<ProviderKeysPage />} />
            <Route path="model-registry" element={<ModelRegistryPage />} />
            <Route path="provider-health" element={<ProviderHealthPage />} />
            <Route path="mcp-servers" element={<McpServersPage />} />
            <Route path="connectors" element={<ConnectorsPage />} />
            <Route path="experiments" element={<ExperimentsPage />} />
            <Route path="datasets" element={<DatasetsPage />} />
            <Route path="policy-plugins" element={<PolicyPluginsPage />} />
            <Route path="batch-jobs" element={<BatchJobsPage />} />
            <Route path="analytics-query" element={<AnalyticsQueryPage />} />
            <Route path="scores" element={<ScoresPage />} />
            <Route path="evaluators" element={<EvaluatorsPage />} />
            <Route path="eval-runs" element={<EvalRunsPage />} />
            <Route path="policy" element={<PolicyConfigPage />} />
            <Route path="teams" element={<TeamsPage />} />
            <Route path="users-roles" element={<UsersRolesPage />} />
            <Route path="organization-settings" element={<OrganizationSettingsPage />} />
            <Route path="billing" element={<BillingPage />} />
            <Route path="audit" element={<AuditLogPage />} />
            <Route path="playground" element={<PlaygroundPage />} />
            <Route path="conversations" element={<ConversationsPage />} />
            <Route path="conversations/:id" element={<ConversationsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </>
      )}
    </>
  );
}
