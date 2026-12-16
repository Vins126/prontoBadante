import type { Metadata } from "next";

import { CaregiverApplicationForm } from "@/components/caregiver/caregiver-application-form";

export const metadata: Metadata = {
  title: "Candidatura badante — prontoBadante",
  description: "Iscriviti come badante, indica le tue competenze e quando sei disponibile.",
};

export default function Page() {
  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-10 sm:px-6 sm:py-14">
      <CaregiverApplicationForm />
    </main>
  );
}
