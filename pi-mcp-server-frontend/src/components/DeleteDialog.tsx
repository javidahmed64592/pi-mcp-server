import {
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  Stack,
} from "@mui/material";
import { useState } from "react";

import ErrorAlert from "@/components/ErrorAlert";
import { deleteTool } from "@/lib/api";
import type { ToolSpec } from "@/lib/types";

interface Props {
  tool: ToolSpec;
  onDeleted: (message: string) => void;
  onClose: () => void;
}

export default function DeleteDialog({ tool, onDeleted, onClose }: Props) {
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleDelete() {
    setDeleting(true);
    setError(null);
    try {
      const { message } = await deleteTool(tool.name);
      onDeleted(message);
    } catch (e) {
      setError((e as Error).message);
      setDeleting(false);
    }
  }

  return (
    <Dialog open onClose={onClose} aria-labelledby="delete-title">
      <DialogTitle id="delete-title">Delete {tool.name}?</DialogTitle>
      <DialogContent>
        <Stack spacing={2}>
          <DialogContentText>
            This deletes {tool.name}.json from the tools directory. To hide the
            tool from MCP clients and keep it, disable it instead.
          </DialogContentText>
          {error && <ErrorAlert message={error} />}
        </Stack>
      </DialogContent>
      <DialogActions sx={{ px: 3, pb: 2 }}>
        <Button onClick={onClose} autoFocus>
          Cancel
        </Button>
        <Button
          variant="contained"
          color="error"
          loading={deleting}
          onClick={handleDelete}
        >
          Delete
        </Button>
      </DialogActions>
    </Dialog>
  );
}
