import type { Metadata } from "next";

import { OwnProfile } from "@/components/caregiver/own-profile";

export const metadata: Metadata = {
  title: "Il mio profilo — prontoBadante",
  description: "Controlla e aggiorna il tuo profilo e la tua disponibilità.",
  robots: { index: false },
};

export default function Page() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col px-4 py-4 sm:px-6 sm:py-6">
      <OwnProfile />
    </main>
  );
}
