import { Dashboard } from "@/components/admin/dashboard";
import { LlmCalls } from "@/components/admin/llm-calls";
import { WeightsEditor } from "@/components/admin/weights-editor";

export default function Page() {
  return (
    <main className="mx-auto w-full max-w-6xl space-y-9 px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl font-bold tracking-tight">Amministrazione</h1>
        <nav
          aria-label="Sezioni"
          className="flex gap-5 text-sm font-bold text-brand underline underline-offset-4"
        >
          <a href="#pesi">Pesi dei criteri</a>
          <a href="#chiamate">Chiamate LLM</a>
        </nav>
      </div>
      <Dashboard />
      <section id="pesi" className="scroll-mt-24 space-y-4">
        <h2 className="text-2xl font-bold">Pesi dei criteri</h2>
        <WeightsEditor />
      </section>
      <section id="chiamate" className="scroll-mt-24 space-y-4">
        <h2 className="text-2xl font-bold">Chiamate LLM</h2>
        <LlmCalls />
      </section>
    </main>
  );
}
