import type { Metadata } from "next";

import { NewPasswordForm } from "./new-password-form";

export const metadata: Metadata = {
  title: "Nuova password | prontoBadante",
  robots: { index: false },
};

export default function Page() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col items-center justify-center px-6 py-12">
      <NewPasswordForm />
    </main>
  );
}
