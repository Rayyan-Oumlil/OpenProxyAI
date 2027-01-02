import { useState, type FormEvent } from "react";

import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { useSend } from "../review/send";
import { Audience, Basics, Knowledge } from "./AssistantFields";
import { Problem } from "./Problem";
import { EMPTY, PATH, type Fields, type TestCase } from "./types";

type Template = { key: string; department: string; name: string; instructions: string; test_cases: TestCase[] };

const STEPS = ["What it does", "What it can use", "Who can use it"];

/** A new assistant, one step at a time, from nothing or from a department's starting point. */
export function NewAssistant() {
  const create = useSend();
  const templates = useApi<Template[]>(`${PATH}/templates`);
  const [fields, setFields] = useState<Fields>(EMPTY);
  const [cases, setCases] = useState<TestCase[]>([]);
  const [step, setStep] = useState(0);
  const set = (change: Partial<Fields>) => setFields((now) => ({ ...now, ...change }));
  const last = step === STEPS.length - 1;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!last) return setStep(step + 1);
    create.mutate(
      { method: "post", path: PATH, body: { ...fields, test_cases: cases } },
      {
        onSuccess: () => {
          setFields(EMPTY);
          setCases([]);
          setStep(0);
        },
      },
    );
  };

  return (
    <Panel title="New assistant">
      <Problem error={create.error} />
      <p className="trace-note">
        Step {step + 1} of {STEPS.length}: {STEPS[step]}
      </p>
      {step === 0 && templates.data?.length ? (
        <div className="row-actions">
          {templates.data.map((t) => (
            <button
              key={t.key}
              type="button"
              onClick={() => {
                set({ name: t.name, instructions: t.instructions });
                setCases(t.test_cases);
              }}
            >
              {t.department}: {t.name}
            </button>
          ))}
        </div>
      ) : null}
      <form className="stack-form" onSubmit={submit}>
        {step === 0 ? <Basics fields={fields} set={set} /> : null}
        {step === 1 ? <Knowledge fields={fields} set={set} /> : null}
        {step === 2 ? <Audience fields={fields} set={set} /> : null}
        <div className="row-actions">
          {step > 0 ? (
            <button type="button" onClick={() => setStep(step - 1)}>
              Back
            </button>
          ) : null}
          {/* Keys keep React from turning the clicked Next into a submit button mid-click. */}
          <button key={last ? "create" : "next"} type="submit" disabled={create.isPending}>
            {last ? "Create" : "Next"}
          </button>
        </div>
      </form>
    </Panel>
  );
}
