import { MenuItem, Paper, Stack, TextField, Typography } from "@mui/material";

import { type ArgumentValues, isFilledIn } from "@/lib/toolArguments";
import type { ToolParam } from "@/lib/types";

interface Props {
  params: ToolParam[];
  values: ArgumentValues;
  onChange: (path: string, value: string) => void;
  /** Where the object is that these are the fields of, such as `note.` */
  parent?: string;
  /** Whether the object will be sent, so that its required fields have to be filled in. */
  parentSent?: boolean;
}

/** Inputs for a tool's arguments. Objects have an input for each of their fields. */
export default function ArgumentFields({
  params,
  values,
  onChange,
  parent = "",
  parentSent = true,
}: Props) {
  return params.map((param) => {
    const path = `${parent}${param.name}`;
    if (param.type === "object") {
      return (
        <Paper
          key={path}
          role="group"
          aria-label={path}
          variant="outlined"
          sx={{ p: 2 }}
        >
          <Stack spacing={2.5}>
            <Typography variant="body2" color="textSecondary">
              {path}
              {param.required ? "" : " (optional)"}: {param.description}
            </Typography>
            <ArgumentFields
              params={param.params ?? []}
              values={values}
              onChange={onChange}
              parent={`${path}.`}
              parentSent={
                (parentSent && param.required) ||
                isFilledIn(param, path, values)
              }
            />
          </Stack>
        </Paper>
      );
    }
    return (
      <TextField
        key={path}
        label={`${param.name} (${param.type})`}
        value={values[path] ?? ""}
        onChange={(e) => onChange(path, e.target.value)}
        helperText={param.description}
        required={param.required && parentSent}
        select={param.type === "boolean"}
      >
        {param.type === "boolean" && [
          !(param.required && parentSent) && (
            <MenuItem key="unset" value="">
              Not set
            </MenuItem>
          ),
          <MenuItem key="true" value="true">
            true
          </MenuItem>,
          <MenuItem key="false" value="false">
            false
          </MenuItem>,
        ]}
      </TextField>
    );
  });
}
