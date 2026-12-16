import type { ToolSpec } from "@/lib/types";

const STORAGE_KEY = "unsavedTool";

/** An edit that was being saved when the page reloaded to log in again. */
export interface UnsavedTool {
  /** The tool being edited, or undefined if it's a new one. */
  original?: ToolSpec;
  draft: ToolSpec;
}

// Session storage lasts through the login page, but not after the tab is closed

export function storeUnsavedTool(unsaved: UnsavedTool) {
  sessionStorage.setItem(STORAGE_KEY, JSON.stringify(unsaved));
}

export function readUnsavedTool(): UnsavedTool | null {
  const stored = sessionStorage.getItem(STORAGE_KEY);
  return stored ? (JSON.parse(stored) as UnsavedTool) : null;
}

export function clearUnsavedTool() {
  sessionStorage.removeItem(STORAGE_KEY);
}
