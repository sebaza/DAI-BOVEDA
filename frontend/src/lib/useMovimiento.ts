"use client";

// Único módulo que importa animejs: los componentes animan solo a través de este hook (lo exige una prueba estática).
// Envuelve createScope en un efecto con revert al desmontar y lee prefers-reduced-motion (con su cambio en vivo): con movimiento
// reducido cada ayudante deja el estado final al instante. Seguro en SSR: no toca window al importarse.
import { animate, createScope, type JSAnimation, type Scope } from "animejs";
import { useEffect, useLayoutEffect, useMemo, useRef, type RefObject } from "react";

import { DISTANCIA_MAX_PX, DURACION, anchoBarra, debeInterpolarBarra, deltasFlip, duracionPara, puedeReacomodar, retardoEscalonado, type Punto } from "./movimiento";

const CONSULTA_REDUCIDO = "(prefers-reduced-motion: reduce)";
/** Propiedades de caja que también se pliegan al expandir/colapsar, para que no quede un resto visible ni un salto al desmontar. */
const PROPS_CAJA = ["paddingTop", "paddingBottom", "marginTop", "marginBottom", "borderTopWidth", "borderBottomWidth"] as const;

const leerReducido = (): boolean => typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia(CONSULTA_REDUCIDO).matches;

export interface Movimiento<T extends HTMLElement = HTMLElement> {
  /** Ref del contenedor que acota el scope; opcional (sin él el scope usa el documento). */
  raiz: RefObject<T | null>;
  /** Valor actual de prefers-reduced-motion. */
  reducido: () => boolean;
  /** Destello de fondo: va de `color` al fondo actual del nodo y deja el estilo limpio. */
  destello: (el: HTMLElement | null, color?: string) => void;
  /** Sacudida horizontal corta (error). */
  sacudida: (el: HTMLElement | null) => void;
  /** Entrada: de 0 a su tamaño natural (alto + opacidad). `alFin` corre al terminar (o al instante con movimiento reducido). */
  expandir: (el: HTMLElement | null, alFin?: () => void) => void;
  /** Salida: de su tamaño a 0 y se queda en 0; el llamador desmonta en `alFin`. */
  colapsar: (el: HTMLElement | null, alFin?: () => void) => void;
  /** Barra: tween de `propiedad` desde `desdePct` hasta `hastaPct` (porcentajes 0-100). */
  barra: (el: HTMLElement | null, desdePct: number, hastaPct: number, propiedad?: "width" | "left") => void;
  /** Como `barra` pero con varias propiedades a la vez (p. ej. el rango esperado: `left` y `width`); cada una va de `[desde, hasta]` en %. */
  barras: (el: HTMLElement | null, tramos: Partial<Record<"width" | "left", readonly [number, number]>>) => void;
  /** Salida suave: baja la opacidad a 0 y se queda ahí; el llamador desmonta en `alFin` (o al instante con movimiento reducido). */
  desvanecer: (el: HTMLElement | null, alFin?: () => void) => void;
  /**
   * FLIP: tras un cambio de orden/filtro, mueve cada hijo `[data-flip="clave"]` de `contenedor` desde donde estaba hasta donde quedó.
   * Llamar en un useLayoutEffect después de cada cambio; la primera llamada solo registra posiciones. Los hijos no deben llevar
   * `transform` propio, y listas de más de MAX_REACOMODAR elementos cambian sin animar.
   */
  reacomodar: (contenedor: HTMLElement | null) => void;
  /** Entrada escalonada (opacidad + ≤6 px de translateY) de los elementos dados. */
  escalonar: (els: ArrayLike<HTMLElement> | null) => void;
}

