import type {
  ToolList,
  ToolResult,
  ToolSpec,
  ToolTestResult,
} from "@/lib/types";

const FIELD_LABELS: Record<string, string> = {
  name: "Name",
  description: "Description",
  method: "Method",
  url: "URL",
  params: "Parameters",
};

interface ValidationIssue {
  loc: (string | number)[];
  msg: string;
}

/** An error from the API, with a message that can be shown as it is. */
export class ApiError extends Error {
  /** Paths of the invalid fields, such as `url` or `params.0.name`. */
  readonly fields: string[];

  constructor(message: string, fields: string[] = []) {
    super(message);
    this.name = "ApiError";
    this.fields = fields;
  }
}

/** Describe where a validation issue is, such as "Parameter 1 name", or "Parameter 1.2 name" in an object. */
function describeField(path: (string | number)[]): string {
  const numbers: number[] = [];
  let rest = path;
  while (rest[0] === "params" && typeof rest[1] === "number") {
    numbers.push(rest[1] + 1);
    rest = rest.slice(2);
  }
  if (numbers.length > 0) {
    const label = `Parameter ${numbers.join(".")}`;
    if (rest.length === 0) {
      return label;
    }
    return `${label} ${rest[0] === "params" ? "fields" : rest.join(".")}`;
  }
  return FIELD_LABELS[String(path[0])] ?? path.join(".");
}

/** FastAPI sends a string for most errors, but a list of issues when the body isn't valid. */
function toApiError(status: number, detail: unknown): ApiError {
  if (typeof detail === "string" && detail) {
    return new ApiError(detail);
  }
  if (Array.isArray(detail)) {
    const issues = (detail as ValidationIssue[]).map(({ loc, msg }) => ({
      path: loc.slice(1), // The first part is always "body"
      message: msg.replace(/^Value error, /, ""),
    }));
    return new ApiError(
      issues
        .map(({ path, message }) =>
          path.length ? `${describeField(path)}: ${message}` : message
        )
        .join("\n"),
      issues.map(({ path }) => path.join("."))
    );
  }
  return new ApiError(`The server returned HTTP ${status}`);
}

async function request<T>(
  method: string,
  path = "",
  body?: unknown
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/tools${path}`, {
      method,
      redirect: "manual",
      headers:
        body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Could not reach the server");
  }

  if (response.type === "opaqueredirect") {
    // The session has expired and nginx is redirecting to the login page, which only works for page loads.
    // This never settles, so that no error appears while the page reloads.
    window.location.reload();
    return new Promise<T>(() => {});
  }

  const data = await response.json().catch(() => null);
  if (!response.ok || data === null) {
    throw toApiError(response.status, data?.detail);
  }
  return data as T;
}

const toolPath = (name: string) => `/${encodeURIComponent(name)}`;

export const listTools = () => request<ToolList>("GET");

export const reloadTools = () => request<ToolList>("POST", "/reload");

export const createTool = (spec: ToolSpec) =>
  request<ToolResult>("POST", "", spec);

export const replaceTool = (name: string, spec: ToolSpec) =>
  request<ToolResult>("PUT", toolPath(name), spec);

export const deleteTool = (name: string) =>
  request<ToolResult>("DELETE", toolPath(name));

export const testTool = (name: string, args: Record<string, unknown>) =>
  request<ToolTestResult>("POST", `${toolPath(name)}/test`, args);
