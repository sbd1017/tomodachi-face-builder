import { expect, test } from "vitest";
import { emptySpec, notACharacter } from "../src/spec";

test("only a character opens as one", () => {
  expect(notACharacter(emptySpec())).toBeNull();
  expect(notACharacter({ ...emptySpec("animal"), features: { eyes: { option: 3, sliders: { size: 2 } } } })).toBeNull();
  expect(notACharacter({ ...emptySpec(), birthday: null })).toBeNull();
  expect(notACharacter({ schema: "tfb-item", kind: "food", name: "Pizza", image: "" })).toContain("item");
  for (const bad of [null, 5, "x", [], {}, { features: [] }, { features: { eyes: null } }, { features: {}, personality: {} }, { features: {}, samples: { skin: null } }])
    expect(notACharacter(bad)).toContain("isn't a character");
});
