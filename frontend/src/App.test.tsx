import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("App", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("shows the empty repository list once loaded", async () => {
    vi.mocked(fetch).mockImplementation(async (url) => {
      if (String(url).endsWith("/repositories")) return jsonResponse([]);
      return jsonResponse({ detail: "not found" }, 404);
    });

    render(<App />);

    expect(await screen.findByText("No repositories registered.")).toBeTruthy();
  });

  it("registers a repository and shows it in the list", async () => {
    const newRepository = {
      id: "11111111-1111-1111-1111-111111111111",
      name: "example-repo",
      source_url: "https://github.com/example/example-repo",
      status: "registered",
      created_at: "2026-01-01T00:00:00Z",
    };
    vi.mocked(fetch).mockImplementation(async (url, options) => {
      const target = String(url);
      if (target.endsWith("/repositories") && options?.method === "POST") {
        return jsonResponse(newRepository, 201);
      }
      if (target.endsWith("/repositories")) return jsonResponse([]);
      return jsonResponse({ detail: "not found" }, 404);
    });

    render(<App />);
    await screen.findByText("No repositories registered.");

    const user = userEvent.setup();
    await user.type(screen.getByPlaceholderText("Repository name"), "example-repo");
    await user.type(
      screen.getByPlaceholderText("https://github.com/org/repo"),
      "https://github.com/example/example-repo",
    );
    await user.click(screen.getByRole("button", { name: /register/i }));

    expect(await screen.findByText("example-repo")).toBeTruthy();
  });

  it("shows an error message when registration fails", async () => {
    vi.mocked(fetch).mockImplementation(async (url, options) => {
      const target = String(url);
      if (target.endsWith("/repositories") && options?.method === "POST") {
        return jsonResponse({ detail: "Repository already exists" }, 400);
      }
      if (target.endsWith("/repositories")) return jsonResponse([]);
      return jsonResponse({ detail: "not found" }, 404);
    });

    render(<App />);
    await screen.findByText("No repositories registered.");

    const user = userEvent.setup();
    await user.type(screen.getByPlaceholderText("Repository name"), "duplicate");
    await user.type(
      screen.getByPlaceholderText("https://github.com/org/repo"),
      "https://github.com/example/duplicate",
    );
    await user.click(screen.getByRole("button", { name: /register/i }));

    expect(await screen.findByText("Repository already exists")).toBeTruthy();
  });
});
