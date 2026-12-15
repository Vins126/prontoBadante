import Link from "next/link";

const areas = [
  {
    href: "/richiesta",
    title: "Cerco una badante",
    text: "Rispondi a poche domande, una alla volta. Ti richiamiamo noi.",
  },
  {
    href: "/candidatura",
    title: "Sono una badante",
    text: "Iscriviti, indica le tue competenze e quando sei disponibile.",
  },
];

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-10 px-6 py-16">
      <header className="flex flex-col gap-4">
        <h1 className="text-4xl font-bold text-brand">prontoBadante</h1>
        <p className="text-xl">
          Ti aiutiamo a trovare la persona giusta per assistere chi ami. Un operatore controlla ogni
          proposta prima di inviartela.
        </p>
      </header>
      <nav aria-label="Scegli cosa fare" className="grid gap-6 sm:grid-cols-2">
        {areas.map((a) => (
          <Link
            key={a.href}
            href={a.href}
            className="rounded-2xl border-2 border-brand p-6 hover:bg-brand/5"
          >
            <span className="block text-2xl font-bold">{a.title}</span>
            <span className="mt-2 block text-lg">{a.text}</span>
          </Link>
        ))}
      </nav>
      <footer className="mt-auto text-base">
        <Link href="/login" className="underline">
          Accesso operatori
        </Link>
      </footer>
    </main>
  );
}
