import { useRef } from 'react';
import { useFlowMotion } from '../lib/useFlowMotion';
import FlowDiagram from './FlowDiagram';
import RequestConsole from './RequestConsole';

export default function CheckpointDemo() {
  const root = useRef<HTMLDivElement>(null);
  const play = useFlowMotion(root);
  return (
    <div className="checkpoint" ref={root}>
      {/* The box comes first so it is on the first screen; the diagram below shows where the request goes. */}
      <RequestConsole play={play} />
      <FlowDiagram live />
    </div>
  );
}
