import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { apiClient } from "../../api/client";
import type { PolicyPreviewResponse, PolicyPreviewVerdict } from "../../api/types";
import { Chip, type Tone } from "../../components/screen/Chip";
import { Panel } from "../../components/screen/Panel";
import { useAuth } from "../../state/AuthContext";

const VERDICTS: Record<PolicyPreviewVerdict, { label: string; tone: Tone }> = {
  allowed: { label: "Would be sent", tone: "ok" },
  blocked_by_policy: { label: "Would be stopped by policy", tone: "err" },
  blocked_by_routing: { label: "No model may receive it", tone: "err" },
  would_block_if_enforced: { label: "Sent today, stopped if enforced", tone: "warn" },
};

/** Asks the gateway what it would do with a sentence. Nothing is sent to a model. */
export function SentenceTest({ model }: { model: string }) {
  const { token } = useAuth();
  const [text, setText] = useState("");
  const preview = useMutation({
    mutationFn: (content: string) =>
      apiClient.post<PolicyPreviewResponse>("/api/v1/policy/preview", { model, messages: [{ role: "user", content }] }, token!),
  });
  const result = preview.data;

  return (
    <Panel title="Test a sentence">
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          preview.mutate(text);
        }}
      >
        <label className="inline-control">
          Sentence to test
          <textarea rows={3} value={text} onChange={(event) => setText(event.target.value)} />
        </label>
        <p className="trace-note">Checked as a request to {model}. Nothing is sent to it.</p>
        <div className="row-actions">
          <button type="submit" disabled={!text.trim() || preview.isPending}>
            Test
          </button>
          {result ? <Chip tone={VERDICTS[result.verdict].tone}>{VERDICTS[result.verdict].label}</Chip> : null}
        </div>
        {result?.policy.explanation ? <p>{result.policy.explanation}</p> : null}
        {result && result.data_class.entities.length > 0 ? <p className="text-muted">Found: {result.data_class.entities.join(", ")}</p> : null}
        {preview.isError ? <p role="alert">{preview.error instanceof Error ? preview.error.message : "The test failed"}</p> : null}
      </form>
    </Panel>
  );
}
