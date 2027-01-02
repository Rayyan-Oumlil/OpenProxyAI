import { useApi } from "../../components/screen/useApi";
import type { Fields, ToolChoice } from "./types";

type Props = { fields: Fields; set: (change: Partial<Fields>) => void };

const toggled = (list: string[], id: string, on: boolean) => (on ? [...list, id] : list.filter((x) => x !== id));

export function Basics({ fields, set }: Props) {
  const models = useApi<{ models: string[] }>("/api/v1/playground/models");
  return (
    <>
      <label className="inline-control">
        Name
        <input required maxLength={120} value={fields.name} onChange={(e) => set({ name: e.target.value })} />
      </label>
      <label className="inline-control">
        Instructions
        <textarea required rows={5} maxLength={20000} value={fields.instructions} onChange={(e) => set({ instructions: e.target.value })} />
      </label>
      <label className="inline-control">
        Model
        <input required list="assistant-models" value={fields.model} onChange={(e) => set({ model: e.target.value })} />
        <datalist id="assistant-models">
          {models.data?.models.map((m) => (
            <option key={m} value={m} />
          ))}
        </datalist>
      </label>
    </>
  );
}

function Tools({ fields, set }: Props) {
  const tools = useApi<{ name: string; description: string; reads_only: boolean }[]>("/api/v1/assistants/tools");
  if (!tools.data?.length) return null;
  const chosen = (name: string) => fields.tools.find((t) => t.name === name);
  const change = (next: ToolChoice[]) => set({ tools: next });
  return (
    <fieldset>
      <legend>Tools it may call</legend>
      {tools.data.map((t) => (
        <div key={t.name} className="row-actions">
          <label className="check-row">
            <input
              type="checkbox"
              checked={Boolean(chosen(t.name))}
              onChange={(e) => change(e.target.checked ? [...fields.tools, { name: t.name, approval: !t.reads_only }] : fields.tools.filter((x) => x.name !== t.name))}
            />
            {t.name}
          </label>
          <span className="trace-note">{t.description}</span>
          {chosen(t.name) ? (
            <label className="check-row">
              <input
                type="checkbox"
                aria-label={`Approve each call of ${t.name}`}
                checked={chosen(t.name)!.approval}
                onChange={(e) => change(fields.tools.map((x) => (x.name === t.name ? { ...x, approval: e.target.checked } : x)))}
              />
              An administrator approves each call
            </label>
          ) : null}
        </div>
      ))}
    </fieldset>
  );
}

export function Knowledge({ fields, set }: Props) {
  const sources = useApi<{ id: string; name: string }[]>("/api/v1/sources");
  return (
    <>
      {sources.data?.length ? (
        <fieldset>
          <legend>Knowledge sources it answers from</legend>
          {sources.data.map((s) => (
            <label key={s.id} className="check-row">
              <input type="checkbox" checked={fields.source_ids.includes(s.id)} onChange={(e) => set({ source_ids: toggled(fields.source_ids, s.id, e.target.checked) })} />
              {s.name}
            </label>
          ))}
        </fieldset>
      ) : null}
      <Tools fields={fields} set={set} />
      <label className="check-row">
        <input type="checkbox" checked={fields.memory} onChange={(e) => set({ memory: e.target.checked })} />
        Remember what each person asks it to
      </label>
    </>
  );
}

export function Audience({ fields, set }: Props) {
  const teams = useApi<{ id: string; name: string }[]>("/api/v1/teams");
  return (
    <fieldset>
      <legend>Who can use it (none ticked: everyone)</legend>
      {teams.data?.map((t) => (
        <label key={t.id} className="check-row">
          <input type="checkbox" checked={fields.team_ids.includes(t.id)} onChange={(e) => set({ team_ids: toggled(fields.team_ids, t.id, e.target.checked) })} />
          {t.name}
        </label>
      ))}
    </fieldset>
  );
}
