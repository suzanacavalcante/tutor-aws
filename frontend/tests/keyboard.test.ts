import { describe, expect, it } from "vitest";

import { isSubmitKey } from "@/lib/keyboard";

const key = (over: object) => ({ key: "Enter", shiftKey: false, isComposing: false, ...over });

describe("isSubmitKey", () => {
  it("Enter envia", () => expect(isSubmitKey(key({}))).toBe(true));
  it("Shift+Enter quebra linha", () => expect(isSubmitKey(key({ shiftKey: true }))).toBe(false));
  it("Enter durante composição (IME) não envia", () => expect(isSubmitKey(key({ isComposing: true }))).toBe(false));
  it("outras teclas não enviam", () => expect(isSubmitKey(key({ key: "a" }))).toBe(false));
});
