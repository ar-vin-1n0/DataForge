import { createContext, useContext } from "react";
import type { components } from "../api/generated";
export type Workspace = components["schemas"]["WorkspaceResponse"];
export type Prefs = components["schemas"]["Preferences"];
export const Studio = createContext<{
  ws: Workspace;
  root: string;
  can: (p: string) => boolean;
  user: components["schemas"]["UserResponse"];
  prefs: Prefs;
}>({} as never);
export const useStudio = () => useContext(Studio);
