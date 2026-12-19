import { describe, expect, it } from "vitest";

import { SUGGESTIONS } from "@/lib/suggestions";
import { parseChatRequest } from "@/lib/validation";

describe("SUGGESTIONS", () => {
  it("tem os atalhos pedidos", () => {
    const labels = SUGGESTIONS.map((s) => s.label);
    expect(labels).toContain("Explique um serviço");
    expect(labels).toContain("Me dê uma questão");
  });

  it("toda mensagem pronta é aceita pelo proxy e os rótulos não se repetem", () => {
    for (const s of SUGGESTIONS) expect(parseChatRequest({ message: s.message }).ok).toBe(true);
    expect(new Set(SUGGESTIONS.map((s) => s.label)).size).toBe(SUGGESTIONS.length);
  });
});
