import { connection } from "next/server";

import { ChatApp } from "@/components/ChatApp";

// o nonce da CSP é por requisição: a página precisa ser renderizada a cada pedido
export default async function Home() {
  await connection();
  return <ChatApp />;
}
