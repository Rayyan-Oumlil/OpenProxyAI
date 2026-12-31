import type { Tone } from "../../components/screen/Chip";
import type { Stat } from "../../components/screen/StatStrip";

/** A table cell, fact value or line: plain text, a chip, a link to another screen, or a tick box. */
export type Cell = string | { chip: string; tone: Tone } | { text: string; to: string } | { check: boolean; label: string; text?: string; onToggle: () => void };

export interface FormField {
  name: string;
  label: string;
  options?: string[];
}

export interface ActionForm {
  title: string;
  fields: FormField[];
  submit: (values: Record<string, string>) => void;
}

/** Every button goes somewhere, does something or asks for something: the type allows no dead one. */
export type ScreenAction = { label: string; primary?: boolean } & ({ to: string; run?: () => void } | { run: () => void; to?: undefined } | { form: ActionForm; to?: undefined; run?: undefined });

export interface Card {
  title: string;
  chip?: { text: string; tone: Tone };
  lines: string[];
  actions?: ScreenAction[];
  /** Set when the card itself is a choice. */
  choice?: { selected: boolean; onSelect: () => void };
}

export type Block =
  | { kind: "stats"; stats: Stat[] }
  | { kind: "table"; title?: string; noun: string; head: string[]; rows: Cell[][]; links?: (string | undefined)[] }
  | { kind: "facts"; title: string; facts: [string, Cell][]; note?: string }
  | { kind: "fields"; title: string; fields: { label: string; value: string; onChange: (value: string) => void }[]; note?: string }
  | { kind: "text"; title?: string; lines: string[] }
  | { kind: "cards"; title?: string; cards: Card[] }
  | { kind: "steps"; steps: { label: string; done?: boolean; current?: boolean }[] }
  | { kind: "chart"; title: string; unit?: string; note: string; values: number[] }
  | { kind: "columns"; columns: Block[][] };

export interface ScreenSpec {
  title: string;
  description: string;
  actions?: ScreenAction[];
  blocks: Block[];
  /** A record opened over the list, as the design shows for one case. */
  panel?: { title: string; subtitle: string; closeTo: string; actions: ScreenAction[]; blocks: Block[] };
}

export const chip = (text: string, tone: Tone = "neutral"): Cell => ({ chip: text, tone });
export const link = (text: string, to: string): Cell => ({ text, to });
