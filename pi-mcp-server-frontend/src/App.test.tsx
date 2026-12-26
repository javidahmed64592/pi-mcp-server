import {
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import App from "@/App";
import type { ToolSpec } from "@/lib/types";

const HISTORY: ToolSpec = {
  name: "get_history",
  description: "Get recent readings.",
  method: "GET",
  url: "http://upstream:9000/api/history",
  params: [
    {
      name: "hours",
      type: "integer",
      description: "How far back to look",
      required: true,
    },
    {
      name: "detailed",
      type: "boolean",
      description: "Include every reading",
      required: false,
    },
  ],
  read_only: true,
  enabled: true,
};

const RESTART: ToolSpec = {
  ...HISTORY,
  name: "restart",
  description: "Restart the service.",
  method: "POST",
  params: [],
  read_only: false,
};

const NOTE: ToolSpec = {
  ...RESTART,
  name: "change_note",
  description: "Change a note.",
  url: "http://upstream:9000/api/notes/{book}",
  params: [
    { name: "book", type: "string", description: "Book", required: true },
    {
      name: "note",
      type: "object",
      description: "The note",
      required: true,
      params: [
        { name: "title", type: "string", description: "Title", required: true },
        { name: "id", type: "integer", description: "ID", required: false },
      ],
    },
    {
      name: "style",
      type: "object",
      description: "How it looks",
      required: false,
      params: [
        {
          name: "colour",
          type: "string",
          description: "Colour",
          required: true,
        },
        { name: "bold", type: "boolean", description: "Bold", required: true },
      ],
    },
  ],
};

type Reply = { status?: number; body: unknown };

const fetchMock = vi.fn<typeof fetch>();
let replies: Record<string, Reply>;

/** Set the reply to a request, such as `POST /api/tools`. */
function reply(request: string, body: unknown, status = 200) {
  replies[request] = { status, body };
}

/** Get the bodies sent with a request. */
function sent(request: string): unknown[] {
  return fetchMock.mock.calls
    .filter(([url, init]) => `${init?.method} ${url}` === request)
    .map(([, init]) =>
      init?.body ? JSON.parse(init.body as string) : undefined
    );
}

async function renderApp() {
  const user = userEvent.setup();
  render(<App />);
  await waitFor(() =>
    expect(screen.queryByLabelText("Loading tools")).not.toBeInTheDocument()
  );
  return user;
}

beforeEach(() => {
  sessionStorage.clear();
  replies = {};
  reply("GET /api/tools", {
    message: "",
    tools: [HISTORY, RESTART],
    errors: [],
  });
  fetchMock.mockReset();
  fetchMock.mockImplementation(async (url, init) => {
    const { status, body } = replies[`${init?.method} ${url}`];
    return new Response(
      typeof body === "string" ? body : JSON.stringify(body),
      {
        status,
      }
    );
  });
  vi.stubGlobal("fetch", fetchMock);
});

describe("tool list", () => {
  it("shows each tool", async () => {
    await renderApp();
    const history = within(
      screen.getByRole("listitem", { name: HISTORY.name })
    );
    expect(history.getByText(`GET ${HISTORY.url}`)).toBeVisible();
    expect(history.getByText("Read-only")).toBeVisible();
    expect(
      history.getByText("Parameters: hours, detailed (optional)")
    ).toBeVisible();
    const restart = within(
      screen.getByRole("listitem", { name: RESTART.name })
    );
    expect(restart.getByText("Can make changes")).toBeVisible();
  });

  it("shows when there are no tools", async () => {
    reply("GET /api/tools", { message: "", tools: [], errors: [] });
    await renderApp();
    expect(screen.getByText(/There are no tools yet/)).toBeVisible();
  });

  it("shows skipped files, and clears them after a reload", async () => {
    reply("GET /api/tools", {
      message: "",
      tools: [],
      errors: [{ file: "broken.json", error: "Invalid JSON" }],
    });
    const user = await renderApp();
    expect(screen.getByText("broken.json")).toBeVisible();

    reply("POST /api/tools/reload", {
      message: "Loaded 1 tools",
      tools: [HISTORY],
      errors: [],
    });
    await user.click(screen.getByRole("button", { name: "Reload files" }));
    expect(await screen.findByText("Loaded 1 tools")).toBeVisible();
    expect(screen.queryByText("broken.json")).not.toBeInTheDocument();
    expect(screen.getByText(HISTORY.name)).toBeVisible();
  });

  it("keeps the tools on screen when a reload fails", async () => {
    const user = await renderApp();
    reply("POST /api/tools/reload", { detail: "Restart the container" }, 503);
    await user.click(screen.getByRole("button", { name: "Reload files" }));
    expect(await screen.findByText("Restart the container")).toBeVisible();
    expect(screen.getByText(HISTORY.name)).toBeVisible();
  });

  it("sends the whole definition when disabling a tool", async () => {
    const user = await renderApp();
    const disabled = { ...HISTORY, enabled: false };
    reply("PUT /api/tools/get_history", { message: "", tool: disabled });
    reply("GET /api/tools", { message: "", tools: [disabled], errors: [] });
    await user.click(
      screen.getByRole("switch", { name: "Enable get_history" })
    );
    expect(await screen.findByText("Disabled")).toBeVisible();
    expect(sent("PUT /api/tools/get_history")).toEqual([disabled]);
  });

  it("leaves a tool enabled when disabling it fails", async () => {
    const user = await renderApp();
    reply("PUT /api/tools/get_history", { detail: "Disk is full" }, 500);
    const toggle = screen.getByRole("switch", { name: "Enable get_history" });
    await user.click(toggle);
    expect(await screen.findByText("Disk is full")).toBeVisible();
    expect(toggle).toBeChecked();
  });
});

describe("tool editor", () => {
  it("creates a tool with a parameter", async () => {
    const user = await renderApp();
    reply("POST /api/tools", { message: "Created tool", tool: HISTORY });
    await user.click(screen.getByRole("button", { name: "New tool" }));
    const dialog = within(screen.getByRole("dialog"));
    await user.type(dialog.getByLabelText(/^Name/), "get_status");
    await user.type(dialog.getByLabelText(/^Description/), "Get the status.");
    await user.type(
      dialog.getByLabelText(/^URL/),
      " http://upstream:9000/api "
    );
    await user.click(dialog.getByRole("button", { name: "Add parameter" }));
    const param = within(dialog.getByRole("group", { name: "Parameter 1" }));
    await user.type(param.getByLabelText(/^Name/), "verbose");
    await user.type(param.getByLabelText(/^Description/), "More detail");
    await user.click(param.getByLabelText(/^Type/));
    await user.click(screen.getByRole("option", { name: "boolean" }));
    await user.click(param.getByRole("switch", { name: "Required" }));
    await user.click(dialog.getByRole("switch", { name: /^Read-only/ }));
    await user.click(dialog.getByRole("button", { name: "Create" }));

    expect(await screen.findByText("Created tool")).toBeVisible();
    expect(sent("POST /api/tools")).toEqual([
      {
        name: "get_status",
        description: "Get the status.",
        method: "GET",
        url: "http://upstream:9000/api",
        params: [
          {
            name: "verbose",
            type: "boolean",
            description: "More detail",
            required: false,
          },
        ],
        read_only: true,
        enabled: true,
      },
    ]);
  });

  it("creates a tool with an object", async () => {
    const user = await renderApp();
    reply("PUT /api/tools/restart", { message: "Updated", tool: RESTART });
    await user.click(screen.getByRole("button", { name: "Edit restart" }));
    const dialog = within(screen.getByRole("dialog"));
    await user.click(dialog.getByRole("button", { name: "Add parameter" }));
    const param = within(dialog.getByRole("group", { name: "Parameter 1" }));
    await user.type(param.getByLabelText(/^Name/), "note");
    await user.type(param.getByLabelText(/^Description/), "The note");
    await user.click(param.getByLabelText(/^Type/));
    await user.click(screen.getByRole("option", { name: "object" }));

    await user.click(
      dialog.getByRole("button", { name: "Add field to parameter 1" })
    );
    await user.click(
      dialog.getByRole("button", { name: "Remove parameter 1.1" })
    );
    const field = within(dialog.getByRole("group", { name: "Parameter 1.1" }));
    await user.type(field.getByLabelText(/^Name/), " title ");
    await user.type(field.getByLabelText(/^Description/), "Title");
    await user.click(dialog.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("Updated")).toBeVisible();
    expect(sent("PUT /api/tools/restart")).toEqual([
      {
        ...RESTART,
        params: [
          {
            name: "note",
            type: "object",
            description: "The note",
            required: true,
            params: [
              {
                name: "title",
                type: "string",
                description: "Title",
                required: true,
              },
            ],
          },
        ],
      },
    ]);
  });

  it("drops the fields of a parameter that is no longer an object", async () => {
    reply("GET /api/tools", { message: "", tools: [NOTE], errors: [] });
    const user = await renderApp();
    reply("PUT /api/tools/change_note", { message: "Updated", tool: NOTE });
    await user.click(screen.getByRole("button", { name: "Edit change_note" }));
    const dialog = within(screen.getByRole("dialog"));
    const param = within(dialog.getByRole("group", { name: "Parameter 2" }));
    await user.click(param.getAllByLabelText(/^Type/)[0]);
    await user.click(screen.getByRole("option", { name: "string" }));
    await user.click(dialog.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("Updated")).toBeVisible();
    const [spec] = sent("PUT /api/tools/change_note") as ToolSpec[];
    expect(spec.params[1]).toEqual({
      name: "note",
      type: "string",
      description: "The note",
      required: true,
    });
  });

  it("marks the field of an object that the API rejects", async () => {
    reply("GET /api/tools", { message: "", tools: [NOTE], errors: [] });
    const user = await renderApp();
    reply(
      "PUT /api/tools/change_note",
      {
        detail: [
          { loc: ["body", "params", 1, "params", 0, "name"], msg: "Bad name" },
          { loc: ["body", "params", 1, "params"], msg: "Not unique" },
          { loc: ["body", "params", 2], msg: "No fields" },
        ],
      },
      422
    );
    await user.click(screen.getByRole("button", { name: "Edit change_note" }));
    const dialog = within(screen.getByRole("dialog"));
    await user.click(dialog.getByRole("button", { name: "Save" }));

    expect(await dialog.findByRole("alert")).toHaveTextContent(
      "Parameter 2.1 name: Bad name Parameter 2 fields: Not unique Parameter 3: No fields"
    );
    const field = within(dialog.getByRole("group", { name: "Parameter 2.1" }));
    expect(field.getByLabelText(/^Name/)).toBeInvalid();
  });

  it("renames a tool and removes a parameter", async () => {
    const user = await renderApp();
    reply("PUT /api/tools/get_history", { message: "Updated", tool: HISTORY });
    await user.click(screen.getByRole("button", { name: "Edit get_history" }));
    const dialog = within(screen.getByRole("dialog"));
    const name = dialog.getAllByLabelText(/^Name/)[0];
    await user.clear(name);
    await user.type(name, "renamed");
    await user.click(
      dialog.getByRole("button", { name: "Remove parameter 1" })
    );
    await user.click(dialog.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("Updated")).toBeVisible();
    expect(sent("PUT /api/tools/get_history")).toEqual([
      { ...HISTORY, name: "renamed", params: [HISTORY.params[1]] },
    ]);
  });

  it("keeps the form open and marks the fields the API rejects", async () => {
    const user = await renderApp();
    reply(
      "PUT /api/tools/get_history",
      {
        detail: [
          { loc: ["body", "name"], msg: "String should match pattern" },
          {
            loc: ["body", "params", 0, "name"],
            msg: "Value error, 'class' is a reserved word",
          },
        ],
      },
      422
    );
    await user.click(screen.getByRole("button", { name: "Edit get_history" }));
    const dialog = within(screen.getByRole("dialog"));
    await user.click(dialog.getByRole("button", { name: "Save" }));

    expect(await dialog.findByRole("alert")).toHaveTextContent(
      "Name: String should match pattern Parameter 1 name: 'class' is a reserved word"
    );
    const [name, firstParam, secondParam] = dialog.getAllByLabelText(/^Name/);
    expect(name).toBeInvalid();
    expect(firstParam).toBeInvalid();
    expect(secondParam).toBeValid();
  });
});

describe("tool tester", () => {
  it("sends the arguments that were filled in and shows the result", async () => {
    const user = await renderApp();
    reply("POST /api/tools/get_history/test", {
      message: "",
      result: { temperature: 50 },
    });
    await user.click(screen.getByRole("button", { name: "Test get_history" }));
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.queryByRole("alert")).not.toBeInTheDocument();
    await user.type(dialog.getByLabelText(/^hours/), "24");
    await user.click(dialog.getByRole("button", { name: "Run" }));

    expect(
      await dialog.findByRole("region", { name: "Result" })
    ).toHaveTextContent('{ "temperature": 50 }');
    expect(sent("POST /api/tools/get_history/test")).toEqual([{ hours: "24" }]);
  });

  it("sends the fields of an object, and leaves out an empty optional one", async () => {
    reply("GET /api/tools", { message: "", tools: [NOTE], errors: [] });
    const user = await renderApp();
    reply("POST /api/tools/change_note/test", { message: "", result: "ok" });
    await user.click(screen.getByRole("button", { name: "Test change_note" }));
    const dialog = within(screen.getByRole("dialog"));
    const style = within(dialog.getByRole("group", { name: "style" }));
    expect(style.getByLabelText(/^colour/)).not.toBeRequired();
    await user.type(dialog.getByLabelText(/^book/), "work");
    const note = within(dialog.getByRole("group", { name: "note" }));
    expect(note.getByLabelText(/^title/)).toBeRequired();
    await user.type(note.getByLabelText(/^title/), "Hi");
    await user.click(dialog.getByRole("button", { name: "Run" }));
    await dialog.findByRole("region", { name: "Result" });

    // Filling in one field means that the object is sent, so its required fields are needed
    await user.type(style.getByLabelText(/^colour/), "red");
    expect(style.getByLabelText(/^colour/)).toBeRequired();
    await user.click(style.getByLabelText(/^bold/));
    await user.click(screen.getByRole("option", { name: "true" }));
    await user.click(dialog.getByRole("button", { name: "Run" }));
    await dialog.findByRole("region", { name: "Result" });

    expect(sent("POST /api/tools/change_note/test")).toEqual([
      { book: "work", note: { title: "Hi" } },
      {
        book: "work",
        note: { title: "Hi" },
        style: { colour: "red", bold: "true" },
      },
    ]);
  });

  it("warns before running a tool that can make changes", async () => {
    const user = await renderApp();
    reply(
      "POST /api/tools/restart/test",
      { detail: "returned HTTP 500: broken" },
      502
    );
    await user.click(screen.getByRole("button", { name: "Test restart" }));
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByRole("alert")).toHaveTextContent(/may change something/);
    expect(sent("POST /api/tools/restart/test")).toEqual([]);

    await user.click(dialog.getByRole("button", { name: "Run" }));
    expect(await dialog.findByText("returned HTTP 500: broken")).toBeVisible();
  });
});

