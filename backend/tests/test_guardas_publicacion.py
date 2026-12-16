"""Guards of the warehouse publishers (scripts/_guardas_publicacion.py): git freshness and incomplete-data checks. Hermetic."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from _guardas_publicacion import (  # noqa: E402
    problemas_reemplazo_simulador, reduccion_excesiva, respuestas_no_disponibles, revisar_codigo)

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
RUTAS = ("backend/app", "backend/sql", "scripts")
MOTOR = "backend/app/services/simulador/quantum"


def git(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd,
                       capture_output=True, text=True, check=True)
    return r.stdout


def escribir(repo: Path, rel: str, txt: str) -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(txt, encoding="utf-8")


def confirmar(repo: Path, rel: str, txt: str) -> None:
    escribir(repo, rel, txt)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "c")


@pytest.fixture()
def repos(tmp_path):
    """(local clone, second clone used to advance origin/main). Origin starts with one commit on main."""
    origen = tmp_path / "origen.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origen))
    a = tmp_path / "a"
    git(tmp_path, "clone", "-q", str(origen), str(a))
    git(a, "checkout", "-q", "-b", "main")
    confirmar(a, "backend/app/x.py", "1")
    confirmar(a, f"{MOTOR}/m.py", "1")
    confirmar(a, "scripts/y.py", "1")
    git(a, "push", "-q", "origin", "main")
    b = tmp_path / "b"
    git(tmp_path, "clone", "-q", str(origen), str(b))
    return a, b


def avanzar_origin(b: Path, rel: str, txt: str) -> None:
    confirmar(b, rel, txt)
    git(b, "push", "-q", "origin", "main")


def test_al_dia_sin_problemas(repos):
    a, _ = repos
    assert revisar_codigo(a, RUTAS, identicas=(MOTOR,)) == []


def test_atrasado_en_rutas_vigiladas(repos):
    a, b = repos
    avanzar_origin(b, "scripts/y.py", "2")
    avanzar_origin(b, "backend/app/x.py", "2")
    problemas = revisar_codigo(a, RUTAS)
    assert len(problemas) == 1 and "behind" in problemas[0] and "2 commit" in problemas[0]


def test_commit_de_origin_fuera_de_las_rutas_no_cuenta(repos):
    a, b = repos
    avanzar_origin(b, "docs/z.md", "2")
    assert revisar_codigo(a, RUTAS) == []


def test_adelantado_esta_permitido(repos):
    a, _ = repos
    confirmar(a, "backend/app/x.py", "local")
    assert revisar_codigo(a, RUTAS) == []


def test_adelantado_en_identicas_se_rechaza(repos):
    a, _ = repos
    confirmar(a, f"{MOTOR}/m.py", "local")
    problemas = revisar_codigo(a, RUTAS, identicas=(MOTOR,))
    assert len(problemas) == 1 and "merged to main" in problemas[0]


def test_cambios_sin_confirmar_y_archivos_nuevos(repos):
    a, _ = repos
    escribir(a, "backend/app/x.py", "sucio")
    escribir(a, "scripts/nuevo.py", "n")
    problemas = revisar_codigo(a, RUTAS)
    assert len(problemas) == 1 and "backend/app/x.py" in problemas[0] and "scripts/nuevo.py" in problemas[0]


def test_nombra_como_mucho_cinco_rutas(repos):
    a, _ = repos
    for i in range(8):
        escribir(a, f"scripts/n{i}.py", "n")
    problemas = revisar_codigo(a, RUTAS)
    assert "n4.py" in problemas[0] and "n5.py" not in problemas[0] and "+3 more" in problemas[0]


def test_cambios_fuera_de_las_rutas_se_ignoran(repos):
    a, _ = repos
    escribir(a, "docs/nota.md", "n")
    assert revisar_codigo(a, RUTAS) == []


def test_sin_repositorio(tmp_path):
    problemas = revisar_codigo(tmp_path, RUTAS)
    assert len(problemas) == 1 and "Could not verify" in problemas[0]


def test_git_ausente(repos, monkeypatch):
    a, _ = repos
    import _guardas_publicacion as g

    def falla(*args, **kw):
        raise FileNotFoundError("git")

    monkeypatch.setattr(g.subprocess, "run", falla)
    assert "Could not verify" in g.revisar_codigo(a, RUTAS)[0]


def test_tiempo_agotado(repos, monkeypatch):
    a, _ = repos
    import _guardas_publicacion as g

    def falla(*args, **kw):
        raise subprocess.TimeoutExpired("git", 1)

    monkeypatch.setattr(g.subprocess, "run", falla)
    assert "Could not verify" in g.revisar_codigo(a, RUTAS)[0]


def test_fetch_fallido_no_filtra_la_url_ni_el_stderr(repos):
    a, _ = repos
    git(a, "remote", "set-url", "origin", str(a.parent / "SECRETTOKEN" / "no-existe.git"))
    problemas = revisar_codigo(a, RUTAS)
    texto = "\n".join(problemas)
    assert len(problemas) == 1 and "Could not verify" in texto
    assert "SECRETTOKEN" not in texto and "fatal" not in texto.lower() and "no-existe" not in texto


# --------------------------------------------------------------------------- #
# Pure helpers
# --------------------------------------------------------------------------- #
def test_respuestas_no_disponibles():
    r = [("/a", "", b'{"disponible":false}'), ("/b", "x=1", b'{"disponible": false, "n": 1}'),
         ("/c", "", b'{"disponible":true}'), ("/d", "", b"[]"), ("/e", "", b'{"x":{"disponible":false}}'),
         ("/f", "", b"no json"), ("/g", "", b'{"disponible":null}')]
    assert respuestas_no_disponibles(r) == ["/a", "/b?x=1"]


@pytest.mark.parametrize("antes,ahora,esperado", [(0, 0, False), (0, 5, False), (100, 100, False), (100, 90, False),
                                                  (100, 89, True), (100, 0, True), (100, 150, False)])
def test_reduccion_excesiva(antes, ahora, esperado):
    assert reduccion_excesiva(antes, ahora) is esperado


def test_reduccion_excesiva_tope_propio():
    assert reduccion_excesiva(100, 70, tope=0.5) is False and reduccion_excesiva(100, 40, tope=0.5) is True


def test_problemas_reemplazo_simulador():
    rutas = ["/a", "/b"]
    assert problemas_reemplazo_simulador(None, [], "q202601010000", rutas) == []
    assert problemas_reemplazo_simulador("q202601010000", rutas, "q202601010000", rutas) == []
    assert problemas_reemplazo_simulador("q202601010000", rutas, "q202701010000", rutas) == []
    assert "older" in problemas_reemplazo_simulador("q202701010000", rutas, "q202601010000", rutas)[0]
    # unknown formats are not compared
    assert problemas_reemplazo_simulador("v9", rutas, "v1", rutas) == []
    assert "missing" in problemas_reemplazo_simulador(None, rutas, "q202601010000", ["/a"])[0]
