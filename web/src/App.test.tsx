import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useNavigate } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

describe("App", () => {
  beforeEach(() => vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 404 }))));
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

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

  it("on a page change, scrolls to the top and moves focus to the new page's heading", async () => {
    const scrollTo = vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
    render(<MemoryRouter initialEntries={["/overview"]}><App /></MemoryRouter>);
    await userEvent.click(within(screen.getByRole("navigation", { name: "Main" })).getByRole("link", { name: "Data processing" }));
    const heading = await screen.findByRole("heading", { level: 1, name: "How this data was made" });
    await waitFor(() => expect(heading).toHaveFocus());
    expect(scrollTo).toHaveBeenCalledWith(0, 0);
  });

  it("leaves focus and scroll alone on first load and when only the query changes", async () => {
    const scrollTo = vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
    function Requery() {
      const navigate = useNavigate();
      return <button type="button" onClick={() => navigate("/data-processing?x=1")}>Requery</button>;
    }
    render(<MemoryRouter initialEntries={["/data-processing"]}><Requery /><App /></MemoryRouter>);
    await new Promise((r) => setTimeout(r, 50));
    expect(document.body).toHaveFocus();
    const button = screen.getByRole("button", { name: "Requery" });
    await userEvent.click(button);
    await new Promise((r) => setTimeout(r, 50));
    expect(button).toHaveFocus();
    expect(scrollTo).not.toHaveBeenCalled();
  });

  it("Skip to content right after a page change keeps focus on the main content", async () => {
    vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
    render(<MemoryRouter initialEntries={["/overview"]}><App /></MemoryRouter>);
    await userEvent.click(within(screen.getByRole("navigation", { name: "Main" })).getByRole("link", { name: "Data processing" }));
    const heading = await screen.findByRole("heading", { level: 1, name: "How this data was made" });
    await waitFor(() => expect(heading).toHaveFocus());
    await userEvent.click(screen.getByRole("link", { name: "Skip to content" }));
    await new Promise((r) => setTimeout(r, 200));
    expect(screen.getByRole("main")).toHaveFocus();
  });

  it("a link to a section of a page keeps that section's scroll", async () => {
    const scrollTo = vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
    Element.prototype.scrollIntoView = vi.fn();
    function ToSection() {
      const navigate = useNavigate();
      return <button type="button" onClick={() => navigate("/data-processing?section=ai-summaries")}>Go</button>;
    }
    render(<MemoryRouter initialEntries={["/overview"]}><ToSection /><App /></MemoryRouter>);
    await userEvent.click(screen.getByRole("button", { name: "Go" }));
    await screen.findByRole("heading", { level: 1, name: "How this data was made" });
    await new Promise((r) => setTimeout(r, 50));
    expect(scrollTo).not.toHaveBeenCalled();
    expect(Element.prototype.scrollIntoView).toHaveBeenCalled();
  });

  it("Skip to content moves focus to the main content without changing the page", async () => {
    render(<MemoryRouter initialEntries={["/data-processing"]}><App /></MemoryRouter>);
    await userEvent.click(screen.getByRole("link", { name: "Skip to content" }));
    expect(screen.getByRole("main")).toHaveFocus();
    expect(screen.getByRole("heading", { level: 1, name: "How this data was made" })).toBeInTheDocument();
  });
});
