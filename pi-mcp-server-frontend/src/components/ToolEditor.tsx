import {
  Alert,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControlLabel,
  MenuItem,
  Paper,
  Stack,
  Switch,
  TextField,
  Typography,
} from "@mui/material";
import { type SubmitEvent, useState } from "react";

import ErrorAlert from "@/components/ErrorAlert";
import { ApiError, createTool, replaceTool } from "@/lib/api";
import {
  PARAM_TYPES,
  type ParamType,
  TOOL_METHODS,
  type ToolMethod,
  type ToolParam,
  type ToolSpec,
} from "@/lib/types";
import { clearUnsavedTool, storeUnsavedTool } from "@/lib/unsavedTool";

const NEW_TOOL: ToolSpec = {
  name: "",
  description: "",
  method: "GET",
  url: "",
  params: [],
  read_only: false,
  enabled: true,
};

const NEW_PARAM: ToolParam = {
  name: "",
  type: "string",
  description: "",
  required: true,
};

interface Props {
  /** The tool to edit, or undefined to create one. */
  tool?: ToolSpec;
  /** Changes to carry on with after logging in again. */
  unsavedDraft?: ToolSpec;
  onSaved: (message: string) => void;
  onClose: () => void;
}

export default function ToolEditor({
  tool,
  unsavedDraft,
  onSaved,
  onClose,
}: Props) {
  const [draft, setDraft] = useState(unsavedDraft ?? tool ?? NEW_TOOL);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const hasError = (field: string) => error?.fields.includes(field) ?? false;

  function update(changes: Partial<ToolSpec>) {
    setDraft((current) => ({ ...current, ...changes }));
  }

  function updateParam(index: number, changes: Partial<ToolParam>) {
    update({
      params: draft.params.map((param, i) =>
        i === index ? { ...param, ...changes } : param
      ),
    });
  }

  function removeParam(index: number) {
    update({ params: draft.params.filter((_, i) => i !== index) });
    setError(null); // Its field paths may now point at the wrong parameter
  }

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const spec = {
      ...draft,
      name: draft.name.trim(),
      description: draft.description.trim(),
      url: draft.url.trim(),
      params: draft.params.map((param) => ({
        ...param,
        name: param.name.trim(),
        description: param.description.trim(),
      })),
    };

    setSaving(true);
    setError(null);
    // If the session has expired, the page reloads during the request and the editor opens again with this
    storeUnsavedTool({ original: tool, draft });
    try {
      const { message } = await (tool
        ? replaceTool(tool.name, spec)
        : createTool(spec));
      onSaved(message);
    } catch (e) {
      setError(e as ApiError);
      setSaving(false);
    } finally {
      clearUnsavedTool();
    }
  }

  function handleClose() {
    clearUnsavedTool();
    onClose();
  }

  return (
    <Dialog
      open
      fullWidth
      maxWidth="md"
      // A stray click outside shouldn't throw away what's been typed
      onClose={(_, reason) => reason !== "backdropClick" && handleClose()}
      aria-labelledby="editor-title"
      slotProps={{ paper: { component: "form", onSubmit: handleSubmit } }}
    >
      <DialogTitle id="editor-title">
        {tool ? `Edit ${tool.name}` : "New tool"}
      </DialogTitle>
      <DialogContent>
        <Stack spacing={2.5} sx={{ pt: 1 }}>
          {unsavedDraft && (
            <Alert severity="info">
              You had to log in again before this was saved. Your changes are
              still here, so save them now.
            </Alert>
          )}
          <TextField
            label="Name"
            value={draft.name}
            onChange={(e) => update({ name: e.target.value })}
            error={hasError("name")}
            helperText="Lowercase letters, digits and underscores, such as get_temperature"
            required
            autoFocus={!tool}
          />
          <TextField
            label="Description"
            value={draft.description}
            onChange={(e) => update({ description: e.target.value })}
            error={hasError("description")}
            helperText="Written for the model, which uses this to choose a tool. Say what it returns and when to use it."
            required
            multiline
            minRows={2}
          />
          <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
            <TextField
              label="Method"
              select
              value={draft.method}
              onChange={(e) => update({ method: e.target.value as ToolMethod })}
              sx={{ minWidth: 110 }}
            >
              {TOOL_METHODS.map((method) => (
                <MenuItem key={method} value={method}>
                  {method}
                </MenuItem>
              ))}
            </TextField>
            <TextField
              label="URL"
              value={draft.url}
              onChange={(e) => update({ url: e.target.value })}
              error={hasError("url")}
              helperText="Must be under one of the server's TOOLS_ALLOWED_BASE_URLS"
              required
              fullWidth
            />
          </Stack>

          <Stack spacing={1.5}>
            <Typography component="h3" variant="subtitle1">
              Parameters
            </Typography>
            <Typography variant="body2" color="textSecondary">
              {draft.method === "GET"
                ? "Sent as a query string."
                : "Sent as a JSON body."}{" "}
              Descriptions tell the model what to fill in.
            </Typography>
            {draft.params.map((param, index) => (
              <Paper
                key={index}
                role="group"
                aria-label={`Parameter ${index + 1}`}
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
                        updateParam(index, { name: e.target.value })
                      }
                      error={hasError(`params.${index}.name`)}
                      required
                      fullWidth
                    />
                    <TextField
                      label="Type"
                      size="small"
                      select
                      value={param.type}
                      onChange={(e) =>
                        updateParam(index, {
                          type: e.target.value as ParamType,
                        })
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
                      updateParam(index, { description: e.target.value })
                    }
                    error={hasError(`params.${index}.description`)}
                    required
                    multiline
                  />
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
                          updateParam(index, { required: e.target.checked })
                        }
                      />
                    }
                  />
                  <Button
                    size="small"
                    color="error"
                    onClick={() => removeParam(index)}
                    aria-label={`Remove parameter ${index + 1}`}
                  >
                    Remove
                  </Button>
                </Stack>
              </Paper>
            ))}
            <Button
              variant="outlined"
              sx={{ alignSelf: "flex-start" }}
              onClick={() => update({ params: [...draft.params, NEW_PARAM] })}
            >
              Add parameter
            </Button>
          </Stack>

          <Stack>
            <FormControlLabel
              label="Read-only: calling this tool changes nothing"
              control={
                <Switch
                  checked={draft.read_only}
                  onChange={(e) => update({ read_only: e.target.checked })}
                />
              }
            />
            <FormControlLabel
              label="Enabled: MCP clients can see this tool"
              control={
                <Switch
                  checked={draft.enabled}
                  onChange={(e) => update({ enabled: e.target.checked })}
                />
              }
            />
          </Stack>
        </Stack>
      </DialogContent>
      {error && (
        <Stack sx={{ px: 3, pt: 2 }}>
          <ErrorAlert message={error.message} />
        </Stack>
      )}
      <DialogActions sx={{ px: 3, py: 2 }}>
        <Button onClick={handleClose}>Cancel</Button>
        <Button type="submit" variant="contained" loading={saving}>
          {tool ? "Save" : "Create"}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
