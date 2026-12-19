import { describe, expect, it } from "vitest";

import { createUserStorage } from "@/infrastructure/user-storage";

function memory(initial: Record<string, string> = {}) {
  const data = new Map(Object.entries(initial));
  return {
    data,
    storage: {
      getItem: (k: string) => data.get(k) ?? null,
      setItem: (k: string, v: string) => void data.set(k, v),
      removeItem: (k: string) => void data.delete(k),
    },
  };
}

const broken = () => ({
  getItem: () => {
    throw new DOMException("denied", "SecurityError");
  },
  setItem: () => {
    throw new DOMException("quota", "QuotaExceededError");
  },
  removeItem: () => {
    throw new DOMException("denied", "SecurityError");
  },
});

describe("createUserStorage", () => {
  it("grava e lê o user_id", () => {
    const { storage } = memory();
    const store = createUserStorage(() => storage);
    store.save("ana-1");
    expect(store.load()).toBe("ana-1");
  });

  it("devolve vazio quando não há nada", () => {
    expect(createUserStorage(() => memory().storage).load()).toBe("");
  });

  it("ignora valor guardado que não é um user_id válido", () => {
    const { storage } = memory({ "tutor-aws:user_id": "a/b" });
    expect(createUserStorage(() => storage).load()).toBe("");
  });

  it("não grava user_id inválido", () => {
    const { storage, data } = memory();
    createUserStorage(() => storage).save("../x");
    expect(data.size).toBe(0);
  });

  it("save com vazio remove a chave", () => {
    const { storage, data } = memory({ "tutor-aws:user_id": "ana" });
    createUserStorage(() => storage).save("  ");
    expect(data.size).toBe(0);
  });

  it("tolera armazenamento que lança (modo privado, cota)", () => {
    const store = createUserStorage(() => broken());
    expect(store.load()).toBe("");
    expect(() => store.save("ana")).not.toThrow();
  });

  it("tolera acesso ao storage que lança (cookies bloqueados)", () => {
    const store = createUserStorage(() => {
      throw new DOMException("denied", "SecurityError");
    });
    expect(store.load()).toBe("");
    expect(() => store.save("ana")).not.toThrow();
  });

  it("tolera ausência de storage", () => {
    const store = createUserStorage(() => null);
    expect(store.load()).toBe("");
    expect(() => store.save("ana")).not.toThrow();
  });
});

describe("nome para exibição", () => {
  it("grava, lê e remove", () => {
    const { storage, data } = memory();
    const store = createUserStorage(() => storage);
    store.saveName("  Ana ");
    expect(store.loadName()).toBe("Ana");
    store.saveName("");
    expect(data.size).toBe(0);
  });

  it("valor adulterado (controle, longo demais) não é exibido", () => {
    expect(createUserStorage(() => memory({ "tutor-aws:user_name": "A\u0007" }).storage).loadName()).toBe("");
    expect(createUserStorage(() => memory({ "tutor-aws:user_name": "a".repeat(51) }).storage).loadName()).toBe("");
  });

  it("tolera storage que lança", () => {
    const store = createUserStorage(() => broken());
    expect(store.loadName()).toBe("");
    expect(() => store.saveName("Ana")).not.toThrow();
  });
});
