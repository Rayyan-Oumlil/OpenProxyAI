import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { apiClient } from "../../api/client";
import type { ApiKeyCreatedResponse, TeamResponse } from "../../api/types";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { useAuth } from "../../state/AuthContext";

export function CreateFirstKey() {
  const { token } = useAuth();
  const client = useQueryClient();
  const teams = useApi<TeamResponse[]>("/api/v1/teams");
  const [name, setName] = useState("");
  const [teamId, setTeamId] = useState("");

  const create = useMutation({
    mutationFn: () => apiClient.post<ApiKeyCreatedResponse>("/api/v1/api-keys", { name: name.trim(), permissions: ["proxy:llm"], expires_at: null, team_id: teamId || null }, token!),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["api", "/api/v1/setup/progress"] });
      return client.invalidateQueries({ queryKey: ["api", "/api/v1/api-keys"] });
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate();
  }

  return (
    <Panel title="Create a key">
      <form className="stack" onSubmit={submit}>
        <label className="inline-control">
          Key name
          <input value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="inline-control">
          Team
          <select value={teamId} onChange={(e) => setTeamId(e.target.value)}>
            <option value="">No team</option>
            {(teams.data ?? []).map((team) => (
              <option key={team.id} value={team.id}>
                {team.name}
              </option>
            ))}
          </select>
        </label>
        <div className="row-actions">
          <button type="submit" disabled={!name.trim() || create.isPending}>
            Create key
          </button>
        </div>
        {create.data ? (
          <label className="inline-control">
            Your new key, shown once. Copy it now.
            <input readOnly value={create.data.key} onFocus={(e) => e.target.select()} />
          </label>
        ) : null}
        {create.isError ? <p role="alert">{create.error instanceof Error ? create.error.message : "Could not create the key"}</p> : null}
      </form>
    </Panel>
  );
}
