import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../app/App";
import raw from "./report.fixture.json";

afterEach(() => vi.restoreAllMocks());

function mockFetch(body: unknown, status = 200) {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(body), { status }) as Response);
}

describe("archive desk", () => {
  it("shows a skeleton while loading", () => {
    vi.spyOn(globalThis, "fetch").mockReturnValue(new Promise(() => {}));
    render(<App />);
    expect(screen.getByRole("status", { name: "Loading the report" })).toBeTruthy();
  });

  it("explains how to make results when there are none", async () => {
    mockFetch({}, 404);
    render(<App />);
    expect(await screen.findByText("No results yet")).toBeTruthy();
  });

  it("offers a retry when the report fails", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new Error("network down"));
    render(<App />);
    expect(await screen.findByText("The report did not load")).toBeTruthy();
    mockFetch(raw);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Every question, every design")).toBeTruthy();
  });

  it("shows three answers to the selected question and switches questions", async () => {
    mockFetch(raw);
    render(<App />);
    const tabs = await screen.findAllByRole("tab", { name: /./ });
    expect(screen.getAllByRole("list", { name: /^Steps taken by/ })).toHaveLength(3);
    const questionTabs = tabs.filter((t) => !/archives/.test(t.textContent ?? ""));
    await userEvent.click(questionTabs[questionTabs.length - 1]);
    expect(questionTabs[questionTabs.length - 1].getAttribute("aria-selected")).toBe("true");
  });

  it("renders every section", async () => {
    mockFetch(raw);
    render(<App />);
    expect(await screen.findByText("Turn one part off")).toBeTruthy();
    expect(screen.getByText("Which model version ships")).toBeTruthy();
    expect(screen.getByText("Claims written before the held-out run")).toBeTruthy();
  });
});
