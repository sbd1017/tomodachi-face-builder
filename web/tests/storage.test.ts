import { expect, test } from "vitest";
import { slug } from "../src/storage";

test("names in other alphabets keep files of their own", () => {
  expect(slug("さくら")).not.toBe(slug("たろう"));
  expect(slug("さくら")).toMatch(/^character-[a-z0-9]+$/);
  expect(slug("さくら")).toBe(slug("さくら"));
});

test("plain and accented names keep the file they had", () => {
  expect(slug("Harley Quinn")).toBe("harley-quinn");
  expect(slug("Zoë Smith!")).toBe("zoe-smith");
  expect(slug("")).toBe("character");
});
