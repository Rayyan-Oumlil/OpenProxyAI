import { Panel } from "../../components/screen/Panel";
import { SAVED_QUESTIONS } from "../../sample-data/analytics";
import { useSample } from "../../sample-data/useSample";

function SavedList() {
  const [questions] = useSample("saved-questions", SAVED_QUESTIONS);
  return (
    <ul className="plain-list">
      {questions.map((question) => (
        <li key={question.id}>
          <span className="plain-list__main">{question.name}</span>
          <span className="text-muted">{question.runs}</span>
        </li>
      ))}
    </ul>
  );
}

export function SavedQuestions() {
  return (
    <Panel title="Saved questions">
      <SavedList />
    </Panel>
  );
}
