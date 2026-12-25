import type { Metadata } from "next";
import { connection } from "next/server";

import { LoginApp } from "@/components/LoginApp";

export const metadata: Metadata = { title: "Entrar | Tutor AWS" };

// o nonce da CSP é por requisição: a página precisa ser renderizada a cada pedido
export default async function LoginPage() {
  await connection();
  return (
    <main className="page">
      <LoginApp />
    </main>
  );
}
