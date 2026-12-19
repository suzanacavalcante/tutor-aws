import type { Metadata } from "next";

import { LoginApp } from "@/components/LoginApp";

export const metadata: Metadata = { title: "Entrar | Tutor AWS" };

export default function LoginPage() {
  return (
    <main className="page">
      <LoginApp />
    </main>
  );
}
