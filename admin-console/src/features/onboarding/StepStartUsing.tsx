import { useState } from "react";

import { firstRequest, SNIPPET_LANGUAGES, type SnippetLanguage } from "../../lib/snippets";

type StepStartUsingProps = {
  apiKey: string;
  onDismiss: () => void;
};

export function StepStartUsing({ apiKey, onDismiss }: StepStartUsingProps) {
  const [language, setLanguage] = useState<SnippetLanguage>("python");

  return (
    <div className="onboarding-step">
      <div className="onboarding-step-indicator">
        <span className="onboarding-dot onboarding-dot--done" />
        <span className="onboarding-dot onboarding-dot--done" />
        <span className="onboarding-dot onboarding-dot--active" />
      </div>

      <h2 className="onboarding-title">Start using OpenProxy</h2>
      <p className="onboarding-description">
        Drop this snippet into your project to send your first request.
      </p>

      <div className="onboarding-lang-tabs" role="tablist" aria-label="Language selector">
        {SNIPPET_LANGUAGES.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={language === id}
            className={`onboarding-lang-tab${language === id ? " onboarding-lang-tab--active" : ""}`}
            onClick={() => setLanguage(id)}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="onboarding-code-block" role="tabpanel">
        <pre>
          <code>{firstRequest(language, apiKey)}</code>
        </pre>
      </div>

      <button type="button" onClick={onDismiss}>
        Dismiss
      </button>
    </div>
  );
}