export function useMovimiento<T extends HTMLElement = HTMLElement>(): Movimiento<T> {
  const raiz = useRef<T | null>(null);
  const scope = useRef<Scope | null>(null);
  const reducidoRef = useRef<boolean | null>(null);
  const activas = useRef(new WeakMap<Element, JSAnimation>());
  const posiciones = useRef(new WeakMap<Element, Map<string, Punto>>());

  useEffect(() => {
    scope.current = createScope(raiz.current ? { root: raiz.current } : {});
    const mq = window.matchMedia(CONSULTA_REDUCIDO);
    reducidoRef.current = mq.matches;
    const alCambiar = (ev: MediaQueryListEvent) => { reducidoRef.current = ev.matches; };
    mq.addEventListener("change", alCambiar);
    return () => {
      mq.removeEventListener("change", alCambiar);
      scope.current?.revert();
      scope.current = null;
    };
  }, []);

  return useMemo<Movimiento<T>>(() => {
    const reducido = () => reducidoRef.current ?? leerReducido();
    /** Cancela la animación en curso del nodo y quita los estilos en línea de tamaño que dejó, para medir el tamaño natural. */
    const detener = (el: HTMLElement): void => {
      activas.current.get(el)?.cancel();
      activas.current.delete(el);
      for (const p of ["height", "opacity", "overflow", ...PROPS_CAJA]) el.style[p as "height"] = "";
    };
    /** Crea la animación dentro del scope (para revertirla al desmontar) y cancela la anterior del mismo nodo. */
    const correr = (el: HTMLElement, parametros: Parameters<typeof animate>[1]): void => {
      activas.current.get(el)?.cancel();
      const crear = () => animate(el, parametros);
      activas.current.set(el, scope.current ? scope.current.execute(crear) : crear());
    };

    return {
      raiz,
      reducido,
      destello(el, color = "rgba(255, 255, 255, 0.12)") {
        if (!el || reducido()) return;
        const base = getComputedStyle(el).backgroundColor;
        correr(el, { backgroundColor: [color, base], duration: DURACION.MEDIO, ease: "outQuad", onComplete: () => { el.style.backgroundColor = ""; } });
      },
      sacudida(el) {
        if (!el || reducido()) return;
        const d = DISTANCIA_MAX_PX;
        correr(el, { translateX: [{ to: -d }, { to: d }, { to: -d / 2 }, { to: 0 }], duration: DURACION.MEDIO + 30, ease: "inOutQuad", onComplete: () => { el.style.transform = ""; } });
      },
      expandir(el, alFin) {
        if (!el) { alFin?.(); return; }
        detener(el);
        if (reducido()) { alFin?.(); return; }
        const estilo = getComputedStyle(el);
        const hasta: Record<string, string> = { height: `${el.offsetHeight}px` };
        for (const p of PROPS_CAJA) hasta[p] = estilo[p];
        const params: Record<string, unknown> = { opacity: [0, 1], duration: duracionPara(false, DURACION.MEDIO), ease: "outQuad" };
        for (const p of ["height", ...PROPS_CAJA]) params[p] = ["0px", hasta[p]];
        el.style.overflow = "hidden";
        correr(el, {
          ...params,
          onComplete: () => {
            for (const p of ["height", "opacity", "overflow", ...PROPS_CAJA]) el.style[p as "height"] = "";
            alFin?.();
          },
        } as Parameters<typeof animate>[1]);
      },
      colapsar(el, alFin) {
        if (!el) { alFin?.(); return; }
        detener(el);
        if (reducido()) { alFin?.(); return; }
        const estilo = getComputedStyle(el);
        const params: Record<string, unknown> = { opacity: [1, 0], duration: DURACION.MEDIO, ease: "inQuad" };
        params.height = [`${el.offsetHeight}px`, "0px"];
        for (const p of PROPS_CAJA) params[p] = [estilo[p], "0px"];
        el.style.overflow = "hidden";
        correr(el, { ...params, onComplete: () => alFin?.() } as Parameters<typeof animate>[1]);
      },
      barra(el, desdePct, hastaPct, propiedad = "width") {
        if (!el) return;
        const hasta = `${anchoBarra(hastaPct)}%`;
        if (reducido()) { el.style[propiedad] = hasta; return; }
        correr(el, { [propiedad]: [`${anchoBarra(desdePct)}%`, hasta], duration: DURACION.MEDIO, ease: "outQuad" });
      },
      barras(el, tramos) {
        if (!el) return;
        const params: Record<string, unknown> = { duration: DURACION.MEDIO, ease: "outQuad" };
        for (const [prop, par] of Object.entries(tramos)) {
          if (!par) continue;
          const hasta = `${anchoBarra(par[1])}%`;
          if (reducido()) el.style[prop as "width" | "left"] = hasta;
          else params[prop] = [`${anchoBarra(par[0])}%`, hasta];
        }
        if (!reducido()) correr(el, params as Parameters<typeof animate>[1]);
      },
      desvanecer(el, alFin) {
        if (!el) { alFin?.(); return; }
        if (reducido()) { el.style.opacity = "0"; alFin?.(); return; }
        const actual = Number.parseFloat(getComputedStyle(el).opacity);
        correr(el, { opacity: [Number.isFinite(actual) ? actual : 1, 0], duration: DURACION.CORTO, ease: "inQuad", onComplete: () => alFin?.() });
      },
      reacomodar(contenedor) {
        if (!contenedor) return;
        const hijos = Array.from(contenedor.querySelectorAll<HTMLElement>("[data-flip]"));
        // Un reacomodo en curso se corta antes de medir: la posición que importa es la final, sin el transform a medias.
        for (const el of hijos) {
          if (!activas.current.has(el)) continue;
          activas.current.get(el)?.cancel();
          activas.current.delete(el);
          el.style.transform = "";
        }
        const origen = contenedor.getBoundingClientRect();
        const ahora = new Map<string, Punto>();
        for (const el of hijos) {
          const r = el.getBoundingClientRect();
          ahora.set(el.dataset.flip ?? "", { x: r.left - origen.left, y: r.top - origen.top });
        }
        const antes = posiciones.current.get(contenedor);
        posiciones.current.set(contenedor, ahora);
        if (!antes || reducido() || !puedeReacomodar(hijos.length)) return;
        const deltas = deltasFlip(antes, ahora);
        for (const el of hijos) {
          const d = deltas.get(el.dataset.flip ?? "");
          if (!d) continue;
          correr(el, { translateX: [d.x, 0], translateY: [d.y, 0], duration: DURACION.MEDIO, ease: "outQuad", onComplete: () => { el.style.transform = ""; } });
        }
      },
      escalonar(els) {
        if (!els || reducido()) return;
        Array.from(els).forEach((el, i) => {
          const retardo = retardoEscalonado(i);
          if (retardo > 0) el.style.opacity = "0"; // durante el retardo no debe verse el estado final
          correr(el, {
            opacity: [0, 1], translateY: [DISTANCIA_MAX_PX, 0], delay: retardo, duration: DURACION.MEDIO, ease: "outQuad",
            onComplete: () => { el.style.opacity = ""; el.style.transform = ""; },
          });
        });
      },
    };
  }, []);
}

/**
 * Barra que crece desde su valor anterior: devuelve el ref del nodo y, cuando `width`/`left` (en %) cambian entre renders, los
 * interpola desde el valor previo. El primer render y los cambios imperceptibles no animan. El llamador sigue escribiendo el valor
 * final en el estilo; esto solo lo recorre.
 */
export function useBarraAnimada<T extends HTMLElement = HTMLElement>(valores: { width?: number | null; left?: number | null }): RefObject<T | null> {
  const mov = useMovimiento();
  const ref = useRef<T | null>(null);
  const previos = useRef<{ width?: number | null; left?: number | null }>({});
  const { width, left } = valores;
  useLayoutEffect(() => {
    const tramos: Partial<Record<"width" | "left", readonly [number, number]>> = {};
    for (const [prop, nuevo] of [["width", width], ["left", left]] as const) {
      const antes = previos.current[prop];
      previos.current[prop] = nuevo ?? null;
      if (nuevo != null && antes != null && debeInterpolarBarra(antes, nuevo)) tramos[prop] = [antes, nuevo];
    }
    if (ref.current && Object.keys(tramos).length > 0) mov.barras(ref.current, tramos);
  }, [width, left, mov]);
  return ref;
}
