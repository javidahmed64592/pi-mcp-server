import {
  Button,
  FormControlLabel,
  MenuItem,
  Paper,
  Stack,
  Switch,
  TextField,
  Typography,
} from "@mui/material";

import { PARAM_TYPES, type ParamType, type ToolParam } from "@/lib/types";

const NEW_PARAM: ToolParam = {
  name: "",
  type: "string",
  description: "",
  required: true,
};

/** Change a parameter's type. Only objects have fields, and they need at least one. */
function withType({ params, ...param }: ToolParam, type: ParamType): ToolParam {
  return type === "object"
    ? { ...param, type, params: params ?? [NEW_PARAM] }
    : { ...param, type };
}

interface Props {
  params: ToolParam[];
  onChange: (params: ToolParam[]) => void;
  /** Called after removing a parameter, which changes the paths of the ones after it. */
  onRemoved: () => void;
  hasError: (field: string) => boolean;
  /** Path of the list in the tool, such as `params` or `params.0.params`. */
  path?: string;
  /** Number of the object that these are the fields of, such as "2" or "2.1". */
  parentNumber?: string;
}

/** Editor for a tool's parameters, or for the fields of one that is an object. */
export default function ParamList({
  params,
  onChange,
  onRemoved,
  hasError,
  path = "params",
  parentNumber,
}: Props) {
  function replace(index: number, param: ToolParam) {
    onChange(params.map((current, i) => (i === index ? param : current)));
  }

  return (
    <Stack spacing={1.5}>
      {params.map((param, index) => {
        const number = parentNumber
          ? `${parentNumber}.${index + 1}`
          : `${index + 1}`;
        const paramPath = `${path}.${index}`;
        return (
          <Paper
            key={index}
            role="group"
            aria-label={`Parameter ${number}`}
            variant="outlined"
            sx={{ p: 2 }}
          >
            <Stack spacing={2}>
              <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                <TextField
                  label="Name"
                  size="small"
                  value={param.name}
                  onChange={(e) =>
                    replace(index, { ...param, name: e.target.value })
                  }
                  error={hasError(`${paramPath}.name`)}
                  required
                  fullWidth
                />
                <TextField
                  label="Type"
                  size="small"
                  select
                  value={param.type}
                  onChange={(e) =>
                    replace(index, withType(param, e.target.value as ParamType))
                  }
                  sx={{ minWidth: 130 }}
                >
                  {PARAM_TYPES.map((type) => (
                    <MenuItem key={type} value={type}>
                      {type}
                    </MenuItem>
                  ))}
                </TextField>
              </Stack>
              <TextField
                label="Description"
                size="small"
                value={param.description}
                onChange={(e) =>
                  replace(index, { ...param, description: e.target.value })
                }
                error={hasError(`${paramPath}.description`)}
                required
                multiline
              />
              {param.type === "object" && (
                <Stack spacing={1.5}>
                  <Typography variant="body2" color="textSecondary">
                    Fields of this object:
                  </Typography>
                  <ParamList
                    params={param.params ?? []}
                    onChange={(fields) =>
                      replace(index, { ...param, params: fields })
                    }
                    onRemoved={onRemoved}
                    hasError={hasError}
                    path={`${paramPath}.params`}
                    parentNumber={number}
                  />
                </Stack>
              )}
            </Stack>
            <Stack
              direction="row"
              sx={{ mt: 1, justifyContent: "space-between" }}
            >
              <FormControlLabel
                label="Required"
                control={
                  <Switch
                    size="small"
                    checked={param.required}
                    onChange={(e) =>
                      replace(index, { ...param, required: e.target.checked })
                    }
                  />
                }
              />
              <Button
                size="small"
                color="error"
                onClick={() => {
                  onChange(params.filter((_, i) => i !== index));
                  onRemoved();
                }}
                aria-label={`Remove parameter ${number}`}
              >
                Remove
              </Button>
            </Stack>
          </Paper>
        );
      })}
      <Button
        variant="outlined"
        sx={{ alignSelf: "flex-start" }}
        onClick={() => onChange([...params, NEW_PARAM])}
        aria-label={
          parentNumber ? `Add field to parameter ${parentNumber}` : undefined
        }
      >
        {parentNumber ? "Add field" : "Add parameter"}
      </Button>
    </Stack>
  );
}
