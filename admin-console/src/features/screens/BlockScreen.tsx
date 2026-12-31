import { useNavigate } from "react-router-dom";

import { SidePanel } from "../../components/screen/SidePanel";
import { PageHeader } from "../../components/ui/PageHeader";
import { ActionButton } from "./ActionButton";
import { BlockView } from "./BlockView";
import type { ScreenAction, ScreenSpec } from "./types";

const buttons = (actions: ScreenAction[]) => actions.map((action, i) => <ActionButton key={i} action={action} />);

export function BlockScreen({ spec }: { spec: ScreenSpec }) {
  const navigate = useNavigate();
  const { panel } = spec;
  return (
    <section className="page-wrap">
      <PageHeader title={spec.title} description={spec.description} actions={spec.actions ? <>{buttons(spec.actions)}</> : undefined} />
      <div className="sample-body">
        {spec.blocks.map((block, i) => (
          <BlockView key={i} block={block} />
        ))}
      </div>
      {panel ? (
        <SidePanel open title={panel.title} onClose={() => navigate(panel.closeTo)}>
          <p className="text-muted">{panel.subtitle}</p>
          <div className="row-actions">{buttons(panel.actions)}</div>
          {panel.blocks.map((block, i) => (
            <BlockView key={i} block={block} />
          ))}
        </SidePanel>
      ) : null}
    </section>
  );
}
