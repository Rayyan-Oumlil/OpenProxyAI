export type ConnectorKind = "openapi" | "soap" | "database";
export type HealthStatus = "untested" | "ok" | "reachable" | "failed";
export type ConnectorScanMode = "off" | "log" | "redact" | "block";
export type AuthType = "none" | "bearer" | "basic" | "api_key";

export interface ConnectorTool {
  name: string;
  description: string;
  write: boolean;
  enabled: boolean;
  target: string;
}

export interface Connector {
  id: string;
  name: string;
  kind: ConnectorKind;
  base_url: string;
  auth_type: string;
  has_secret: boolean;
  is_active: boolean;
  scan_mode: ConnectorScanMode;
  template: string | null;
  health_path: string | null;
  health_status: HealthStatus;
  health_detail: string | null;
  health_checked_at: string | null;
  current_version: number;
  tables: string[];
  tools: ConnectorTool[];
  skipped: { operation: string; reason: string }[];
  versions: { version: number; tool_count: number; created_at: string }[];
  created_at: string;
}

export interface ConnectorTemplate {
  key: string;
  name: string;
  address_hint: string;
  tested_on_real_system: boolean;
}

export interface ConnectorAuth {
  type: AuthType;
  token?: string;
  username?: string;
  password?: string;
  header?: string;
  value?: string;
}

export interface CreateConnectorRequest {
  name: string;
  kind: ConnectorKind;
  base_url?: string;
  document?: string;
  template?: string;
  auth?: ConnectorAuth;
  health_path?: string;
  database?: {
    host: string;
    port: number;
    database: string;
    user: string;
    password: string;
    sslmode: "verify" | "require" | "disable";
    tables: string[];
  };
}

export interface UpdateConnectorRequest {
  is_active?: boolean;
  base_url?: string;
  auth?: ConnectorAuth;
  password?: string;
  enabled_tools?: string[];
  health_path?: string;
  scan_mode?: ConnectorScanMode;
}

export interface NewVersionRequest {
  document?: string;
  tables?: string[];
}
