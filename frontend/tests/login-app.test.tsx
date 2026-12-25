// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LoginApp } from "@/components/LoginApp";

import { installFetch, json, replace } from "./dom-helpers";
import { THREAD_ID } from "./helpers";

const router = { replace };
vi.mock("next/navigation", () => ({ useRouter: () => router }));

beforeEach(() => {
  localStorage.clear();
  replace.mockClear();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const created = (user_id?: string) => ({ thread_id: THREAD_ID, reply: "Cadastro feito!", tools_used: ["create_user"], ...(user_id && { user_id }) });

async function fillSignup(name = "Ana Souza") {
  await screen.findByLabelText("Nome");
  fireEvent.change(screen.getByLabelText("Nome"), { target: { value: name } });
  fireEvent.change(screen.getByLabelText("Nível"), { target: { value: "iniciante" } });
}

describe("LoginApp: quem já tem código", () => {
  it("com código guardado vai direto ao chat", async () => {
    localStorage.setItem("tutor-aws:user_id", "ana-1");
    installFetch({});
    render(<LoginApp />);
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/"));
  });

  it("código existente: grava, limpa o nome do aluno anterior e entra", async () => {
    localStorage.setItem("tutor-aws:user_name", "Outra Pessoa");
    const net = installFetch({ progress: () => json(200, {}) });
    // o cliente confere só o status; o corpo não é lido nesse caminho
    render(<LoginApp />);
    fireEvent.click(await screen.findByRole("button", { name: "Já tenho código" }));
    fireEvent.change(screen.getByLabelText("Seu código de aluno"), { target: { value: "ana-1" } });
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/"));
    expect(localStorage.getItem("tutor-aws:user_id")).toBe("ana-1");
    expect(localStorage.getItem("tutor-aws:user_name")).toBeNull();
    expect(net.progressCalls()[0]?.url).toBe("/api/progress?user_id=ana-1");
  });

  it("dois envios do código no mesmo instante conferem uma vez só", async () => {
    let release: (r: Response) => void = () => {};
    const net = installFetch({ progress: () => new Promise<Response>((resolve) => (release = resolve)) });
    render(<LoginApp />);
    fireEvent.click(await screen.findByRole("button", { name: "Já tenho código" }));
    fireEvent.change(screen.getByLabelText("Seu código de aluno"), { target: { value: "ana-1" } });
    const form = screen.getByRole("form", { name: "Entrar com código" });
    act(() => {
      fireEvent.submit(form);
      fireEvent.submit(form);
    });
    expect(net.progressCalls()).toHaveLength(1);
    await act(async () => release(json(200, {})));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/"));
  });

  it("código inexistente mostra o erro, não grava e não sai da tela", async () => {
    installFetch({ progress: () => json(404, { detail: "Aluno não encontrado." }) });
    render(<LoginApp />);
    fireEvent.click(await screen.findByRole("button", { name: "Já tenho código" }));
    fireEvent.change(screen.getByLabelText("Seu código de aluno"), { target: { value: "fantasma" } });
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect((await screen.findByText(/Não encontramos esse código/)).textContent).toBeTruthy();
    expect(localStorage.getItem("tutor-aws:user_id")).toBeNull();
    expect(replace).not.toHaveBeenCalled();
  });

  it("429 do proxy aparece como erro e não grava", async () => {
    installFetch({ progress: () => json(429, { detail: "Muitas requisições. Aguarde 30 s e tente de novo." }) });
    render(<LoginApp />);
    fireEvent.click(await screen.findByRole("button", { name: "Já tenho código" }));
    fireEvent.change(screen.getByLabelText("Seu código de aluno"), { target: { value: "x" } });
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect((await screen.findAllByText(/Muitas requisições/))[0]).toBeTruthy();
    expect(localStorage.getItem("tutor-aws:user_id")).toBeNull();
  });
});

describe("LoginApp: primeiro acesso", () => {
  it("formulário vazio lista os erros e põe o foco no nome", async () => {
    const net = installFetch({});
    render(<LoginApp />);
    await screen.findByLabelText("Nome");
    fireEvent.click(screen.getByRole("button", { name: "Cadastrar e entrar" }));
    expect(await screen.findByText("Informe seu nome.")).toBeTruthy();
    expect(screen.getByText("Escolha seu nível.")).toBeTruthy();
    expect(document.activeElement?.id).toBe("su-name");
    expect(net.chatCalls()).toHaveLength(0);
  });

  it("cadastro ok: POST sem user_id, grava código e nome e entra no chat", async () => {
    const net = installFetch({ chat: () => json(200, created("ana-7")) });
    render(<LoginApp />);
    await fillSignup();
    fireEvent.click(screen.getByRole("button", { name: "Cadastrar e entrar" }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/"));
    const body = JSON.parse(String(net.chatCalls()[0]?.init?.body));
    expect(body.user_id).toBeUndefined();
    expect(body.thread_id).toBeUndefined();
    expect(body.message).toContain("nome: Ana Souza");
    expect(localStorage.getItem("tutor-aws:user_id")).toBe("ana-7");
    expect(localStorage.getItem("tutor-aws:user_name")).toBe("Ana Souza");
  });

  it("dois envios no mesmo instante cadastram uma vez só", async () => {
    let release: (r: Response) => void = () => {};
    const net = installFetch({ chat: () => new Promise<Response>((resolve) => (release = resolve)) });
    render(<LoginApp />);
    await fillSignup();
    const form = screen.getByRole("form", { name: "Primeiro acesso" });
    act(() => {
      fireEvent.submit(form);
      fireEvent.submit(form);
    });
    expect(net.chatCalls()).toHaveLength(1);
    await act(async () => release(json(200, created("ana-7"))));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/"));
    expect(net.chatCalls()).toHaveLength(1);
  });

  it("tutor que não conclui o cadastro: mostra a resposta como texto e não grava nada", async () => {
    installFetch({ chat: () => json(200, created()) });
    render(<LoginApp />);
    await fillSignup();
    fireEvent.click(screen.getByRole("button", { name: "Cadastrar e entrar" }));
    expect(await screen.findByText("Cadastro feito!")).toBeTruthy();
    expect(localStorage.getItem("tutor-aws:user_id")).toBeNull();
    expect(localStorage.getItem("tutor-aws:user_name")).toBeNull();
    expect(replace).not.toHaveBeenCalled();
  });

  it("agent-api fora do ar: erro claro, nada gravado", async () => {
    installFetch({ chat: () => json(503, { detail: "O tutor está indisponível." }) });
    render(<LoginApp />);
    await fillSignup();
    fireEvent.click(screen.getByRole("button", { name: "Cadastrar e entrar" }));
    expect((await screen.findAllByText("O tutor está indisponível."))[0]).toBeTruthy();
    expect(localStorage.getItem("tutor-aws:user_id")).toBeNull();
  });
});
