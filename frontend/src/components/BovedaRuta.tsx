import Link from "next/link";

/** Breadcrumb back to the lobby; truncates instead of overflowing at 375px. */
export function BovedaRuta({ actual }: { actual: string }) {
  return (
    <nav data-no-imprimir aria-label="Ruta de navegación" className="mb-4 min-w-0">
      <ol className="flex min-w-0 items-center gap-2 text-sm">
        <li className="shrink-0">
          <Link href="/" className="rounded text-[var(--ucn-azul-claro)] underline-offset-4 hover:underline">
            Recibidor
          </Link>
        </li>
        <li aria-hidden="true" className="shrink-0 text-[var(--portal-subtle)]">›</li>
        <li className="min-w-0 truncate font-semibold text-[var(--portal-fg)]" aria-current="page">
          {actual}
        </li>
      </ol>
    </nav>
  );
}
