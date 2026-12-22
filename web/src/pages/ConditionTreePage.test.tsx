import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { axe } from "vitest-axe";
import App from "../App";
import { readJson } from "../test/fixtures";

const file = readJson("condition_tree.json");
const json = (body: unknown) => new Response(JSON.stringify(body), { headers: { "content-type": "application/json" } });
const show = (at = "/condition-tree") => render(<MemoryRouter initialEntries={[at]}><App /></MemoryRouter>);
const position = () => screen.getByRole("navigation", { name: "Position in the tree" });

describe("ConditionTreePage", () => {
  beforeEach(() => vi.stubGlobal("fetch", vi.fn(async (url: string) =>
    url.endsWith("condition_tree.json") ? json(file) : new Response("{}", { status: 404 }))));
  afterEach(() => vi.unstubAllGlobals());

  it("opens from the main menu, with no axe violations", async () => {
    const { container } = show("/data-processing");
    await userEvent.click(within(screen.getByRole("navigation", { name: "Main" })).getByRole("link", { name: "Condition tree" }));
    expect(await screen.findByRole("heading", { name: "Where small cell lung cancer fits in" })).toBeInTheDocument();
    expect(screen.getByText(/21% of trials/)).toBeInTheDocument();
    expect(screen.getByText(/^Question:/).parentElement).toHaveTextContent(
      "Question: How big a share of all registered trials is small cell lung cancer, and what sits next to it?");
    expect(await axe(container)).toHaveNoViolations();
  });

  it("zooms from the table, and back up", async () => {
    show();
    await userEvent.click(await screen.findByRole("button", { name: "Neoplasms" }));
    expect(screen.getByRole("heading", { name: "Groups inside Neoplasms" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Up one level" }));
    expect(screen.getByRole("heading", { name: "Groups inside All conditions" })).toBeInTheDocument();
  });

  it("zooms from a block, and out from the focused one", async () => {
    show("/condition-tree?at=C04");
    const chart = await screen.findByRole("img", { name: /inside Neoplasms/ });
    fireEvent.click(chart.querySelector(".tree-block.focus rect")!);
    expect(screen.getByRole("img", { name: /inside All conditions/ })).toBeInTheDocument();
    fireEvent.click(chart.querySelector(".tree-block.route rect")!);
    expect(within(position()).getByText("All conditions").tagName).toBe("BUTTON");
  });

  it("finds a condition by name", async () => {
    show();
    await userEvent.type(await screen.findByRole("searchbox", { name: "Find a condition" }), "small cell lung");
    await userEvent.click(within(screen.getByRole("list", { name: "Matching conditions" })).getByRole("button", { name: "Small Cell Lung Carcinoma" }));
    expect(within(position()).getByText("Small Cell Lung Carcinoma")).toHaveAttribute("aria-current", "location");
    expect(within(position()).getByRole("button", { name: "Lung Neoplasms" })).toBeInTheDocument();
  });

  it("opens the whole tree for an unknown place", async () => {
    show("/condition-tree?at=nope");
    expect(await screen.findByRole("heading", { name: "Groups inside All conditions" })).toBeInTheDocument();
  });
});
