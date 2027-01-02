// Design file (web-app/design/<name>.dc.html) → address. A French version is the file <name>Fr, served under /fr.
export const ROUTES = {
  Home: ['/', 'OpenProxyAI: the LLM gateway your auditors can check', 'OpenProxyAI : la passerelle LLM que vos auditeurs peuvent vérifier'],
  Platform: ['/platform', 'Platform', 'Plateforme'],
  Gateway: ['/platform/gateway', 'Gateway'],
  Observability: ['/platform/observability', '360 Observability'],
  Governance: ['/platform/governance', 'Workforce Governance'],
  Dlp: ['/platform/dlp', 'Omni DLP'],
  Detection: ['/platform/detection', 'AI Detection and Response'],
  Intelligence: ['/platform/conversation-intelligence', 'Conversation Intelligence'],
  Foundry: ['/platform/knowledge-foundry', 'Knowledge Foundry'],
  Assurance: ['/platform/assurance', 'Assurance and Investigation'],
  Factory: ['/platform/ai-factory', 'AI Factory'],
  AgentFactory: ['/platform/agent-factory', 'Agent Factory'],
  McpGateway: ['/platform/enterprise-mcp', 'Enterprise MCP'],
  Workflow: ['/platform/workflow-automation', 'Workflow Automation'],
  ShadowAI: ['/platform/shadow-ai', 'Shadow AI'],
  CodingAgents: ['/platform/coding-agents', 'Coding Agents'],
  RedTeaming: ['/platform/red-teaming', 'Red Teaming'],
  SolveData: ['/solutions/security-teams', 'Security teams', 'Équipes de sécurité'],
  SolveAudit: ['/solutions/compliance', 'Compliance', 'Conformité'],
  SolveCost: ['/solutions/it-and-finance', 'IT and finance', 'TI et finances'],
  SolveAgents: ['/solutions/ai-agents', 'AI agents'],
  SolveQuality: ['/solutions/answer-quality', 'Answer quality'],
  SolveAssist: ['/solutions/assistant', 'Assistant'],
  Engineering: ['/engineering', 'Engineering', 'Ingénierie'],
  Integrations: ['/integrations', 'Integrations and models', 'Intégrations et modèles'],
  Trust: ['/security', 'Security and compliance', 'Sécurité et conformité'],
  Compare2: ['/compare', 'Compare AI gateways', 'Comparer les passerelles IA'],
  Pricing2: ['/pricing', 'Pricing', 'Tarifs'],
  Contact: ['/contact', 'Contact', 'Nous joindre'],
  Privacy: ['/privacy', 'Privacy', 'Confidentialité'],
  Terms: ['/terms', 'Terms', 'Conditions'],
  RegistreIA: ['/registre-ia', 'AI use register', 'Registre des usages de l’IA, modèle gratuit'], // French only: it follows Quebec law
  Missing: ['/404', 'Page not found', 'Page introuvable'],
};

/** "Home" → "/", "HomeFr" → "/fr". Fails on a link to a page the site does not have. */
export function addressOf(file) {
  const french = file.endsWith('Fr');
  const route = ROUTES[french ? file.slice(0, -2) : file];
  if (!route) throw new Error(`No address for the design page "${file}": add it to scripts/routes.mjs`);
  return french ? `/fr${route[0] === '/' ? '' : route[0]}` : route[0];
}
