/** On the public demo only (`NEXT_PUBLIC_DEMO`, read when the web is built). */
export function DemoBanner() {
  return (
    <aside
      aria-label="Avviso"
      className="border-b border-amber-700/40 bg-amber-50 px-4 py-1.5 text-center text-base text-amber-950"
    >
      <strong>Demo:</strong> dati inventati, cancellati ogni notte. Non scrivere dati veri.
    </aside>
  );
}
