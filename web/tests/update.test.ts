// @vitest-environment node
import { expect, test, vi } from "vitest";

vi.mock("../src/dom", () => ({ h: () => ({}) }));
const { worthShowing } = await import("../src/update");

test("the notice shows for a newer version until it's closed", () => {
  const u = { version: "1.0.2", latest: "1.0.3", newer: true, url: "" };
  expect(worthShowing(u, null)).toBe(true);
  expect(worthShowing(u, "1.0.3")).toBe(false);
  expect(worthShowing({ ...u, latest: "1.0.4" }, "1.0.3")).toBe(true);
  expect(worthShowing({ ...u, newer: false }, null)).toBe(false);
  expect(worthShowing(null, null)).toBe(false);
});
