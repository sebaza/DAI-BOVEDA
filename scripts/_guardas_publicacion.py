"""Guards shared by the warehouse publishers: refuse to publish from outdated code or to replace good data with incomplete data.

`revisar_codigo` talks to git (stdlib only) and never echoes git's own output: a remote URL may carry a token.
The rest are pure helpers. No database access here.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Sequence

_REF = "refs/remotes/origin/main"
_TIMEOUT_FETCH = 30
_TIMEOUT = 20
_MAX_RUTAS = 5
_FORMATO_VERSION = re.compile(r"q\d{12}")   # version_datos of the Quantum package


def _git(raiz: Path, *args: str, timeout: int = _TIMEOUT) -> subprocess.CompletedProcess | None:
    """Runs git in `raiz`; None when git is missing, cannot start or times out. Output is decoded leniently."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        return subprocess.run(["git", "-C", str(raiz), *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, env=env, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None


def _nombrar(rutas: Sequence[str]) -> str:
    return ", ".join(rutas[:_MAX_RUTAS]) + (f" (+{len(rutas) - _MAX_RUTAS} more)" if len(rutas) > _MAX_RUTAS else "")


def revisar_codigo(raiz: Path, rutas: Sequence[str], *, identicas: Sequence[str] = ()) -> list[str]:
    """Problems that make publishing from this checkout unsafe (empty list = ok). Fails closed on any unexpected git result.

    Checks, on `rutas`: no uncommitted/untracked changes, and no commit in origin/main that HEAD lacks. Being ahead of origin/main
    is allowed (data may be published before the code reaches main) except on `identicas`, whose content must equal origin/main's."""
    no_verificable = ["Could not verify that the code is up to date with origin/main (git unavailable, not a repository, "
                      "or fetch failed)."]
    fetch = _git(raiz, "fetch", "--quiet", "origin", f"+refs/heads/main:{_REF}", timeout=_TIMEOUT_FETCH)
    if fetch is None or fetch.returncode != 0:
        return no_verificable
    problemas: list[str] = []

    estado = _git(raiz, "status", "--porcelain", "--untracked-files=all", "--", *rutas)
    if estado is None or estado.returncode != 0:
        return no_verificable
    sucios = [ln[3:].strip().strip('"') for ln in estado.stdout.splitlines() if ln.strip()]
    if sucios:
        problemas.append(f"Uncommitted or untracked changes in {len(sucios)} path(s): {_nombrar(sucios)}. Commit or discard them first.")

    atras = _git(raiz, "rev-list", "--count", f"HEAD..{_REF}", "--", *rutas)
    try:
        n = int(atras.stdout.strip()) if atras is not None and atras.returncode == 0 else None
    except ValueError:
        n = None
    if n is None:
        return no_verificable
    if n > 0:
        problemas.append(f"The code is behind origin/main by {n} commit(s) touching {_nombrar(list(rutas))}. Update the branch first.")

    if identicas:
        dif = _git(raiz, "diff", "--quiet", "HEAD", _REF, "--", *identicas)
        if dif is None or dif.returncode not in (0, 1):
            return no_verificable
        if dif.returncode == 1:
            problemas.append(f"{_nombrar(list(identicas))} differs from origin/main: it must be merged to main first "
                             "(the site runs the engine built from main).")
    return problemas


def respuestas_no_disponibles(respuestas: Sequence[tuple[str, str, bytes]]) -> list[str]:
    """Keys `ruta?consulta` whose JSON body is an object with a top-level `disponible` equal to False."""
    malas = []
    for ruta, consulta, cuerpo in respuestas:
        try:
            doc = json.loads(cuerpo)
        except ValueError:
            continue
        if isinstance(doc, dict) and doc.get("disponible") is False:
            malas.append(f"{ruta}?{consulta}" if consulta else ruta)
    return malas


def reduccion_excesiva(antes: int, ahora: int, tope: float = 0.10) -> bool:
    """True when there was something published and the new set is smaller by more than `tope` (a fraction)."""
    return antes > 0 and ahora < antes * (1 - tope)


def version_datos_valida(v: object) -> bool:
    return isinstance(v, str) and _FORMATO_VERSION.fullmatch(v) is not None


def problemas_reemplazo_simulador(version_actual: object, rutas_actuales: Sequence[str], version_nueva: object,
                                  rutas_nuevas: Sequence[str]) -> list[str]:
    """Why the new Simulador set must not replace the published one: older version_datos (compared only when both are
    'q' + 12 digits) or a currently published route missing from the new set. Empty destination -> no problems."""
    problemas = []
    if version_datos_valida(version_actual) and version_datos_valida(version_nueva) and version_nueva < version_actual:
        problemas.append("The new package has an older version_datos than the published one.")
    faltan = sorted(set(rutas_actuales) - set(rutas_nuevas))
    if faltan:
        problemas.append(f"Published routes missing from the new set: {_nombrar(faltan)}.")
    return problemas
