import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { apiClient } from "../../api/client";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { useAuth } from "../../state/AuthContext";

const URL = "/api/v1/analytics/saved-queries";
const SCHEDULES = { none: "Saved", daily: "Runs daily", weekly: "Runs weekly" };

type Schedule = keyof typeof SCHEDULES;
type SavedQuestion = { id: string; name: string; spec: unknown; schedule: Schedule; last_run_at: string | null };

/** `spec` is the question just run, offered for saving; `onRun` runs a kept one again. */
export function SavedQuestions({ spec, onRun }: { spec?: unknown; onRun: (spec: unknown) => void }) {
  const { token } = useAuth();
  const client = useQueryClient();
  const list = useApi<SavedQuestion[]>(URL);
  const [name, setName] = useState("");
  const [schedule, setSchedule] = useState<Schedule>("none");

  const changed = () => client.invalidateQueries({ queryKey: ["api", URL] });
  const failed = (error: Error) => toast.error(error.message);
  const save = useMutation({
    mutationFn: () => apiClient.post(URL, { name: name.trim(), spec, schedule }, token!),
    onSuccess: () => {
      setName("");
      void changed();
    },
    onError: failed,
  });
  const remove = useMutation({ mutationFn: (id: string) => apiClient.del(`${URL}/${id}`, token!), onSuccess: changed, onError: failed });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (name.trim()) save.mutate();
  };

  return (
    <Panel title="Saved questions">
      {spec ? (
        <form className="composer__row" onSubmit={submit}>
          <label className="inline-control">
            Name
            <input value={name} maxLength={120} required onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="inline-control">
            Run it
            <select value={schedule} onChange={(e) => setSchedule(e.target.value as Schedule)}>
              <option value="none">Only when asked</option>
              <option value="daily">Every day</option>
              <option value="weekly">Every week</option>
            </select>
          </label>
          <button type="submit" className="btn-outline" disabled={save.isPending}>
            Save question
          </button>
        </form>
      ) : null}
      <Loaded query={list}>
        {(questions) =>
          questions.length === 0 ? (
            <p className="text-muted">Run a question, then save it here.</p>
          ) : (
            <ul className="plain-list">
              {questions.map((question) => (
                <li key={question.id}>
                  <span className="plain-list__main">
                    <button type="button" className="btn-link" onClick={() => onRun(question.spec)}>
                      {question.name}
                    </button>
                  </span>
                  <span className="text-muted">{SCHEDULES[question.schedule]}</span>
                  <button type="button" className="btn-link" aria-label={`Delete ${question.name}`} onClick={() => remove.mutate(question.id)}>
                    Delete
                  </button>
                </li>
              ))}
            </ul>
          )
        }
      </Loaded>
    </Panel>
  );
}
