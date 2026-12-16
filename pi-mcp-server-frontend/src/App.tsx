import {
  Alert,
  AlertTitle,
  Box,
  Button,
  CircularProgress,
  Container,
  Snackbar,
  Stack,
  Typography,
} from "@mui/material";
import { useCallback, useEffect, useState } from "react";

import DeleteDialog from "@/components/DeleteDialog";
import ErrorAlert from "@/components/ErrorAlert";
import ToolCard from "@/components/ToolCard";
import ToolEditor from "@/components/ToolEditor";
import ToolTester from "@/components/ToolTester";
import { listTools, reloadTools, replaceTool } from "@/lib/api";
import type { ToolList, ToolSpec } from "@/lib/types";
import { readUnsavedTool } from "@/lib/unsavedTool";

type OpenDialog =
  | { kind: "edit"; tool?: ToolSpec; unsavedDraft?: ToolSpec }
  | { kind: "test" | "delete"; tool: ToolSpec };

/** Carry on with an edit that was interrupted by having to log in again. */
function restoreEditor(): OpenDialog | null {
  const unsaved = readUnsavedTool();
  return (
    unsaved && {
      kind: "edit",
      tool: unsaved.original,
      unsavedDraft: unsaved.draft,
    }
  );
}

export default function App() {
  const [list, setList] = useState<ToolList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notification, setNotification] = useState<string | null>(null);
  const [dialog, setDialog] = useState<OpenDialog | null>(restoreEditor);
  const [reloading, setReloading] = useState(false);
  const [toggling, setToggling] = useState<string | null>(null);

  const closeDialog = () => setDialog(null);

  const refresh = useCallback(async () => {
    try {
      setList(await listTools());
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    void (async () => {
      await refresh();
    })();
  }, [refresh]);

  async function handleChanged(message: string) {
    closeDialog();
    setNotification(message);
    await refresh();
  }

  async function handleReload() {
    setReloading(true);
    try {
      const reloaded = await reloadTools();
      setList(reloaded);
      setError(null);
      setNotification(reloaded.message);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setReloading(false);
    }
  }

  async function handleToggle(tool: ToolSpec) {
    setToggling(tool.name);
    try {
      await replaceTool(tool.name, { ...tool, enabled: !tool.enabled });
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setToggling(null);
    }
  }

  return (
    <Container component="main" maxWidth="md" sx={{ py: { xs: 3, sm: 5 } }}>
      <Stack spacing={3}>
        <Stack
          direction="row"
          sx={{
            alignItems: "center",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: 2,
          }}
        >
          <Stack direction="row" spacing={1.5} sx={{ alignItems: "center" }}>
            <img src="/favicon.svg" alt="" width={40} height={40} />
            <Typography component="h1" variant="h5" sx={{ fontWeight: 600 }}>
              Pi MCP Server
            </Typography>
          </Stack>
          <Stack direction="row" spacing={1.5}>
            <Button
              variant="outlined"
              loading={reloading}
              onClick={handleReload}
              title="Read the tool files again, for example after pulling changes"
            >
              Reload files
            </Button>
            <Button
              variant="contained"
              onClick={() => setDialog({ kind: "edit" })}
            >
              New tool
            </Button>
          </Stack>
        </Stack>

        <Typography variant="body2" color="textSecondary">
          MCP clients see changes to tools after they reconnect. In Claude Code,
          run /mcp and reconnect.
        </Typography>

        {error && <ErrorAlert message={error} />}

        {list && list.errors.length > 0 && (
          <Alert severity="warning">
            <AlertTitle>Some tool files were skipped</AlertTitle>
            <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
              {list.errors.map(({ file, error: reason }) => (
                <Box
                  component="li"
                  key={file}
                  sx={{ overflowWrap: "anywhere" }}
                >
                  <strong>{file}</strong>: {reason}
                </Box>
              ))}
            </Box>
          </Alert>
        )}

        {!list && !error && (
          <CircularProgress
            aria-label="Loading tools"
            sx={{ alignSelf: "center" }}
          />
        )}

        {list?.tools.length === 0 && (
          <Typography color="textSecondary" sx={{ textAlign: "center", py: 6 }}>
            There are no tools yet. Create one to make an HTTP endpoint
            available to MCP clients.
          </Typography>
        )}

        {list && list.tools.length > 0 && (
          <Stack component="ul" spacing={2} sx={{ m: 0, p: 0 }}>
            {list.tools.map((tool) => (
              <ToolCard
                key={tool.name}
                tool={tool}
                toggling={toggling === tool.name}
                onToggle={() => handleToggle(tool)}
                onTest={() => setDialog({ kind: "test", tool })}
                onEdit={() => setDialog({ kind: "edit", tool })}
                onDelete={() => setDialog({ kind: "delete", tool })}
              />
            ))}
          </Stack>
        )}
      </Stack>

      {dialog?.kind === "edit" && (
        <ToolEditor
          tool={dialog.tool}
          unsavedDraft={dialog.unsavedDraft}
          onSaved={handleChanged}
          onClose={closeDialog}
        />
      )}
      {dialog?.kind === "test" && (
        <ToolTester tool={dialog.tool} onClose={closeDialog} />
      )}
      {dialog?.kind === "delete" && (
        <DeleteDialog
          tool={dialog.tool}
          onDeleted={handleChanged}
          onClose={closeDialog}
        />
      )}

      {notification && (
        <Snackbar
          open
          autoHideDuration={4000}
          onClose={(_, reason) =>
            reason !== "clickaway" && setNotification(null)
          }
          message={notification}
        />
      )}
    </Container>
  );
}
