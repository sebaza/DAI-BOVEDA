"use client";

import Link from "next/link";

import { BovedaCabecera } from "./BovedaCabecera";
import { useCifras } from "./BovedaCifras";
import { BovedaEmblema } from "./BovedaEmblema";
import { ModuloIcono } from "./ModuloIcono";
import type { Cifra } from "../lib/recibidorCifras";
import { CATALOGO } from "../lib/recibidorModulos";
import { etiquetaRol } from "../lib/roles";
import type { AuthUser, ModuloAcceso } from "../lib/session";

/** Figure block with a reserved height, so loading and empty states do not move the card. */
function BloqueCifra({ cifra }: { cifra: Cifra | null | undefined }) {
  return (
    <div className="mt-3 sm:min-h-[7.5rem]">
      {cifra === undefined ? (
        <div aria-hidden="true" className="space-y-2">
          <div className="portal-esqueleto h-4 w-2/3 rounded" />
          <div className="portal-esqueleto h-9 w-1/3 rounded" />
          <div className="portal-esqueleto h-4 w-5/6 rounded" />
          <div className="portal-esqueleto h-4 w-1/2 rounded" />
        </div>
      ) : cifra ? (
        <>
          {cifra.titulo ? <p className="text-xs text-[var(--portal-muted)]">{cifra.titulo}</p> : null}
          {cifra.valor ? <p className="text-3xl font-semibold leading-10 tabular-nums text-[var(--portal-fg)]">{cifra.valor}</p> : null}
          {cifra.contexto ? <p className="text-sm text-[var(--portal-fg)]">{cifra.contexto}</p> : null}
          {cifra.fecha ? <p className="mt-1 text-xs text-[var(--portal-muted)]">{cifra.fecha}</p> : null}
        </>
      ) : null}
    </div>
  );
}

function Tarjeta({ modulo, mostrarRol, cifra }: { modulo: ModuloAcceso; mostrarRol: boolean; cifra: Cifra | null | undefined }) {
  const info = CATALOGO[modulo.id];
  const contenido = (
    <>
      <div className="flex items-center gap-3">
        <ModuloIcono id={modulo.id} className="shrink-0 text-[var(--accent)]" />
        <h2 className="portal-title min-w-0 text-lg font-bold text-[var(--portal-fg)]">{modulo.nombre}</h2>
      </div>
      <p className="mt-2 text-sm text-[var(--portal-muted)]">{info?.descripcion ?? "Módulo de la Bóveda DAI"}</p>
      <BloqueCifra cifra={cifra} />
      <div className="mt-auto flex min-h-9 flex-wrap items-center justify-between gap-3 pt-3">
        {mostrarRol ? <span className="portal-pill bg-[var(--boveda-fondo)]">{etiquetaRol(modulo.rol)}</span> : null}
        {info ? <span className="boveda-cta ml-auto">Entrar →</span> : null}
      </div>
    </>
  );
  const clase = "boveda-madera boveda-baul flex h-full w-full flex-col p-4 sm:p-5";
  if (!info) return <div className={`${clase} opacity-70`}>{contenido}</div>;
  return (
    <Link href={info.ruta} className={clase}>
      {contenido}
    </Link>
  );
}

interface RecibidorProps {
  /** Sesión de Google (modo local). Sin ella (modo Pages) se usan `modulos` y no se muestran roles. */
  usuario?: AuthUser;
  modulos?: ModuloAcceso[];
  onCerrarSesion: () => void;
}

export function Recibidor({ usuario, modulos: modulosSinSesion = [], onCerrarSesion }: RecibidorProps) {
  const modulos = usuario ? usuario.modulos : modulosSinSesion;
  const cifraDe = useCifras(modulos.map((m) => m.id));
  // Never the email: it wraps badly on a phone and the header already shows it.
  const saludo = usuario?.name && !usuario.name.includes("@") ? `Le damos la bienvenida, ${usuario.name}` : "Le damos la bienvenida";
  return (
    <div className="flex min-h-screen flex-col">
      <BovedaCabecera usuario={usuario} onCerrarSesion={onCerrarSesion} />
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-5 md:px-6 md:py-8">
        <div className="flex items-center gap-3">
          <BovedaEmblema size={40} />
          <div className="min-w-0">
            <h1 className="portal-title break-words text-xl font-bold text-[var(--portal-fg)] sm:text-2xl">{saludo}</h1>
            <p className="text-sm text-[var(--portal-muted)]">Información reservada a la dirección universitaria.</p>
          </div>
        </div>
        {usuario?.is_admin ? <p className="portal-pill mt-3">Acceso de administración</p> : null}

        {modulos.length === 0 ? (
          <div className="boveda-madera boveda-baul mx-auto mt-6 max-w-lg text-center">
            <div className="boveda-baul-interno">
              <h2 className="portal-title text-lg font-bold text-[var(--portal-fg)]">Aún no tiene módulos asignados</h2>
              <p className="mt-2 text-sm text-[var(--portal-muted)]">
                Su cuenta ya está activa, pero ningún módulo está habilitado para usted. Pida acceso al equipo de la
                Dirección de Análisis Institucional (DAI) y vuelva a ingresar.
              </p>
            </div>
          </div>
        ) : (
          <div className="mt-5 grid gap-4 sm:grid-cols-2 md:mt-8 lg:grid-cols-3">
            {modulos.map((m) => (
              <Tarjeta key={m.id} modulo={m} mostrarRol={usuario ? !usuario.is_admin : false} cifra={cifraDe(m.id)} />
            ))}
          </div>
        )}
      </main>
      <footer className="px-4 py-6 text-center text-xs text-[var(--portal-subtle)]">
        Dirección de Análisis Institucional · Universidad Católica del Norte
      </footer>
    </div>
  );
}
