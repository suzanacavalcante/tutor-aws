import { describe, expect, it, vi } from "vitest";

import { loadProgress } from "@/application/load-progress";

import { PROGRESS } from "./helpers";

describe("loadProgress", () => {
  it("sucesso vira ready com o progresso", async () => {
    const progress = PROGRESS as never;
    expect(await loadProgress("u", { fetchProgress: async () => ({ ok: true, progress }) })).toEqual({ status: "ready", progress });
  });

  it("falha vira error com a mensagem", async () => {
    expect(await loadProgress("u", { fetchProgress: async () => ({ ok: false, message: "fora do ar" }) })).toEqual({
      status: "error",
      message: "fora do ar",
    });
  });

  it("repassa o código do aluno", async () => {
    const spy = vi.fn(async () => ({ ok: false as const, message: "x" }));
    await loadProgress("ana-1", { fetchProgress: spy });
    expect(spy).toHaveBeenCalledWith("ana-1");
  });
});
