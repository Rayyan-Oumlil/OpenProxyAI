import type { ScreenDefinition } from "./define";
import type { SCREEN_PATHS } from "./paths";
import { investigate, securityTests } from "./views/assurance";
import { baselines, caseDetail, cases, detectionAlerts } from "./views/detection";
import { dataDiscovery, employeeView, protectedContent, ragProtection } from "./views/dlp";
import { assistants, builder, knowledgeSources, liveAssistant, newAssistant, publish, releaseCheck } from "./views/factory";
import { accessRules, aiApps } from "./views/governance";
import { approvals, reviewQueue, userContext } from "./views/intelligence";
import { agents, alertRules } from "./views/observability";

/** One definition per route: the type fails the build when a route has no screen. */
export const SCREENS: Record<(typeof SCREEN_PATHS)[number], ScreenDefinition> = {
  "ai-apps": aiApps,
  "access-rules": accessRules,
  "employee-view": employeeView,
  "protected-content": protectedContent,
  "rag-protection": ragProtection,
  "data-discovery": dataDiscovery,
  "review-queue": reviewQueue,
  "user-context": userContext,
  approvals,
  agents,
  "alert-rules": alertRules,
  investigate,
  "security-tests": securityTests,
  "p/aidr": detectionAlerts,
  cases,
  "cases/:id": caseDetail,
  baselines,
  "p/ai_factory": assistants,
  "assistants/new": newAssistant,
  "knowledge-sources": knowledgeSources,
  "assistants/builder": builder,
  "assistants/release-check": releaseCheck,
  "assistants/publish": publish,
  "assistants/live": liveAssistant,
};
