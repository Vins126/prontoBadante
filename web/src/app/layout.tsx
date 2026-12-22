import type { Metadata } from "next";
import { Atkinson_Hyperlegible_Next } from "next/font/google";
import { DemoBanner } from "@/components/demo-banner";
import "./globals.css";

// Atkinson Hyperlegible Next: open font designed for low-vision readers (elderly users).
// Variable, so medium and semibold headings get their real weight; latin-ext covers names like "Vicenția".
const font = Atkinson_Hyperlegible_Next({
  variable: "--font-sans-app",
  subsets: ["latin", "latin-ext"],
});

export const metadata: Metadata = {
  title: "prontoBadante",
  description: "Trova la badante giusta, con l'aiuto di un operatore.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="it" className={`${font.variable} h-full antialiased`}>
      <body className="min-h-full flex flex-col">
        {process.env.NEXT_PUBLIC_DEMO && <DemoBanner />}
        {children}
      </body>
    </html>
  );
}
