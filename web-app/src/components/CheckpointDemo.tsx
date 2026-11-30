import FlowDiagram from './FlowDiagram';
import RequestConsole from './RequestConsole';
import type { PlayFlow } from './RequestConsole';

const playStill: PlayFlow = (_request, onVerdict) => onVerdict();

export default function CheckpointDemo() {
  return (
    <div className="checkpoint">
      <FlowDiagram />
      <RequestConsole play={playStill} />
    </div>
  );
}
