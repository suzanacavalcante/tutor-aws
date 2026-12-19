// Tela de entrada, sem estado próprio: tudo chega por props (testável sem navegador).
// Textos do aluno e a resposta do tutor entram só como filhos de React (escapados).

import type { FormEvent } from "react";

import { LEVELS, MAX_GOAL_CHARS, MAX_NAME_CHARS, type SignupErrors, type SignupForm } from "@/lib/signup";

export type LoginMode = "signup" | "code";

export interface LoginViewProps {
  mode: LoginMode;
  ready: boolean;
  pending: boolean;
  code: string;
  codeError: string | null;
  form: SignupForm;
  errors: SignupErrors;
  /** Erro geral do envio (rede, tutor fora do ar...). */
  formError: string | null;
  /** Resposta do tutor quando ele não concluiu o cadastro (texto não confiável). */
  tutorReply: string | null;
  onModeChange: (mode: LoginMode) => void;
  onCodeChange: (value: string) => void;
  onFormChange: (field: keyof SignupForm, value: string) => void;
  onEnter: () => void;
  onRegister: () => void;
}

export function LoginView(props: LoginViewProps) {
  const { mode, pending, ready } = props;
  const signup = mode === "signup";

  return (
    <div className="login">
      <h1>Tutor AWS</h1>
      <p className="hint">Prepare-se para o exame AWS Certified Cloud Practitioner (CLF-C02).</p>

      <div className="mode" role="group" aria-label="Como você quer entrar">
        <button
          type="button"
          className={signup ? "tab tab-on" : "tab"}
          aria-pressed={signup}
          disabled={pending}
          onClick={() => props.onModeChange("signup")}
        >
          Primeiro acesso
        </button>
        <button
          type="button"
          className={signup ? "tab" : "tab tab-on"}
          aria-pressed={!signup}
          disabled={pending}
          onClick={() => props.onModeChange("code")}
        >
          Já tenho código
        </button>
      </div>

      {signup ? <SignupForm {...props} /> : <CodeForm {...props} />}

      {!ready && <p className="hint">Carregando...</p>}
    </div>
  );
}

function submitWith(action: () => void) {
  return (event: FormEvent) => {
    event.preventDefault();
    action();
  };
}

function Problem({ id, text }: { id: string; text: string | null | undefined }) {
  return text ? (
    <p id={id} className="field-error">
      {text}
    </p>
  ) : null;
}

function CodeForm(props: LoginViewProps) {
  const { pending, ready, code, codeError } = props;
  return (
    <form className="login-form" noValidate onSubmit={submitWith(props.onEnter)} aria-label="Entrar com código">
      <div className="field">
        <label htmlFor="code">Seu código de aluno</label>
        <input
          id="code"
          name="code"
          type="text"
          autoComplete="username"
          autoCapitalize="off"
          spellCheck={false}
          maxLength={128}
          value={code}
          disabled={!ready}
          readOnly={pending}
          aria-invalid={codeError ? true : undefined}
          aria-describedby={codeError ? "code-hint code-error" : "code-hint"}
          onChange={(event) => props.onCodeChange(event.target.value)}
        />
        <p id="code-hint" className="hint">
          É o código que o tutor mostrou no seu primeiro acesso. Não há senha.
        </p>
        <Problem id="code-error" text={codeError} />
      </div>
      <Status {...props} />
      <button type="submit" disabled={!ready || pending}>
        {pending ? "Entrando..." : "Entrar"}
      </button>
    </form>
  );
}

function SignupForm(props: LoginViewProps) {
  const { pending, ready, form, errors } = props;
  const text = (field: keyof SignupForm, event: { target: { value: string } }) =>
    props.onFormChange(field, event.target.value);

  return (
    <form className="login-form" noValidate onSubmit={submitWith(props.onRegister)} aria-label="Primeiro acesso">
      <div className="field">
        <label htmlFor="su-name">Nome</label>
        <input
          id="su-name"
          name="name"
          type="text"
          autoComplete="name"
          maxLength={MAX_NAME_CHARS}
          required
          value={form.name}
          disabled={!ready}
          readOnly={pending}
          aria-invalid={errors.name ? true : undefined}
          aria-describedby={errors.name ? "su-name-error" : undefined}
          onChange={(event) => text("name", event)}
        />
        <Problem id="su-name-error" text={errors.name} />
      </div>

      <div className="field">
        <label htmlFor="su-level">Nível</label>
        <select
          id="su-level"
          name="level"
          required
          value={form.level}
          disabled={!ready || pending}
          aria-invalid={errors.level ? true : undefined}
          aria-describedby={errors.level ? "su-level-error" : undefined}
          onChange={(event) => text("level", event)}
        >
          <option value="">Escolha...</option>
          {LEVELS.map((level) => (
            <option key={level.value} value={level.value}>
              {level.label}
            </option>
          ))}
        </select>
        <Problem id="su-level-error" text={errors.level} />
      </div>

      <div className="field">
        <label htmlFor="su-date">Data da prova (opcional)</label>
        <input
          id="su-date"
          name="exam_date"
          type="date"
          value={form.examDate}
          disabled={!ready}
          readOnly={pending}
          aria-invalid={errors.examDate ? true : undefined}
          aria-describedby={errors.examDate ? "su-date-hint su-date-error" : "su-date-hint"}
          onChange={(event) => text("examDate", event)}
        />
        <p id="su-date-hint" className="hint">
          Formato AAAA-MM-DD, se o seu navegador pedir para digitar.
        </p>
        <Problem id="su-date-error" text={errors.examDate} />
      </div>

      <div className="field">
        <label htmlFor="su-goal">Objetivo ou domínios em que você é fraco (opcional)</label>
        <textarea
          id="su-goal"
          name="goal"
          rows={3}
          maxLength={MAX_GOAL_CHARS}
          value={form.goal}
          disabled={!ready}
          readOnly={pending}
          aria-invalid={errors.goal ? true : undefined}
          aria-describedby={errors.goal ? "su-goal-hint su-goal-error" : "su-goal-hint"}
          onChange={(event) => text("goal", event)}
        />
        <p id="su-goal-hint" className="hint">
          Só ajuda o tutor a planejar: não fica guardado no seu cadastro. Até {MAX_GOAL_CHARS} caracteres.
        </p>
        <Problem id="su-goal-error" text={errors.goal} />
      </div>

      <p className="notice">
        Ao concluir, o tutor mostra o seu código de aluno. Anote: não há senha nem login, e um código perdido não se
        recupera.
      </p>
      <Status {...props} />
      <button type="submit" disabled={!ready || pending}>
        {pending ? "Cadastrando..." : "Cadastrar e entrar"}
      </button>
    </form>
  );
}

function Status({ pending, formError, tutorReply, mode }: LoginViewProps) {
  return (
    <div className="status-area">
      {pending && (
        <p className="typing" role="status">
          {mode === "signup" ? "O tutor está criando seu cadastro..." : "Conferindo o código..."}
        </p>
      )}
      {formError && (
        <p className="error" role="alert">
          {formError}
        </p>
      )}
      {tutorReply && (
        <div className="error" role="alert">
          <p>O cadastro ainda não foi concluído. O tutor respondeu:</p>
          <p className="text">{tutorReply}</p>
        </div>
      )}
    </div>
  );
}
