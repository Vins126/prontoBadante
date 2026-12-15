import type { Metadata } from "next";
import { Suspense } from "react";

import { Toaster } from "@/components/ui/sonner";

import { LoginForm } from "./login-form";

export const metadata: Metadata = {
  title: "Accesso operatori | prontoBadante",
  description: "Accedi all'area riservata a operatori e amministratori prontoBadante.",
};

export default function LoginPage() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col items-center justify-center px-6 py-12">
      <Suspense fallback={<p className="text-base text-muted-foreground">Caricamento...</p>}>
        <LoginForm />
      </Suspense>
      <Toaster />
    </main>
  );
}