describe("deleting", () => {
  it("only deletes after confirming", async () => {
    const user = await renderApp();
    await user.click(screen.getByRole("button", { name: "Delete restart" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() =>
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
    );
    expect(sent("DELETE /api/tools/restart")).toEqual([]);

    reply("DELETE /api/tools/restart", { message: "Deleted", tool: RESTART });
    await user.click(screen.getByRole("button", { name: "Delete restart" }));
    const dialog = within(
      screen.getByRole("dialog", { name: "Delete restart?" })
    );
    await user.click(dialog.getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("Deleted")).toBeVisible();
    expect(sent("DELETE /api/tools/restart")).toHaveLength(1);
  });

  it("shows why a tool couldn't be deleted", async () => {
    const user = await renderApp();
    reply("DELETE /api/tools/restart", { detail: "It does not exist" }, 404);
    await user.click(screen.getByRole("button", { name: "Delete restart" }));
    const dialog = within(screen.getByRole("dialog"));
    await user.click(dialog.getByRole("button", { name: "Delete" }));
    expect(await dialog.findByText("It does not exist")).toBeVisible();
  });
});

describe("connection problems", () => {
  it("reloads the page when the session has expired", async () => {
    const reload = vi.fn();
    vi.stubGlobal("location", { ...window.location, reload });
    fetchMock.mockResolvedValue({ type: "opaqueredirect" } as Response);
    render(<App />);
    await waitFor(() => expect(reload).toHaveBeenCalledOnce());
    expect(fetchMock.mock.calls[0][1]?.redirect).toBe("manual");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("keeps unsaved changes when the session expires while saving", async () => {
    const user = await renderApp();
    const reload = vi.fn();
    vi.stubGlobal("location", { ...window.location, reload });
    await user.click(screen.getByRole("button", { name: "Edit get_history" }));
    let dialog = within(screen.getByRole("dialog"));
    await user.type(dialog.getAllByLabelText(/^Name/)[0], "_new");
    fetchMock.mockResolvedValueOnce({ type: "opaqueredirect" } as Response);
    await user.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(reload).toHaveBeenCalledOnce());

    // The page loads again after logging in
    cleanup();
    await renderApp();
    dialog = within(screen.getByRole("dialog", { name: "Edit get_history" }));
    expect(dialog.getByText(/You had to log in again/)).toBeVisible();
    expect(dialog.getAllByLabelText(/^Name/)[0]).toHaveValue("get_history_new");
    reply("PUT /api/tools/get_history", { message: "Updated", tool: HISTORY });
    await user.click(dialog.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Updated")).toBeVisible();

    // Nothing is left to restore once it's saved
    cleanup();
    await renderApp();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("shows when the server can't be reached", async () => {
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
    await renderApp();
    expect(screen.getByText("Could not reach the server")).toBeVisible();
  });

  it("shows the status when the reply isn't JSON", async () => {
    reply("GET /api/tools", "<html>Bad Gateway</html>", 502);
    await renderApp();
    expect(screen.getByText("The server returned HTTP 502")).toBeVisible();
  });
});
