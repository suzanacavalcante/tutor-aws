"use client";

// Contêiner da tela de entrada: liga os casos de uso (`application/login`) ao navegador.

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import { enterWithCode, registerStudent } from "@/application/login";
import { sendChat } from "@/infrastructure/chat-client";
import { checkUser } from "@/infrastructure/user-check";
import { browserUserStorage } from "@/infrastructure/user-storage";
import { createSingleFlight } from "@/lib/single-flight";
import type { SignupErrors, SignupForm } from "@/lib/signup";

import { LoginView, type LoginMode } from "./LoginView";

const subscribeNever = () => () => {};
const EMPTY_FORM: SignupForm = { name: "", level: "", examDate: "", goal: "" };
const FIELD_IDS: Record<keyof SignupForm, string> = {
  name: "su-name",
  level: "su-level",
  examDate: "su-date",
  goal: "su-goal",
};

export function LoginApp() {
  const router = useRouter();
  const ready = useSyncExternalStore(subscribeNever, () => true, () => false);
  // trava síncrona: o `pending` do estado só muda no próximo render e deixaria passar dois envios no mesmo tick
  const flight = useRef(createSingleFlight()).current;
  const [mode, setMode] = useState<LoginMode>("signup");
  const [pending, setPending] = useState(false);
  const [code, setCode] = useState("");
  const [codeError, setCodeError] = useState<string | null>(null);
  const [form, setForm] = useState<SignupForm>(EMPTY_FORM);
  const [errors, setErrors] = useState<SignupErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [tutorReply, setTutorReply] = useState<string | null>(null);

  // quem já tem código guardado vai direto ao chat; para trocar de aluno, "Sair" no chat
  useEffect(() => {
    if (ready && browserUserStorage.load() !== "") router.replace("/");
  }, [ready, router]);

  function clearMessages() {
    setCodeError(null);
    setErrors({});
    setFormError(null);
    setTutorReply(null);
  }

  function focusFirst(found: SignupErrors) {
    const first = (Object.keys(FIELD_IDS) as (keyof SignupForm)[]).find((field) => found[field]);
    if (first) document.getElementById(FIELD_IDS[first])?.focus();
  }

  const enter = () => flight(doEnter);
  const register = () => flight(doRegister);

  async function doEnter() {
    clearMessages();
    setPending(true);
    const outcome = await enterWithCode(code, {
      check: checkUser,
      saveUserId: browserUserStorage.save,
      clearName: () => browserUserStorage.saveName(""),
    });
    setPending(false);
    if (outcome.kind === "entered") return router.replace("/");
    setCodeError(
      outcome.kind === "not_found"
        ? "Não encontramos esse código. Confira o que você anotou ou faça o primeiro acesso."
        : outcome.kind === "invalid"
          ? outcome.message
          : null,
    );
    if (outcome.kind === "failed") setFormError(outcome.message);
    document.getElementById("code")?.focus();
  }

  async function doRegister() {
    clearMessages();
    setPending(true);
    const outcome = await registerStudent(form, {
      send: sendChat,
      saveUserId: browserUserStorage.save,
      saveName: browserUserStorage.saveName,
    });
    setPending(false);
    switch (outcome.kind) {
      case "registered":
        return router.replace("/");
      case "invalid":
        setErrors(outcome.errors);
        return focusFirst(outcome.errors);
      case "incomplete":
        return setTutorReply(outcome.reply);
      case "failed":
        return setFormError(outcome.message);
    }
  }

  return (
    <LoginView
      mode={mode}
      ready={ready}
      pending={pending}
      code={code}
      codeError={codeError}
      form={form}
      errors={errors}
      formError={formError}
      tutorReply={tutorReply}
      onModeChange={(next) => {
        clearMessages();
        setMode(next);
      }}
      onCodeChange={setCode}
      onFormChange={(field, value) => setForm((current) => ({ ...current, [field]: value }))}
      onEnter={() => void enter()}
      onRegister={() => void register()}
    />
  );
}
