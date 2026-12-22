import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

describe("App", () => {
  beforeEach(() => vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 404 }))));
  afterEach(() => vi.unstubAllGlobals());

  it("titles the not-found page", () => {
    render(<MemoryRouter initialEntries={["/no/such/page"]}><App /></MemoryRouter>);
    expect(screen.getByText(/Page not found/)).toBeInTheDocument();
    expect(document.title).toBe("Page not found · Clinical Trials Previewer");
  });

  it("opens a typed ID as a study, even one with a slash in it", async () => {
    render(<MemoryRouter><App /></MemoryRouter>);
    await userEvent.type(screen.getByRole("textbox", { name: /Open any study/ }), "nct0123/4567{Enter}");
    expect(await screen.findByRole("heading", { name: "That isn't a valid study ID" })).toBeInTheDocument();
  });
});
