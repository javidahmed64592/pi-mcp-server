// These match the models in pi_mcp_server/models.py

export const TOOL_METHODS = ["GET", "POST"] as const;
export type ToolMethod = (typeof TOOL_METHODS)[number];

export const PARAM_TYPES = [
  "string",
  "integer",
  "number",
  "boolean",
  "object",
] as const;
export type ParamType = (typeof PARAM_TYPES)[number];

export interface ToolParam {
  name: string;
  type: ParamType;
  description: string;
  required: boolean;
  /** Fields of an object. Other types don't have any. */
  params?: ToolParam[];
}

export interface ToolSpec {
  name: string;
  description: string;
  method: ToolMethod;
  url: string;
  params: ToolParam[];
  read_only: boolean;
  enabled: boolean;
}

export interface ToolFileError {
  file: string;
  error: string;
}

export interface ToolList {
  message: string;
  tools: ToolSpec[];
  errors: ToolFileError[];
}

export interface ToolResult {
  message: string;
  tool: ToolSpec;
}

export interface ToolTestResult {
  message: string;
  result: unknown;
}
