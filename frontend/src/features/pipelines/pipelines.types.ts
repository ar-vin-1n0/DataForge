export type Point = { x: number; y: number };
export type Node = {
  key: string;
  requires?: string[];
  operation: Record<string, any>;
  position?: Point | null;
};
