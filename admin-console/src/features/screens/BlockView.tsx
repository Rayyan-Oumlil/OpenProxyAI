import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { Chip } from "../../components/screen/Chip";
import { Panel } from "../../components/screen/Panel";
import { SearchTable } from "../../components/screen/SearchTable";
import { StatStrip } from "../../components/screen/StatStrip";
import { TrendBars } from "../../components/screen/TrendBars";
import { ActionButton } from "./ActionButton";
import { CardGrid } from "./CardGrid";
import type { Block, Cell } from "./types";

function CellView({ cell }: { cell: Cell }) {
  if (typeof cell === "string") return <>{cell}</>;
  if ("to" in cell) return <Link to={cell.to} className="row-link">{cell.text}</Link>;
  if ("check" in cell) {
    return (
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={cell.check} onChange={cell.onToggle} aria-label={cell.label} />
        {cell.text}
      </label>
    );
  }
  return <Chip tone={cell.tone}>{cell.chip}</Chip>;
}

function cellText(cell: Cell): string {
  if (typeof cell === "string") return cell;
  if ("chip" in cell) return cell.chip;
  return cell.text ?? "";
}

function BlockTable({ block }: { block: Extract<Block, { kind: "table" }> }) {
  const navigate = useNavigate();
  const rows = block.rows.map((cells, index) => ({ id: String(index), cells, to: block.links?.[index] }));
  return (
    <Panel title={block.title} flush>
      <SearchTable
        caption={block.title ?? block.noun}
        noun={block.noun}
        rows={rows}
        getRowId={(row) => row.id}
        searchText={(row) => row.cells.map(cellText).join(" ")}
        columns={block.head.map((header, i) => ({ key: header || String(i), header, cell: (row: (typeof rows)[number]) => <CellView cell={row.cells[i]} /> }))}
        onRowClick={block.links ? (row) => row.to && navigate(row.to) : undefined}
        empty={{ title: `No ${block.noun}`, detail: "" }}
      />
    </Panel>
  );
}

function Facts({ block }: { block: Extract<Block, { kind: "facts" }> }) {
  return (
    <Panel title={block.title}>
      <dl className="facts">
        {block.facts.map(([label, value], i) => (
          <div key={`${label}-${i}`}>
            <dt>{label}</dt>
            <dd>
              <CellView cell={value} />
            </dd>
          </div>
        ))}
      </dl>
      {block.note ? <p className="trace-note">{block.note}</p> : null}
    </Panel>
  );
}

type FieldSpec = Extract<Block, { kind: "fields" }>["fields"][number];

/** Keeps its own text: the stored value comes back a tick later, which would move the cursor to the end. */
function Field({ label, value, onChange }: FieldSpec) {
  const [text, setText] = useState(value);
  return (
    <label className="inline-control">
      {label}
      <input
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          onChange(event.target.value);
        }}
      />
    </label>
  );
}

function Fields({ block }: { block: Extract<Block, { kind: "fields" }> }) {
  return (
    <Panel title={block.title}>
      <div className="field-grid">
        {block.fields.map((field) => (
          <Field key={field.label} {...field} />
        ))}
      </div>
      {block.note ? <p className="trace-note">{block.note}</p> : null}
    </Panel>
  );
}

export function BlockView({ block }: { block: Block }) {
  switch (block.kind) {
    case "stats":
      return <StatStrip stats={block.stats} />;
    case "table":
      return <BlockTable block={block} />;
    case "facts":
      return <Facts block={block} />;
    case "fields":
      return <Fields block={block} />;
    case "text":
      return (
        <Panel title={block.title}>
          <div className="stack">
            {block.lines.map((line) => (
              <p key={line}>{line}</p>
            ))}
          </div>
        </Panel>
      );
    case "cards":
      return <CardGrid title={block.title} cards={block.cards} renderAction={(action) => <ActionButton key={action.label} action={action} />} />;
    case "steps":
      return (
        <ol className="steps">
          {block.steps.map((step, index) => (
            <li key={step.label} data-done={step.done || undefined} aria-current={step.current ? "step" : undefined}>
              {step.done ? "✓" : index + 1} {step.label}
            </li>
          ))}
        </ol>
      );
    case "chart":
      return (
        <Panel title={block.title}>
          <TrendBars name={block.title} points={block.values.map((value, i) => ({ label: `Day ${i + 1}`, value }))} format={(v) => `${Number(v.toFixed(1))}${block.unit ?? ""}`} />
          <p className="trace-note">{block.note}</p>
        </Panel>
      );
    case "columns":
      return (
        <div className="split">
          {block.columns.map((column, i) => (
            <div key={i} className="stack">
              {column.map((inner, j) => (
                <BlockView key={j} block={inner} />
              ))}
            </div>
          ))}
        </div>
      );
  }
}
