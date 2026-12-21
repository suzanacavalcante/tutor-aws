// Resultados das chamadas do navegador. Tipos puros: `application` depende deles, não de `infrastructure`.

import type { ChatResponse, Progress } from "./types";

export type ChatClientResult = { ok: true; data: ChatResponse } | { ok: false; message: string };

export type UserCheck = { kind: "found" } | { kind: "not_found" } | { kind: "failed"; message: string };

export type ProgressClientResult = { ok: true; progress: Progress } | { ok: false; message: string };
