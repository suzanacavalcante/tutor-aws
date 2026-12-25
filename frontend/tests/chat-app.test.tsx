// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ChatApp } from "@/components/ChatApp";

import { installFetch, json, progressBody, replace } from "./dom-helpers";

// o roteador do Next é estável entre renderizações; o mock também precisa ser
const router = { replace };
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const READY_REPLY = { thread_id: "3f2b8c1a-9d4e-4f6a-8b2c-1e5d7a9c0b34", reply: "Claro, vamos de S3.", tools_used: ["next_questions"] };

beforeEach(() => {
  localStorage.clear();
  replace.mockClear();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function signedIn() {
  localStorage.setItem("tutor-aws:user_id", "ana-1");
  localStorage.setItem("tutor-aws:user_name", "Ana");
}

describe("ChatApp: entrada e saída", () => {
  it("sem código guardado, manda para o login e não busca nada", async () => {
    const net = installFetch({});
    render(<ChatApp />);
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/login"));
    expect(net.calls).toHaveLength(0);
  });

  it("com código, mostra o nome e carrega o painel", async () => {
    signedIn();
    const net = installFetch({});
    render(<ChatApp />);
    expect(await screen.findByText("Olá, Ana!")).toBeTruthy();
    await screen.findByText("Questões respondidas");
    expect(net.progressCalls()[0]?.url).toBe("/api/progress?user_id=ana-1");
    expect(replace).not.toHaveBeenCalled();
  });

  it("Sair apaga código e nome do navegador e volta ao login", async () => {
    signedIn();
    installFetch({});
    render(<ChatApp />);
    await screen.findByText("Olá, Ana!");
    fireEvent.click(screen.getByRole("button", { name: "Sair" }));
    expect(localStorage.getItem("tutor-aws:user_id")).toBeNull();
    expect(localStorage.getItem("tutor-aws:user_name")).toBeNull();
    expect(replace).toHaveBeenCalledWith("/login");
  });

  it("falha no painel mostra o erro e 'Tentar de novo' busca outra vez", async () => {
    signedIn();
    let ok = false;
    const net = installFetch({ progress: () => (ok ? json(200, progressBody()) : json(503, { detail: "Painel fora do ar." })) });
    render(<ChatApp />);
    expect((await screen.findAllByText("Painel fora do ar."))[0]).toBeTruthy();
    ok = true;
    fireEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
    await screen.findByText("Questões respondidas");
    expect(net.progressCalls()).toHaveLength(2);
  });
});

describe("ChatApp: envio", () => {
  async function ready(routes: Parameters<typeof installFetch>[0] = {}) {
    signedIn();
    const net = installFetch(routes);
    render(<ChatApp />);
    await screen.findByText("Olá, Ana!");
    await screen.findByText("Questões respondidas");
    return net;
  }

  it("chip envia a mensagem pronta, esconde os chips e recarrega o progresso", async () => {
    const net = await ready({ chat: () => json(200, READY_REPLY) });
    const before = net.progressCalls().length;
    fireEvent.click(screen.getByRole("button", { name: "Me dê uma questão" }));
    await screen.findByText("Claro, vamos de S3.");
    const body = JSON.parse(String(net.chatCalls()[0]?.init?.body));
    expect(body).toEqual({ message: "Me dê uma questão para praticar.", user_id: "ana-1" });
    expect(screen.queryByRole("button", { name: "Me dê uma questão" })).toBeNull();
    await waitFor(() => expect(net.progressCalls().length).toBe(before + 1)); // refetch depois da resposta
  });

  it("segunda mensagem leva o thread_id da primeira", async () => {
    const net = await ready({ chat: () => json(200, READY_REPLY) });
    const box = screen.getByLabelText("Sua mensagem") as HTMLTextAreaElement;
    fireEvent.change(box, { target: { value: "oi" } });
    fireEvent.keyDown(box, { key: "Enter" });
    await screen.findByText("Claro, vamos de S3.");
    fireEvent.change(box, { target: { value: "e agora?" } });
    fireEvent.keyDown(box, { key: "Enter" });
    await waitFor(() => expect(net.chatCalls()).toHaveLength(2));
    expect(JSON.parse(String(net.chatCalls()[1]?.init?.body)).thread_id).toBe(READY_REPLY.thread_id);
    expect(box.value).toBe(""); // campo limpo depois de entregue
  });

  it("chip que falha devolve a mensagem pronta ao campo e mostra o erro", async () => {
    const net = await ready({ chat: () => json(503, { detail: "O tutor está fora do ar." }) });
    fireEvent.click(screen.getByRole("button", { name: "Explique um serviço" }));
    expect((await screen.findAllByText("O tutor está fora do ar."))[0]).toBeTruthy();
    expect((screen.getByLabelText("Sua mensagem") as HTMLTextAreaElement).value).toBe(
      "Explique um serviço da AWS que costuma cair na prova do CLF-C02.",
    );
    expect(screen.getByRole("alert").textContent).toContain("continua no campo");
    expect(screen.getByRole("button", { name: "Explique um serviço" })).toBeTruthy(); // chips voltam
    expect(net.chatCalls()).toHaveLength(1); // sem reenvio automático
  });

  it("mensagem digitada que falha continua no campo", async () => {
    await ready({ chat: () => json(504, { detail: "Demorou demais." }) });
    const box = screen.getByLabelText("Sua mensagem") as HTMLTextAreaElement;
    fireEvent.change(box, { target: { value: "minha pergunta" } });
    fireEvent.keyDown(box, { key: "Enter" });
    await screen.findAllByText("Demorou demais.");
    expect(box.value).toBe("minha pergunta");
  });

  it("dois envios no mesmo instante geram um único POST /api/chat", async () => {
    let release: (r: Response) => void = () => {};
    const net = await ready({ chat: () => new Promise<Response>((resolve) => (release = resolve)) });
    const box = screen.getByLabelText("Sua mensagem") as HTMLTextAreaElement;
    fireEvent.change(box, { target: { value: "oi" } });
    const form = box.closest("form")!;
    act(() => {
      fireEvent.submit(form);
      fireEvent.submit(form);
    });
    expect(net.chatCalls()).toHaveLength(1);
    await act(async () => release(json(200, READY_REPLY)));
    await screen.findByText("Claro, vamos de S3.");
    expect(net.chatCalls()).toHaveLength(1);
  });

  it("dois cliques em chips no mesmo instante geram um único POST", async () => {
    let release: (r: Response) => void = () => {};
    const net = await ready({ chat: () => new Promise<Response>((resolve) => (release = resolve)) });
    const chip = screen.getByRole("button", { name: "Me dê uma questão" });
    const other = screen.getByRole("button", { name: "O que estudar hoje?" });
    act(() => {
      fireEvent.click(chip);
      fireEvent.click(other);
    });
    expect(net.chatCalls()).toHaveLength(1);
    await act(async () => release(json(200, READY_REPLY)));
  });

  it("Shift+Enter não envia; Enter durante composição (IME) também não", async () => {
    const net = await ready();
    const box = screen.getByLabelText("Sua mensagem") as HTMLTextAreaElement;
    fireEvent.change(box, { target: { value: "oi" } });
    fireEvent.keyDown(box, { key: "Enter", shiftKey: true });
    fireEvent.keyDown(box, { key: "Enter", isComposing: true });
    expect(net.chatCalls()).toHaveLength(0);
  });

  it("Nova conversa descarta a resposta que chega depois", async () => {
    let release: (r: Response) => void = () => {};
    await ready({ chat: () => new Promise<Response>((resolve) => (release = resolve)) });
    fireEvent.click(screen.getByRole("button", { name: "Me dê uma questão" }));
    fireEvent.click(screen.getByRole("button", { name: "Nova conversa" }));
    await act(async () => release(json(200, READY_REPLY)));
    expect(screen.queryByText("Claro, vamos de S3.")).toBeNull();
    expect(screen.getByRole("button", { name: "Me dê uma questão" })).toBeTruthy(); // voltou ao início
  });

  it("busca atrasada do painel não sobrescreve a mais nova", async () => {
    const releases: ((r: Response) => void)[] = [];
    signedIn();
    const net = installFetch({
      chat: () => json(200, READY_REPLY),
      progress: () => new Promise<Response>((resolve) => releases.push(resolve)),
    });
    render(<ChatApp />);
    await screen.findByText("Olá, Ana!");
    await waitFor(() => expect(releases).toHaveLength(1)); // busca A (ao abrir), ainda pendente
    fireEvent.click(screen.getByRole("button", { name: "Me dê uma questão" }));
    await screen.findByText("Claro, vamos de S3.");
    await waitFor(() => expect(releases).toHaveLength(2)); // busca B (depois da resposta)
    await act(async () => releases[1]!(json(200, progressBody({ total_answered: 2 }))));
    await screen.findByText("2");
    await act(async () => releases[0]!(json(200, progressBody({ total_answered: 1 })))); // A chega por último
    expect(net.progressCalls()).toHaveLength(2);
    const totals = [...document.querySelectorAll(".stat")].find((el) => el.textContent?.includes("Questões respondidas"));
    expect(totals?.textContent).toContain("2");
    expect(totals?.textContent).not.toContain("1Prontidão");
    expect(totals?.querySelector("dd")?.textContent).toBe("2");
  });

  it("chip usado na aba Painel volta para a conversa", async () => {
    await ready({ chat: () => json(200, READY_REPLY) });
    const app = document.querySelector(".app")!;
    fireEvent.click(screen.getByRole("button", { name: "Painel" }));
    expect(app.getAttribute("data-view")).toBe("panel");
    fireEvent.click(screen.getByRole("button", { name: "Me dê uma questão" }));
    expect(app.getAttribute("data-view")).toBe("chat");
    await screen.findByText("Claro, vamos de S3.");
  });

  it("aba Painel e Conversa alternam o data-view", async () => {
    await ready();
    const app = document.querySelector(".app")!;
    fireEvent.click(screen.getByRole("button", { name: "Painel" }));
    expect(app.getAttribute("data-view")).toBe("panel");
    fireEvent.click(screen.getByRole("button", { name: "Conversa" }));
    expect(app.getAttribute("data-view")).toBe("chat");
  });
});
