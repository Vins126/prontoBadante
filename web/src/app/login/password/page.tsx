import type { Metadata } from "next";

import { RequestResetForm } from "./request-reset-form";

export const metadata: Metadata = {
  title: "Password dimenticata | prontoBadante",
  robots: { index: false },
};

export default function Page() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col items-center justify-center px-6 py-12">
      <RequestResetForm />
    </main>
  );
}
