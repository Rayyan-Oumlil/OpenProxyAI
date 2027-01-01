import { apiClient } from "../../api/client";
import type { Connector, ConnectorTemplate, CreateConnectorRequest, NewVersionRequest, UpdateConnectorRequest } from "./types";

const BASE = "/api/v1/connectors";

export const connectorsApi = {
  list: (token: string) => apiClient.get<Connector[]>(BASE, token),
  templates: (token: string) => apiClient.get<ConnectorTemplate[]>(`${BASE}/templates`, token),
  create: (data: CreateConnectorRequest, token: string) => apiClient.post<Connector>(BASE, data, token),
  update: (id: string, data: UpdateConnectorRequest, token: string) => apiClient.patch<Connector>(`${BASE}/${id}`, data, token),
  remove: (id: string, token: string) => apiClient.del<void>(`${BASE}/${id}`, token),
  check: (id: string, token: string) => apiClient.post<Connector>(`${BASE}/${id}/check`, {}, token),
  addVersion: (id: string, data: NewVersionRequest, token: string) => apiClient.post<Connector>(`${BASE}/${id}/versions`, data, token),
  activate: (id: string, version: number, token: string) =>
    apiClient.post<Connector>(`${BASE}/${id}/versions/${version}/activate`, {}, token),
};
