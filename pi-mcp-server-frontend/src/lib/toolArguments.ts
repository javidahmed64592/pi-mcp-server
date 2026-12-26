import type { ToolParam } from "@/lib/types";

/** What has been typed for each argument, by its path, such as `hours` or `note.title`. */
export type ArgumentValues = Record<string, string>;

/** Check whether anything has been typed for a parameter, or for any field of an object. */
export function isFilledIn(
  param: ToolParam,
  path: string,
  values: ArgumentValues
): boolean {
  return param.type === "object"
    ? (param.params ?? []).some((field) =>
        isFilledIn(field, `${path}.${field.name}`, values)
      )
    : Boolean(values[path]);
}

/**
 * Build the arguments to send, leaving out optional ones that are empty.
 * The server converts text to each parameter's type, and reports any it can't.
 */
export function toArguments(
  params: ToolParam[],
  values: ArgumentValues,
  parent = ""
): Record<string, unknown> {
  return Object.fromEntries(
    params
      .map((param) => ({ param, path: `${parent}${param.name}` }))
      .filter(
        ({ param, path }) =>
          isFilledIn(param, path, values) ||
          (param.type === "object" && param.required)
      )
      .map(({ param, path }) => [
        param.name,
        param.type === "object"
          ? toArguments(param.params ?? [], values, `${path}.`)
          : values[path],
      ])
  );
}
