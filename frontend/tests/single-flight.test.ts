import { describe, expect, it, vi } from "vitest";

import { createSingleFlight } from "@/lib/single-flight";

describe("createSingleFlight", () => {
  it("duas chamadas no mesmo tick executam a ação uma vez", async () => {
    const run = createSingleFlight();
    const action = vi.fn(async () => "ok");
    const [a, b] = await Promise.all([run(action), run(action)]);
    expect(action).toHaveBeenCalledTimes(1);
    expect([a, b]).toEqual(["ok", undefined]);
  });

  it("libera depois de terminar", async () => {
    const run = createSingleFlight();
    const action = vi.fn(async () => 1);
    await run(action);
    await run(action);
    expect(action).toHaveBeenCalledTimes(2);
  });

  it("libera também quando a ação lança", async () => {
    const run = createSingleFlight();
    await expect(run(async () => Promise.reject(new Error("x")))).rejects.toThrow("x");
    expect(await run(async () => 2)).toBe(2);
  });
});
