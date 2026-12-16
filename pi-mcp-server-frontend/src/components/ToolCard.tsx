import {
  Box,
  Button,
  Chip,
  FormControlLabel,
  Paper,
  Stack,
  Switch,
  Typography,
} from "@mui/material";

import { MONOSPACE } from "@/lib/theme";
import type { ToolSpec } from "@/lib/types";

interface Props {
  tool: ToolSpec;
  toggling: boolean;
  onToggle: () => void;
  onTest: () => void;
  onEdit: () => void;
  onDelete: () => void;
}

export default function ToolCard({
  tool,
  toggling,
  onToggle,
  onTest,
  onEdit,
  onDelete,
}: Props) {
  return (
    <Paper
      component="li"
      aria-label={tool.name}
      variant="outlined"
      sx={{ p: 2.5, listStyle: "none" }}
    >
      <Stack
        direction="row"
        sx={{ alignItems: "center", flexWrap: "wrap", columnGap: 1.5 }}
      >
        <Typography
          component="h2"
          sx={{
            fontFamily: MONOSPACE,
            fontWeight: 600,
            overflowWrap: "anywhere",
          }}
        >
          {tool.name}
        </Typography>
        {tool.read_only ? (
          <Chip label="Read-only" size="small" variant="outlined" />
        ) : (
          <Chip
            label="Can make changes"
            size="small"
            variant="outlined"
            color="warning"
          />
        )}
        <FormControlLabel
          sx={{ ml: "auto", mr: 0 }}
          labelPlacement="start"
          label={
            <Typography variant="body2" color="textSecondary">
              {tool.enabled ? "Enabled" : "Disabled"}
            </Typography>
          }
          control={
            <Switch
              checked={tool.enabled}
              disabled={toggling}
              onChange={onToggle}
              slotProps={{ input: { "aria-label": `Enable ${tool.name}` } }}
            />
          }
        />
      </Stack>

      <Box sx={{ opacity: tool.enabled ? 1 : 0.65 }}>
        <Typography sx={{ mt: 0.5, overflowWrap: "anywhere" }}>
          {tool.description}
        </Typography>
        <Typography
          variant="body2"
          color="textSecondary"
          sx={{ mt: 1, fontFamily: MONOSPACE, overflowWrap: "anywhere" }}
        >
          {tool.method} {tool.url}
        </Typography>
        {tool.params.length > 0 && (
          <Typography variant="body2" color="textSecondary" sx={{ mt: 0.5 }}>
            Parameters:{" "}
            {tool.params
              .map(({ name, required }) =>
                required ? name : `${name} (optional)`
              )
              .join(", ")}
          </Typography>
        )}
      </Box>

      <Stack direction="row" spacing={1} sx={{ mt: 1.5, ml: -1 }}>
        <Button size="small" onClick={onTest} aria-label={`Test ${tool.name}`}>
          Test
        </Button>
        <Button size="small" onClick={onEdit} aria-label={`Edit ${tool.name}`}>
          Edit
        </Button>
        <Button
          size="small"
          color="error"
          onClick={onDelete}
          aria-label={`Delete ${tool.name}`}
        >
          Delete
        </Button>
      </Stack>
    </Paper>
  );
}
