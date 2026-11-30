/** The wire shapes of the flow diagram, in percent of its box. Drawing and motion share them, so dots stay on the lines. */
export type SourceId = 'people' | 'apps' | 'agents';
export type DestId = 'models' | 'tools' | 'else';

type Point = readonly [number, number];

const WIRES: Record<SourceId | DestId, readonly Point[]> = {
  people: [[8, 14], [32, 14], [30, 50], [50, 50]],
  apps: [[8, 50], [50, 50]],
  agents: [[8, 86], [32, 86], [30, 50], [50, 50]],
  models: [[50, 50], [70, 50], [68, 14], [92, 14]],
  tools: [[50, 50], [92, 50]],
  else: [[50, 50], [70, 50], [68, 86], [92, 86]],
};

/** Two points make a line, four make a cubic curve. */
export function wirePath(id: SourceId | DestId, width = 100, height = 100): string {
  const [start, ...rest] = WIRES[id].map(([x, y]) => `${(x * width) / 100} ${(y * height) / 100}`);
  return `M${start} ${rest.length === 1 ? 'L' : 'C'}${rest.join(' ')}`;
}
