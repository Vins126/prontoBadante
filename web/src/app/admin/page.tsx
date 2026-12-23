import Link from "next/link";

import { Dashboard } from "@/components/admin/dashboard";
import { LlmCalls } from "@/components/admin/llm-calls";
import { WeightsEditor } from "@/components/admin/weights-editor";

export default function Page() {
  return (
    <main className="mx-auto w-full max-w-6xl space-y-9 px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold tracking-tight">Amministrazione</h1>
        <nav
          aria-label="Sezioni"
          className="flex flex-wrap gap-x-5 gap-y-2 text-sm font-bold text-brand underline underline-offset-4"
        >
          <a href="#pesi">Pesi dei criteri</a>
          <a href="#chiamate">Chiamate all&apos;AI</a>
          <Link href="/admin/utenti">Account</Link>
          <Link href="/admin/accessi">Registro degli accessi</Link>
        </nav>
      </div>
      <Dashboard />
      <section id="pesi" className="scroll-mt-24 space-y-4">
        <h2 className="text-xl font-bold">Pesi dei criteri</h2>
        <WeightsEditor />
      </section>
      <section id="chiamate" className="scroll-mt-24 space-y-4">
        <h2 className="text-xl font-bold">Chiamate all&apos;AI</h2>
        <LlmCalls />
      </section>
    </main>
  );
}
