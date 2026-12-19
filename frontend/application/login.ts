// Casos de uso da tela de entrada. Sem React nem DOM: dependências injetadas.

import type { ChatClientResult, UserCheck } from "@/lib/client-results";
import { buildSignupMessage, parseSignupForm, type SignupErrors, type SignupForm } from "@/lib/signup";
import type { ChatRequest } from "@/lib/types";
import { parseUserId } from "@/lib/validation";

export type EnterOutcome =
  | { kind: "entered"; userId: string }
  | { kind: "invalid"; message: string }
  | { kind: "not_found" }
  | { kind: "failed"; message: string };

export async function enterWithCode(
  code: string,
  deps: {
    check: (userId: string) => Promise<UserCheck>;
    saveUserId: (userId: string) => void;
    /** O nome de quem entra por código é desconhecido: o de outro aluno não pode ficar. */
    clearName: () => void;
  },
): Promise<EnterOutcome> {
  const parsed = parseUserId(code);
  if (!parsed.ok) return { kind: "invalid", message: "Digite o código que você anotou (sem / nem \\)." };
  const result = await deps.check(parsed.value);
  if (result.kind === "not_found") return { kind: "not_found" };
  if (result.kind === "failed") return { kind: "failed", message: result.message };
  deps.saveUserId(parsed.value);
  deps.clearName();
  return { kind: "entered", userId: parsed.value };
}

export type RegisterOutcome =
  | { kind: "registered"; userId: string }
  | { kind: "invalid"; errors: SignupErrors }
  /** O tutor respondeu, mas não criou o cadastro (ex.: pediu algum dado); `reply` é texto não confiável. */
  | { kind: "incomplete"; reply: string }
  | { kind: "failed"; message: string };

export async function registerStudent(
  form: SignupForm,
  deps: {
    send: (request: ChatRequest) => Promise<ChatClientResult>;
    saveUserId: (userId: string) => void;
    saveName: (name: string) => void;
  },
): Promise<RegisterOutcome> {
  const parsed = parseSignupForm(form);
  if (!parsed.ok) return { kind: "invalid", errors: parsed.errors };

  // sem `user_id` nem `thread_id`: é o modo cadastro (D-01)
  const result = await deps.send({ message: buildSignupMessage(parsed.value) });
  if (!result.ok) return { kind: "failed", message: result.message };

  const created = parseUserId(result.data.user_id);
  if (!created.ok) return { kind: "incomplete", reply: result.data.reply };
  deps.saveUserId(created.value);
  deps.saveName(parsed.value.name);
  return { kind: "registered", userId: created.value };
}
