"""Publishes the DAI Simulador public-route responses to the institutional warehouse (for the GitHub Pages site).

WHAT IT DOES
------------
Calls `GET /simulador/vacantes`, `GET /simulador/quantum/paquete` and `GET /simulador/quantum/asistente/contexto` of the Boveda app in process (TestClient, no server), against the
local database that holds the marts (`--origen`, READ ONLY; it is the same database DAI Neural reads), and stores each JSON body byte for
byte in `<esquema>.simulador_respuesta` with `(ruta, consulta) = (<route>, '')`. One row in `simulador_publicacion` records when, how many
and how big. Only aggregate responses leave the machine: the identity-key gate (`revisar_identidad`, shared with the Neural publisher)
aborts the whole publication, naming only the offending JSON paths, if a body carries an identity key. DAI Quantum is published only as
the JSON package of its engine inputs (`/simulador/quantum/paquete`, D137): the browser runs the same Python engine on it (Pyodide). Its
scenarios, audit and server-side execution are not published. The text assistant (D144) adds one document, `/simulador/quantum/asistente/contexto`
(instructions, answer schema and message header; no AI key is involved here): `wh-api` serves it and holds the
key. It is published in the same transaction as the package and both MUST carry the same `version_datos`: if they differ, nothing is published.

COSTS (D145)
------------
The direct teaching cost per program (salaried staff, hourly staff, other, and its research part; aggregates, no person) is published only with
`--con-costos`: whoever holds the shared PIN of the site can then read it. With the flag, the publication aborts if the local database has no cost
document; without it the site hides cost, margin and research. The output always says which of the two it is.

SMALL GROUPS
------------
The published copy holds no direct count of 1 to 9 people: `_agrupar_simulador` joins them with others («otros») before anything is checked or
written, and the publication aborts if one is left. It has no switch. This reduces the direct exposure of small groups; it is not a full
anonymisation: rates are published as they are and may allow estimates. The local database and the local site are untouched.

The access gate is overridden with a fixed user without personal data (`exportador@local`).

WRITING
-------
One transaction: DDL (`backend/sql/011_simulador_publicacion_warehouse.sql`), grant copy (the SELECT grants of
`<esquema>.percepcion_hecho_diario`; none if that table does not exist), DELETE of both tables, insert, publication row. Any
failure rolls everything back. Origin and destination must not be the same database.

URLs come from `--origen` / `--destino` or `SIMULADOR_DATABASE_URL` (else `NEURAL_DATABASE_URL`) / `SIMULADOR_WH_DATABASE_URL` and
are NEVER printed.

Exit code: 0 ok; 1 failure; 2 usage/configuration. `--dry-run` collects and checks, then stops (no `--destino` needed).

GUARDS
------
A real run refuses (exit 1, "Nothing was published.") when (a) the code is outdated: uncommitted changes in backend/app, backend/sql or
scripts, commits in origin/main touching them that this checkout lacks, `backend/app/services/simulador/quantum` (the engine the site
runs, built from main) differing from origin/main, or freshness cannot be verified; or (b) the data is incomplete: any body is
`{"disponible": false}`, the new package has an older `version_datos` than the published one, or a currently published route is missing
from the new set (checked inside the transaction before the DELETE). `--dry-run` reports the code problems as warnings.
`--permitir-codigo-distinto` downgrades (a) to warnings; `--permitir-datos-incompletos` skips (b).

Usage:
    backend\\.venv\\Scripts\\python.exe -I scripts/publicar_warehouse_simulador.py --con-costos --dry-run
    backend\\.venv\\Scripts\\python.exe -I scripts/publicar_warehouse_simulador.py --con-costos --destino <url>
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
BACKEND = RAIZ / "backend"
# `python -I` adds neither the script directory nor the cwd to sys.path.
for _p in (str(BACKEND), str(Path(__file__).resolve().parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from sqlalchemy import create_engine, text  # noqa: E402

from _agrupar_simulador import agrupar_paquete, conteos_chicos, vaciar_vacantes  # noqa: E402
from _guardas_publicacion import (  # noqa: E402
    problemas_reemplazo_simulador, respuestas_no_disponibles, revisar_codigo)
from _neural_publicacion import revisar_identidad  # noqa: E402
# Shared with the Neural publisher: same-database guard, schema-name rule and the ACL reference table.
from publicar_warehouse_neural import (  # noqa: E402
    _NOMBRE_ESQUEMA, TABLA_REFERENCIA, PublicacionError, _extremo, _misma_instancia)

VAR_ORIGEN = "SIMULADOR_DATABASE_URL"
RUTAS_CODIGO = ("backend/app", "backend/sql", "scripts")
MOTOR_QUANTUM = "backend/app/services/simulador/quantum"   # Pages runs the engine built from main
VAR_ORIGEN_ALTERNA = "NEURAL_DATABASE_URL"   # the simulator reads the Neural database
VAR_DESTINO = "SIMULADOR_WH_DATABASE_URL"
VERSION_EXPORTADOR = "2026-12-23"
RUTA_PAQUETE = "/simulador/quantum/paquete"
RUTA_ASISTENTE = "/simulador/quantum/asistente/contexto"
RUTA_VACANTES = "/simulador/vacantes"
RUTAS = (RUTA_VACANTES, RUTA_PAQUETE, RUTA_ASISTENTE)
DDL = BACKEND / "sql" / "011_simulador_publicacion_warehouse.sql"
TABLAS = ("simulador_respuesta", "simulador_publicacion")


# ---------------------------------------------------------------------------
# Collection
# ---------------------------------------------------------------------------
def recolectar(origen: str, salida=print, *, con_costos: bool = False) -> list[tuple[str, str, bytes]]:
    """GET of every published route, in process, against `origen` (READ ONLY). Returns (ruta, consulta, body bytes).
    With `con_costos` the package and the assistant document carry the costs; they are stored under the same routes.

    Any non-200 aborts naming the URL and the status."""
    from fastapi.testclient import TestClient

    from app.main import app
    from app.routers import simulador as router_simulador
    from app.schemas import AuthUser
    from app.services.neural.db import crear_engine, get_neural_conn

    usuario = AuthUser(email="exportador@local", name="exportador", auth_mode="session")
    engine = crear_engine(origen)

    def _conn():
        with engine.connect() as con:
            yield con

    app.dependency_overrides[router_simulador._usuario] = lambda: usuario
    app.dependency_overrides[get_neural_conn] = _conn
    try:
        cliente = TestClient(app)   # no lifespan: the routes need no startup work
        respuestas: list[tuple[str, str, bytes]] = []
        for ruta in RUTAS:
            r = cliente.get(ruta, params={"con_costos": "true"} if con_costos and ruta in (RUTA_PAQUETE, RUTA_ASISTENTE) else None)
            if r.status_code != 200:
                raise PublicacionError(f"{ruta} answered {r.status_code}: nothing was published.")
            respuestas.append((ruta, "", r.content))
        salida(f"Routes collected: {len(respuestas)}")
        hay_costos = any(ruta == RUTA_PAQUETE and json.loads(cuerpo).get("costos") is not None for ruta, _, cuerpo in respuestas)
        if con_costos and not hay_costos:
            raise PublicacionError("--con-costos was given but the local database has no cost document: nothing was published.")
        salida("Costs per program: " + ("INCLUDED (visible to whoever has the PIN)" if hay_costos else "not included"))
        return respuestas
    finally:
        app.dependency_overrides.pop(router_simulador._usuario, None)
        app.dependency_overrides.pop(get_neural_conn, None)
        engine.dispose()


def agrupar_respuestas(respuestas: list[tuple[str, str, bytes]], salida=print) -> list[tuple[str, str, bytes]]:
    """The same routes with the groups of 1 to 9 people joined with others. Aborts if any is left."""
    nuevas: list[tuple[str, str, bytes]] = []
    for ruta, consulta, cuerpo in respuestas:
        if ruta == RUTA_PAQUETE:
            cuerpo, resumen = agrupar_paquete(cuerpo)
            malos = conteos_chicos(json.loads(cuerpo))
            if malos:
                raise PublicacionError("Counts under 10 people are left in " + ", ".join(malos[:10]) + ": nothing was published.")
            salida(f"Small groups joined: {resumen['carreras']} programs into {resumen['grupos']}, {resumen['semestres']} semester counts, "
                   f"{resumen['previos']} earlier-egress counts. Rates are published as they are. No direct count under 10 left.")
        elif ruta == RUTA_VACANTES:
            cuerpo = vaciar_vacantes(cuerpo)
        nuevas.append((ruta, consulta, cuerpo))
    return nuevas


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------
def _sentencias(esquema: str) -> list[str]:
    """The DDL file with the schema substituted, split into statements (no comments, no blanks)."""
    sql = "\n".join(ln for ln in DDL.read_text(encoding="utf-8").splitlines() if not ln.lstrip().startswith("--"))
    return [s.strip() for s in sql.replace("__ESQUEMA__", esquema).split(";") if s.strip()]


def _copiar_grants(con, esquema: str, salida) -> None:
    """SELECT grants of `<esquema>.percepcion_hecho_diario` copied onto both Simulador tables (SELECT only)."""
    if con.execute(text("SELECT to_regclass(:t)"), {"t": f'"{esquema}".{TABLA_REFERENCIA}'}).scalar() is None:
        salida(f"Grants: {esquema}.{TABLA_REFERENCIA} does not exist; nothing granted.")
        return
    roles = con.execute(text(
        "SELECT DISTINCT CASE WHEN a.grantee = 0 THEN 'PUBLIC' "
        "ELSE (SELECT rolname FROM pg_roles r WHERE r.oid = a.grantee) END "
        "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "CROSS JOIN LATERAL aclexplode(c.relacl) a "
        "WHERE n.nspname = :e AND c.relname = :t AND a.privilege_type = 'SELECT'"),
        {"e": esquema, "t": TABLA_REFERENCIA}).scalars().all()
    roles = sorted(r for r in roles if r)
    for rol in roles:
        destino = "PUBLIC" if rol == "PUBLIC" else '"' + rol.replace('"', '""') + '"'
        for tabla in TABLAS:
            con.execute(text(f'GRANT SELECT ON TABLE "{esquema}".{tabla} TO {destino}'))
    salida(f"Grants: SELECT copied for {len(roles)} role(s).")


def publicar(destino_url: str | None, esquema: str, respuestas: list[tuple[str, str, bytes]], dry_run: bool,
             salida=print, *, permitir_incompletos: bool = False) -> int:
    """Checks the responses and (unless `dry_run`) replaces the published set in one transaction. Exit code (0 ok, 1 failure).

    The identity gate runs first on every body: any offender aborts before the destination is touched. Unless `permitir_incompletos`,
    a `disponible: false` body aborts too, and so does an older version_datos or a missing published route (inside the transaction)."""
    t0 = time.monotonic()
    if not _NOMBRE_ESQUEMA.fullmatch(esquema):
        salida("Invalid schema name (lowercase letters, digits and underscore only).")
        return 1
    for ruta, consulta, cuerpo in respuestas:
        try:
            ofensores = revisar_identidad(json.loads(cuerpo))
        except ValueError:
            salida(f"Body of {ruta} is not valid JSON: nothing was published.")
            return 1
        if ofensores:
            salida(f"Identity keys found in {ruta}{'?' + consulta if consulta else ''}: " + ", ".join(ofensores[:10])
                   + ". Nothing was published.")
            return 1
    versiones: dict[str, object] = {}
    for ruta, _, cuerpo in respuestas:
        if ruta in (RUTA_PAQUETE, RUTA_ASISTENTE):
            doc = json.loads(cuerpo)
            versiones[ruta] = doc.get("version_datos") if isinstance(doc, dict) else None
    if len(versiones) == 2 and (not isinstance(versiones[RUTA_PAQUETE], str) or versiones[RUTA_PAQUETE] != versiones[RUTA_ASISTENTE]):
        salida(f"{RUTA_PAQUETE} and {RUTA_ASISTENTE} do not carry the same version_datos "
               f"({versiones[RUTA_PAQUETE]!r} vs {versiones[RUTA_ASISTENTE]!r}): the data changed while collecting. Nothing was published; run it again.")
        return 1
    vistas: set[tuple[str, str]] = set()
    repetidas: list[str] = []
    for ruta, consulta, _ in respuestas:
        if (ruta, consulta) in vistas:
            repetidas.append(ruta)
        vistas.add((ruta, consulta))
    if repetidas:
        salida(f"Duplicate (ruta, consulta) keys: {len(repetidas)}; first ruta: {repetidas[0]}. Nothing was published.")
        return 1
    no_disponibles = respuestas_no_disponibles(respuestas)
    if no_disponibles and not permitir_incompletos:
        salida(f"Routes answering disponible=false ({len(no_disponibles)}): {', '.join(no_disponibles[:5])}. Nothing was published.")
        return 1
    total = sum(len(c) for _, _, c in respuestas)
    mayor = max(respuestas, key=lambda r: len(r[2]), default=None)
    salida(f"Responses: {len(respuestas)}; total bytes: {total}"
           + (f"; largest: {mayor[0]}{'?' + mayor[1] if mayor[1] else ''} ({len(mayor[2])} bytes)" if mayor else ""))
    if dry_run:
        salida(f"Dry run: nothing written ({time.monotonic() - t0:.1f}s).")
        return 0
    if not destino_url:
        salida("Missing destination.")
        return 1
    ahora = datetime.now(timezone.utc)
    eng = create_engine(destino_url, future=True)
    try:
        with eng.begin() as con:   # one transaction: any failure rolls everything back
            for sentencia in _sentencias(esquema):
                con.execute(text(sentencia))
            _copiar_grants(con, esquema, salida)
            if not permitir_incompletos:
                version_actual = con.execute(text(
                    f'SELECT contenido->>\'version_datos\' FROM "{esquema}".simulador_respuesta WHERE ruta = :r AND consulta = \'\''),
                    {"r": RUTA_PAQUETE}).scalar()
                rutas_actuales = con.execute(text(f'SELECT ruta FROM "{esquema}".simulador_respuesta')).scalars().all()
                problemas = problemas_reemplazo_simulador(version_actual, rutas_actuales, versiones.get(RUTA_PAQUETE),
                                                          [r for r, _, _ in respuestas])
                if problemas:
                    raise PublicacionError(" ".join(problemas) + " Nothing was published.")
            con.execute(text(f'DELETE FROM "{esquema}".simulador_respuesta'))
            con.execute(text(f'DELETE FROM "{esquema}".simulador_publicacion'))
            insert = text(f'INSERT INTO "{esquema}".simulador_respuesta (ruta, consulta, contenido, generado_en) '
                          "VALUES (:ruta, :consulta, CAST(:contenido AS jsonb), :ahora)")
            con.execute(insert, [{"ruta": r, "consulta": q, "contenido": c.decode("utf-8"), "ahora": ahora}
                                 for r, q, c in respuestas])
            con.execute(text(f'INSERT INTO "{esquema}".simulador_publicacion '
                             "(id, publicado_en, version_exportador, respuestas, bytes) "
                             "VALUES (1, :ahora, :v, :n, :b)"),
                        {"ahora": ahora, "v": VERSION_EXPORTADOR, "n": len(respuestas), "b": total})
    except PublicacionError as exc:   # a guard refused: the transaction rolled back, the message is safe
        salida(str(exc))
        return 1
    except Exception as exc:   # noqa: BLE001 - the driver message may carry the URL or values
        salida(f"Write failed ({type(exc).__name__}). Nothing was published.")
        return 1
    finally:
        eng.dispose()
    salida(f"Published in {time.monotonic() - t0:.1f}s.")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Publishes the DAI Simulador public responses to the institutional warehouse.")
    ap.add_argument("--origen", default=None,
                    help=f"local database URL with the simulador mart (or {VAR_ORIGEN} / {VAR_ORIGEN_ALTERNA}); never printed")
    ap.add_argument("--destino", default=None, help=f"warehouse URL (or {VAR_DESTINO}); never printed")
    ap.add_argument("--esquema", default="percepcion", help="destination schema (default percepcion)")
    ap.add_argument("--dry-run", action="store_true", help="collect and check; write nothing")
    ap.add_argument("--permitir-codigo-distinto", action="store_true",
                    help="publish even if the code is outdated or has uncommitted changes (warns instead of refusing)")
    ap.add_argument("--permitir-datos-incompletos", action="store_true",
                    help="publish even if a route is disponible=false, version_datos goes back or a published route is missing")
    ap.add_argument("--con-costos", action="store_true", help="also publish the direct cost per program (D145); without it the site hides cost and margin")
    args = ap.parse_args(argv)

    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8")
        except Exception:   # noqa: BLE001
            pass

    origen = (args.origen or os.environ.get(VAR_ORIGEN, "") or os.environ.get(VAR_ORIGEN_ALTERNA, "")).strip()
    destino = (args.destino or os.environ.get(VAR_DESTINO, "")).strip()
    if not origen:
        print(f"Missing origin: pass --origen or set {VAR_ORIGEN}.", file=sys.stderr)
        return 2
    if not destino and not args.dry_run:
        print(f"Missing destination: pass --destino or set {VAR_DESTINO}.", file=sys.stderr)
        return 2
    if not _NOMBRE_ESQUEMA.fullmatch(args.esquema):
        print("Invalid schema name (lowercase letters, digits and underscore only).", file=sys.stderr)
        return 2
    for url in (origen, destino):
        if url and not url.startswith("postgresql"):
            print("URLs must be PostgreSQL URLs (postgresql+psycopg://...).", file=sys.stderr)
            return 2

    problemas = revisar_codigo(RAIZ, RUTAS_CODIGO, identicas=(MOTOR_QUANTUM,))
    if problemas:
        for p in problemas:
            print(("WARNING: " if args.dry_run or args.permitir_codigo_distinto else "ERROR: ") + p, file=sys.stderr)
        if not (args.dry_run or args.permitir_codigo_distinto):
            print("Nothing was published.", file=sys.stderr)
            return 1

    try:
        if destino:
            if _extremo(origen) == _extremo(destino):
                print("Origin and destination are the same host, port and database: refused.", file=sys.stderr)
                return 2
            eng_o, eng_d = create_engine(origen, future=True), create_engine(destino, future=True)
            try:
                if _misma_instancia(eng_o, eng_d):
                    print("The server confirms origin and destination are the same database: refused.", file=sys.stderr)
                    return 1
            finally:
                eng_o.dispose()
                eng_d.dispose()
        respuestas = agrupar_respuestas(recolectar(origen, con_costos=args.con_costos))
        return publicar(destino or None, args.esquema, respuestas, args.dry_run,
                        permitir_incompletos=args.permitir_datos_incompletos)
    except PublicacionError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:   # noqa: BLE001 - the driver message may carry a URL or rows
        print(f"Unexpected error ({type(exc).__name__}). Nothing was published.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
