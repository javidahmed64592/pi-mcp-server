import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  MenuItem,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { type SubmitEvent, useState } from "react";

import ErrorAlert from "@/components/ErrorAlert";
import { testTool } from "@/lib/api";
import { MONOSPACE } from "@/lib/theme";
import type { ToolParam, ToolSpec } from "@/lib/types";

/** Build the arguments to send. The server converts text to each parameter's type, and reports any it can't. */
function toArguments(params: ToolParam[], values: Record<string, string>) {
  return Object.fromEntries(
    params
      .filter(({ name }) => values[name])
      .map(({ name }) => [name, values[name]])
  );
}

function formatResult(result: unknown): string {
  return typeof result === "string" ? result : JSON.stringify(result, null, 2);
}

interface Props {
  tool: ToolSpec;
  onClose: () => void;
}

export default function ToolTester({ tool, onClose }: Props) {
  const [values, setValues] = useState<Record<string, string>>({});
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<string | null>(null);

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setRunning(true);
    setError(null);
    setResult(null);
    try {
      const response = await testTool(
        tool.name,
        toArguments(tool.params, values)
      );
      setResult(formatResult(response.result));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setRunning(false);
    }
  }

  return (
    <Dialog
      open
      fullWidth
      maxWidth="md"
      onClose={onClose}
      aria-labelledby="tester-title"
      slotProps={{ paper: { component: "form", onSubmit: handleSubmit } }}
    >
      <DialogTitle id="tester-title">Test {tool.name}</DialogTitle>
      <DialogContent>
        <Stack spacing={2.5} sx={{ pt: 1 }}>
          {!tool.read_only && (
            <Alert severity="warning">
              This tool isn't marked as read-only. Running it makes a real call
              to {tool.url}, which may change something.
            </Alert>
          )}
          {tool.params.length === 0 && (
            <Typography color="textSecondary">
              This tool has no parameters.
            </Typography>
          )}
          {tool.params.map((param) => (
            <TextField
              key={param.name}
              label={`${param.name} (${param.type})`}
              value={values[param.name] ?? ""}
              onChange={(e) =>
                setValues((current) => ({
                  ...current,
                  [param.name]: e.target.value,
                }))
              }
              helperText={param.description}
              required={param.required}
              select={param.type === "boolean"}
            >
              {param.type === "boolean" && [
                !param.required && (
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
          ))}
          {error && <ErrorAlert message={error} />}
          {result !== null && (
            <Stack spacing={1}>
              <Typography component="h3" variant="subtitle2">
                Result
              </Typography>
              <Box
                component="pre"
                role="region"
                aria-label="Result"
                tabIndex={0}
                sx={{
                  m: 0,
                  p: 2,
                  maxHeight: "45vh",
                  overflow: "auto",
                  borderRadius: 1,
                  bgcolor: "background.default",
                  fontFamily: MONOSPACE,
                  fontSize: "0.85rem",
                }}
              >
                {result}
              </Box>
            </Stack>
          )}
        </Stack>
      </DialogContent>
      <DialogActions sx={{ px: 3, py: 2 }}>
        <Button onClick={onClose}>Close</Button>
        <Button
          type="submit"
          variant="contained"
          color={tool.read_only ? "primary" : "warning"}
          loading={running}
        >
          Run
        </Button>
      </DialogActions>
    </Dialog>
  );
}
