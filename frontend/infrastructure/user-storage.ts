// Guarda o `user_id` no navegador. `localStorage` pode lançar (modo privado, cookies bloqueados,
// cota cheia) ou nem existir: tudo aqui degrada para "sem persistência", nunca para exceção.

import { parseUserId } from "@/lib/validation";

const KEY = "tutor-aws:user_id";

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

export interface UserStorage {
  load(): string;
  save(userId: string): void;
  /** Nome só para exibir na tela; não é identificador e não é enviado a lugar nenhum. */
  loadName(): string;
  saveName(name: string): void;
}

const NAME_KEY = "tutor-aws:user_name";
const MAX_NAME_CHARS = 50;
const CONTROL = /\p{C}/u;

function cleanName(value: string): string {
  const name = value.trim();
  return name === "" || [...name].length > MAX_NAME_CHARS || CONTROL.test(name) ? "" : name;
}

/** `getStorage` é injetado: o acesso a `window.localStorage` em si pode lançar. */
export function createUserStorage(getStorage: () => StorageLike | null): UserStorage {
  return {
    load() {
      try {
        const stored = getStorage()?.getItem(KEY) ?? "";
        // o valor guardado é não confiável (outro script, versão antiga): revalida
        const parsed = parseUserId(stored);
        return parsed.ok ? parsed.value : "";
      } catch {
        return "";
      }
    },
    save(userId) {
      try {
        const storage = getStorage();
        if (!storage) return;
        const parsed = parseUserId(userId);
        if (parsed.ok) storage.setItem(KEY, parsed.value);
        else if (userId.trim() === "") storage.removeItem(KEY);
      } catch {
        // sem persistência: o aluno ainda usa o chat com o código digitado
      }
    },
    loadName() {
      try {
        // valor guardado é não confiável: revalida antes de exibir
        return cleanName(getStorage()?.getItem(NAME_KEY) ?? "");
      } catch {
        return "";
      }
    },
    saveName(name) {
      try {
        const storage = getStorage();
        if (!storage) return;
        const cleaned = cleanName(name);
        if (cleaned !== "") storage.setItem(NAME_KEY, cleaned);
        else storage.removeItem(NAME_KEY);
      } catch {
        // sem persistência: o nome só deixa de aparecer
      }
    },
  };
}

export const browserUserStorage: UserStorage = createUserStorage(() =>
  typeof window === "undefined" ? null : window.localStorage,
);
