"""Locked evaluator of the T1 pilot. The agent never edits this file.

    python -m autoresearch.t1.evaluar --bloquear | --linea-base | --experimento "text" | --humo | --estado

Loop (adapted from karpathy/autoresearch): the agent edits ``entrenar.py``; this module checks the lock, statically guards the
candidate, runs it in a child process on label-free fold inputs, scores it with ONE scalar (``ap_media``), compares it with the
current incumbent by a paired bootstrap grouped by person, keeps or reverts the file and appends a row to ``resultados.tsv``.

The AST guard prevents accidents (a candidate that reads files, the database or the validation labels by mistake). It is NOT a
sandbox: code that is determined to cheat can bypass it, so the lock, the archive of every candidate and the human review of the
ledger are the real controls.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import os
import pickle
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from evaluation import metrics_t45 as M45

from . import congelar as C
from . import particiones as P
from . import sinteticos as S

RAIZ = Path(__file__).resolve().parents[2]                              # Redes/
SALIDA_POR_DEFECTO = C.SALIDA_POR_DEFECTO
ENTRENAR_POR_DEFECTO = Path(__file__).with_name("entrenar.py")
NOMBRE_LIBRO = C.NOMBRE_LIBRO
NOMBRE_BLOQUEO = "BLOQUEO.json"
COLUMNAS_LIBRO = ["id", "sha256_12", "estado", "nota", "ap_media", "delta_ap", "ic_lo", "ic_hi", "brier_media", "delta_brier",
                  "eo_media", "segundos", "descripcion"]
ENCABEZADO = "\t".join(COLUMNAS_LIBRO)
MAX_EXPERIMENTOS = 40
TIMEOUT_S = 600
N_BOOT = 1000
SEMILLA_BOOT = 20260101
SEMILLA_MODELO = 2026
MARGEN_EO = 0.02
ESTADOS_QUE_CUENTAN = ("conserva", "descarta", "falla", "tiempo", "interrumpida", "en_curso")
ESTADOS_INCUMBENTE = ("linea_base", "conserva")
CLAVE_LINEA_BASE = "autoresearch/t1/entrenar.py (linea base)"


class ErrorEvaluacion(RuntimeError):
    """Any refusal of the harness (lock, budget, ledger, contract)."""


class ErrorBloqueo(ErrorEvaluacion):
    pass


class ErrorGuardia(ErrorEvaluacion):
    pass


class ErrorDuplicado(ErrorEvaluacion):
    pass


class ErrorPresupuesto(ErrorEvaluacion):
    pass


@dataclass
class Contexto:
    """Every directory and limit of a run is a field so the tests can point it at ``tmp_path``."""

    datos: Path = SALIDA_POR_DEFECTO / "datos"
    salida: Path = SALIDA_POR_DEFECTO
    entrenar: Path = ENTRENAR_POR_DEFECTO
    raiz: Path = RAIZ
    n_boot: int = N_BOOT
    timeout_s: float = TIMEOUT_S
    max_experimentos: int = MAX_EXPERIMENTOS
    n_humo: int = 200
    k_humo: int = 2

    def __post_init__(self):
        self.datos, self.salida, self.entrenar, self.raiz = (Path(p) for p in (self.datos, self.salida, self.entrenar, self.raiz))


# ---------------------------------------------------------------------------------------------
# lock
# ---------------------------------------------------------------------------------------------
def hash_bytes(data: bytes, normalizar: bool = True) -> str:
    return hashlib.sha256(data.replace(b"\r\n", b"\n") if normalizar else data).hexdigest()


def _hash_archivo(path: Path) -> str:
    return hash_bytes(path.read_bytes(), normalizar=path.suffix in (".py", ".md", ".json"))


def archivos_bloqueados(ctx: Contexto) -> Dict[str, Path]:
    t1 = "autoresearch/t1"
    rel = [f"{t1}/{n}" for n in ("evaluar.py", "corredor.py", "particiones.py", "congelar.py", "sinteticos.py", "programa.md")]
    rel += ["models/data.py", "models/logistica.py", "models/catboost_modelo.py", "evaluation/metrics.py",
            "evaluation/metrics_t45.py", "pipelines/snapshots/rules.py", "pipelines/snapshots/features.py",
            "pipelines/snapshots/features_ramos_basicos.py", "pipelines/snapshots/features_tipo_ramo.py"]
    out = {r: ctx.raiz / r for r in rel}
    for nombre in (C.NOMBRE_DATOS, C.NOMBRE_SEM, C.NOMBRE_MANIFIESTO):
        out[f"datos/{nombre}"] = ctx.datos / nombre
    return out


def bloquear(ctx: Contexto) -> Dict[str, str]:
    if leer_libro(ctx):
        raise ErrorEvaluacion("el libro ya tiene filas: el bloqueo no se puede reescribir")
    faltan = [k for k, p in archivos_bloqueados(ctx).items() if not p.exists()]
    if faltan:
        raise ErrorEvaluacion(f"faltan archivos para bloquear: {faltan}")
    huellas = {k: _hash_archivo(p) for k, p in archivos_bloqueados(ctx).items()}
    huellas[CLAVE_LINEA_BASE] = _hash_archivo(ctx.entrenar)        # checked only when the baseline is evaluated
    ctx.salida.mkdir(parents=True, exist_ok=True)
    (ctx.salida / NOMBRE_BLOQUEO).write_text(json.dumps({"sha256": huellas}, indent=2, sort_keys=True), encoding="utf-8")
    return huellas


def verificar_bloqueo(ctx: Contexto) -> str:
    """Aborts on any difference with BLOQUEO.json; returns the hash of the baseline recorded by ``bloquear``."""
    ruta = ctx.salida / NOMBRE_BLOQUEO
    if not ruta.exists():
        raise ErrorBloqueo("no hay BLOQUEO.json: ejecute --bloquear antes de evaluar")
    esperado = json.loads(ruta.read_text(encoding="utf-8"))["sha256"]
    huella_base = esperado.pop(CLAVE_LINEA_BASE, "")
    actuales = archivos_bloqueados(ctx)
    distintos = [k for k in sorted(set(esperado) | set(actuales))
                 if k not in esperado or k not in actuales or not actuales[k].exists() or _hash_archivo(actuales[k]) != esperado[k]]
    if distintos:
        raise ErrorBloqueo(f"el bloqueo no coincide, se aborta: {distintos}")
    return huella_base


# ---------------------------------------------------------------------------------------------
# static guard of entrenar.py (accident prevention, not a sandbox)
# ---------------------------------------------------------------------------------------------
RAICES_PERMITIDAS = frozenset({"__future__", "math", "warnings", "typing", "numpy", "pandas", "scipy", "sklearn", "catboost", "torch"})
MODULOS_PROPIOS = frozenset({"models.data", "models.logistica", "models.catboost_modelo"})
SUBMODULOS_MODELS = frozenset({"data", "logistica", "catboost_modelo"})
LECTORES_ESCRITORES = frozenset({
    "read_csv", "read_table", "read_fwf", "read_parquet", "read_feather", "read_orc", "read_pickle", "read_excel", "read_json",
    "read_hdf", "read_sql", "read_sql_query", "read_sql_table", "read_html", "read_xml", "read_stata", "read_sas", "read_spss",
    "read_clipboard", "read_gbq", "to_csv", "to_parquet", "to_feather", "to_orc", "to_pickle", "to_excel", "to_json", "to_hdf",
    "to_sql", "to_html", "to_xml", "to_stata", "to_clipboard", "to_latex", "to_markdown", "to_gbq",
    "load", "fromfile", "memmap", "save", "savez", "savez_compressed", "loadtxt", "genfromtxt", "savetxt", "tofile",
    "fromregex", "open"})
NOMBRES_PROHIBIDOS = frozenset({"open", "exec", "eval", "compile", "__import__", "globals", "locals", "vars", "breakpoint", "input",
                                "cargar_desde_db", "dev_connection"}) | LECTORES_ESCRITORES
DUNDER_PERMITIDOS = frozenset({"__init__", "__name__", "__call__", "__len__", "__getitem__", "__iter__"})


def revisar_fuente(src: str) -> List[str]:
    """Violations of the static guard (empty list = accepted)."""
    try:
        arbol = ast.parse(src)
    except SyntaxError as e:
        return [f"sintaxis invalida: {e.msg} (linea {e.lineno})"]
    v: List[str] = []
    for nodo in ast.walk(arbol):
        linea = getattr(nodo, "lineno", 0)
        if isinstance(nodo, ast.Import):
            for a in nodo.names:
                if a.name not in MODULOS_PROPIOS and a.name.split(".")[0] not in RAICES_PERMITIDAS:
                    v.append(f"import no permitido: {a.name} (linea {linea})")
        elif isinstance(nodo, ast.ImportFrom):
            mod = nodo.module or ""
            if nodo.level > 0:
                v.append(f"import relativo no permitido (linea {linea})")
            elif mod == "models":
                v += [f"import no permitido: models.{a.name} (linea {linea})" for a in nodo.names if a.name not in SUBMODULOS_MODELS]
            elif mod not in MODULOS_PROPIOS and mod.split(".")[0] not in RAICES_PERMITIDAS:
                v.append(f"import no permitido: {mod} (linea {linea})")
            v += [f"nombre prohibido importado: {a.name} (linea {linea})" for a in nodo.names if a.name in NOMBRES_PROHIBIDOS]
        elif isinstance(nodo, ast.Name) and nodo.id in NOMBRES_PROHIBIDOS:
            v.append(f"nombre prohibido: {nodo.id} (linea {linea})")
        elif isinstance(nodo, ast.Attribute):
            if nodo.attr in NOMBRES_PROHIBIDOS:
                v.append(f"atributo prohibido: .{nodo.attr} (linea {linea})")
            elif nodo.attr.startswith("__") and nodo.attr.endswith("__") and nodo.attr not in DUNDER_PERMITIDOS:
                v.append(f"atributo dunder prohibido: .{nodo.attr} (linea {linea})")
        elif isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name) and nodo.func.id == "getattr":
            nombre = nodo.args[1] if len(nodo.args) > 1 else None
            if not (isinstance(nombre, ast.Constant) and isinstance(nombre.value, str)) or nombre.value.startswith("__") \
                    or nombre.value in NOMBRES_PROHIBIDOS:
                v.append(f"getattr con nombre no verificable o prohibido (linea {linea})")
    top = [n for n in arbol.body]
    if not any(isinstance(n, ast.FunctionDef) and n.name == "ajustar_y_predecir" for n in top):
        v.append("falta la funcion ajustar_y_predecir")
    if not any(isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "DESCRIPCION" for t in n.targets) for n in top):
        v.append("falta la constante DESCRIPCION")
    return v


# ---------------------------------------------------------------------------------------------
# ledger
# ---------------------------------------------------------------------------------------------
def _limpio(texto: str) -> str:
    return " ".join(str(texto).split())


def leer_libro(ctx: Contexto) -> List[Dict[str, str]]:
    ruta = ctx.salida / NOMBRE_LIBRO
    if not ruta.exists():
        return []
    lineas = [ln for ln in ruta.read_text(encoding="utf-8").split("\n") if ln.strip()]
    return [dict(zip(COLUMNAS_LIBRO, ln.rstrip("\r").split("\t"))) for ln in lineas[1:]]


def _escribir_libro(ctx: Contexto, filas: Sequence[Dict[str, str]]) -> None:
    ctx.salida.mkdir(parents=True, exist_ok=True)
    texto = ENCABEZADO + "\n" + "".join("\t".join(f.get(c, "") for c in COLUMNAS_LIBRO) + "\n" for f in filas)
    tmp = ctx.salida / (NOMBRE_LIBRO + ".tmp")
    tmp.write_text(texto, encoding="utf-8", newline="\n")
    os.replace(tmp, ctx.salida / NOMBRE_LIBRO)


@contextmanager
def uso_exclusivo(ctx: Contexto):
    """Operating-system lock on ``en_uso.lock``: one evaluation at a time; released by the system if the process dies."""
    ctx.salida.mkdir(parents=True, exist_ok=True)
    with open(ctx.salida / "en_uso.lock", "a+b") as fh:
        fh.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            raise ErrorEvaluacion("otra evaluacion esta en curso") from e
        try:
            yield
        finally:
            if os.name == "nt":
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)


def cerrar_interrumpidas(ctx: Contexto) -> None:
    """Closes ``en_curso`` rows left by an interrupted run (only called while holding the lock, so nothing is really running).
    An interrupted baseline is removed, so it can be repeated; an interrupted experiment keeps its slot of the budget."""
    filas = leer_libro(ctx)
    if not any(f["estado"] == "en_curso" for f in filas):
        return
    filas = [f for f in filas if not (f["estado"] == "en_curso" and f["id"] == "0")]
    for f in filas:
        if f["estado"] == "en_curso":
            f["estado"] = "interrumpida"
    _escribir_libro(ctx, filas)


def experimentos_usados(ctx: Contexto) -> int:
    return sum(1 for f in leer_libro(ctx) if f["id"].isdigit() and int(f["id"]) >= 1 and f["estado"] in ESTADOS_QUE_CUENTAN)


def presupuesto_restante(ctx: Contexto) -> int:
    return max(0, ctx.max_experimentos - experimentos_usados(ctx))


def _fmt(x) -> str:
    return "" if x is None else f"{x:.8f}"


# ---------------------------------------------------------------------------------------------
# folds, child inputs, scoring
# ---------------------------------------------------------------------------------------------
def cargar_datos(ctx: Contexto) -> Tuple[pd.DataFrame, pd.DataFrame]:
    return pd.read_parquet(ctx.datos / C.NOMBRE_DATOS), pd.read_parquet(ctx.datos / C.NOMBRE_SEM)


def preparar_entrada(frame: pd.DataFrame, sem: pd.DataFrame, f: P.Fold, i: int, destino: Path) -> None:
    """Pickles the child input of ONE fold. The validation labels and persons never travel to the child, and neither does the input
    of another fold: the training rows of a later fold carry the labels of an earlier validation cohort."""
    train = frame.iloc[f.idx_train].drop(columns=["periodo_horizonte"]).reset_index(drop=True)
    valid = frame.iloc[f.idx_valid].drop(columns=["y", "grupo", "periodo_horizonte"]).reset_index(drop=True)
    entrada = {"train": train, "X_valid": valid,
               "sem_train": sem[sem["fila"].isin(train["fila"])].reset_index(drop=True),
               "sem_valid": sem[sem["fila"].isin(valid["fila"])].reset_index(drop=True), "semilla": SEMILLA_MODELO}
    with open(Path(destino) / f"fold_{i}.pkl", "wb") as fh:
        pickle.dump(entrada, fh, protocol=pickle.HIGHEST_PROTOCOL)


ENTORNO_PERMITIDO = frozenset({
    "PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR", "HOME", "HOMEDRIVE", "HOMEPATH",
    "USERPROFILE", "APPDATA", "LOCALAPPDATA", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "LANG", "LC_ALL", "VIRTUAL_ENV",
    "LD_LIBRARY_PATH", "OMP_NUM_THREADS", "CUDA_VISIBLE_DEVICES", "CUDA_PATH"})


def entorno_hijo(raiz: Path) -> Dict[str, str]:
    """Environment of the child: an allowlist, so no database setting or credential can travel under any name."""
    return {**{k: v for k, v in os.environ.items() if k.upper() in ENTORNO_PERMITIDO}, "PYTHONPATH": str(raiz)}


def ejecutar_hijo(ctx: Contexto, candidato: Path, entrada: Path, salida: Path, log: Path,
                  timeout_s: Optional[float] = None) -> Tuple[str, str]:
    """Runs the candidate in a child process: ``(estado, nota)`` with estado in ok / falla / tiempo."""
    env = entorno_hijo(ctx.raiz)
    cmd = [sys.executable, "-m", "autoresearch.t1.corredor", "--entrada", str(entrada), "--candidato", str(candidato),
           "--salida", str(salida)]
    limite = ctx.timeout_s if timeout_s is None else timeout_s
    with open(log, "ab") as fl:
        try:
            r = subprocess.run(cmd, cwd=str(ctx.raiz), env=env, stdout=subprocess.DEVNULL, stderr=fl, timeout=max(limite, 0.1))
        except subprocess.TimeoutExpired:
            return "tiempo", f"mas de {ctx.timeout_s:g} s"
    return ("ok", "") if r.returncode == 0 else ("falla", f"codigo {r.returncode}")


def leer_prediccion(salida: Path, f: P.Fold, i: int) -> np.ndarray:
    """Loads and validates the child output of one fold (shape, finite, in [0, 1]); raises ``ValueError`` with the reason."""
    ruta = Path(salida) / f"pred_{i}.npy"
    if not ruta.exists():
        raise ValueError(f"fold {f.valor}: sin predicciones")
    p = np.load(ruta, allow_pickle=False)
    if p.shape != (len(f.idx_valid),):
        raise ValueError(f"fold {f.valor}: forma {p.shape}, se esperaba ({len(f.idx_valid)},)")
    if not np.isfinite(p).all() or p.min() < 0 or p.max() > 1:
        raise ValueError(f"fold {f.valor}: probabilidades no finitas o fuera de [0, 1]")
    return p.astype("float64")


def predecir_folds(ctx: Contexto, candidato: Path, frame: pd.DataFrame, sem: pd.DataFrame, folds: Sequence[P.Fold],
                   log: Path) -> Tuple[str, str, List[np.ndarray]]:
    """One child and one temporary directory per fold; ``timeout_s`` is shared by all of them. ``(estado, nota, preds)``."""
    preds: List[np.ndarray] = []
    limite = time.perf_counter() + ctx.timeout_s
    for i, f in enumerate(folds):
        with tempfile.TemporaryDirectory() as tmp:
            entrada, salida = Path(tmp) / "entrada", Path(tmp) / "salida"
            entrada.mkdir()
            salida.mkdir()
            preparar_entrada(frame, sem, f, i, entrada)
            est, nota = ejecutar_hijo(ctx, candidato, entrada, salida, log, timeout_s=limite - time.perf_counter())
            if est != "ok":
                return est, nota, []
            try:
                preds.append(leer_prediccion(salida, f, i))
            except ValueError as e:
                return "falla", f"contrato: {e}", []
    return "ok", "", preds


def _eo_abs(y: np.ndarray, p: np.ndarray) -> float:
    return abs(math.log(max(float(p.mean()), 1e-12) / float(y.mean())))


def puntuar(ys: Sequence[np.ndarray], ps: Sequence[np.ndarray]) -> Dict:
    por = [{"ap": float(average_precision_score(y, p)), "brier": float(np.mean((p - y) ** 2)), "eo": _eo_abs(y, p)}
           for y, p in zip(ys, ps)]
    return {"por_fold": por, "ap_media": float(np.mean([f["ap"] for f in por])),
            "brier_media": float(np.mean([f["brier"] for f in por])), "eo_media": float(np.mean([f["eo"] for f in por]))}


def bootstrap_pareado(ys, grupos, p_cand, p_inc, n_boot: int, semilla: int = SEMILLA_BOOT) -> Dict[str, float]:
    """Paired person-grouped bootstrap over the pooled validation rows: 95 % percentile CI of the delta of ``ap_media`` and of the
    mean Brier. Draws where a fold loses a class are NaN and ignored."""
    y = np.concatenate(ys).astype("int8")
    g = np.concatenate(grupos)
    fold = np.concatenate([np.full(len(a), i) for i, a in enumerate(ys)])
    pc, pi = np.concatenate(p_cand), np.concatenate(p_inc)
    d_ap, d_br = [], []
    for idx in M45.remuestreos(g, n_boot, seed=semilla):
        yb, fb, cb, ib = y[idx], fold[idx], pc[idx], pi[idx]
        ap_c, ap_i, br_c, br_i = [], [], [], []
        for i in range(len(ys)):
            m = fb == i
            if not m.any() or yb[m].min() == yb[m].max():
                ap_c = None
                break
            ap_c.append(average_precision_score(yb[m], cb[m]))
            ap_i.append(average_precision_score(yb[m], ib[m]))
            br_c.append(np.mean((cb[m] - yb[m]) ** 2))
            br_i.append(np.mean((ib[m] - yb[m]) ** 2))
        if ap_c is None:
            d_ap.append(np.nan)
            d_br.append(np.nan)
        else:
            d_ap.append(np.mean(ap_c) - np.mean(ap_i))
            d_br.append(np.mean(br_c) - np.mean(br_i))
    d_ap, d_br = np.array(d_ap), np.array(d_br)

    def _ic(d):
        d = d[~np.isnan(d)]
        return (float("nan"), float("nan")) if len(d) == 0 else (float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5)))

    lo, hi = _ic(d_ap)
    blo, bhi = _ic(d_br)
    return {"ic_lo": lo, "ic_hi": hi, "brier_ic_lo": blo, "brier_ic_hi": bhi, "n_validos": int((~np.isnan(d_ap)).sum())}


def decidir(ic_lo: float, ic_hi: float, delta_brier: float, brier_ic_hi: float, eo: float, eo_inc: float) -> Tuple[str, str]:
    """``(estado, nota)``. Keep iff the lower CI bound of delta ap_media is > 0, the point delta of the mean Brier is <= 0 and the
    mean |ln(E/O)| does not exceed the incumbent's by more than 0.02. NaN never keeps."""
    ap_ok = ic_lo > 0
    cal_ok = delta_brier <= 0 and eo <= eo_inc + MARGEN_EO
    if ap_ok and cal_ok:
        return "conserva", ""
    if ap_ok:
        return "descarta", "veto_calibracion"
    if ic_lo <= 0 <= ic_hi and brier_ic_hi < 0:
        return "descarta", "mejora_solo_calibracion"
    return "descarta", ""


# ---------------------------------------------------------------------------------------------
# one experiment
# ---------------------------------------------------------------------------------------------
def _ultimas_lineas(log: Path, n: int = 5) -> List[str]:
    if not log.exists():
        return []
    return [ln for ln in log.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()][-n:]


def _tipo_excepcion(log: Path) -> str:
    return (_ultimas_lineas(log, 1) or [""])[0].split(":")[0]


def _ubicacion(log: Path) -> List[str]:
    """Only the ``File ..., line N`` entries of the traceback: an exception message can quote a value of a row."""
    return [ln.strip() for ln in _ultimas_lineas(log, 60) if ln.strip().startswith("File ")][-3:]


def _guardar_resultado(ctx: Contexto, id_: int, sha: str, punt: Dict, preds: Sequence[np.ndarray]) -> None:
    base = ctx.salida / "experimentos" / f"{id_:03d}"
    np.savez(base.with_suffix(".npz"), **{f"p{i}": p for i, p in enumerate(preds)})
    base.with_suffix(".json").write_text(json.dumps({"id": id_, "sha256_12": sha[:12], **punt}, indent=2), encoding="utf-8")


def incumbente(ctx: Contexto) -> Tuple[Dict, List[np.ndarray]]:
    """``(result, predictions)`` of the incumbent: the last ledger row kept. The ledger is the only source of truth, and it is
    replaced atomically after the files of the experiment exist, so an interruption can never leave a mixed incumbent."""
    ids = [int(f["id"]) for f in leer_libro(ctx) if f["estado"] in ESTADOS_INCUMBENTE]
    if not ids:
        raise ErrorEvaluacion("todavia no hay incumbente: falta la linea base")
    base = ctx.salida / "experimentos" / f"{ids[-1]:03d}"
    mejor = json.loads(base.with_suffix(".json").read_text(encoding="utf-8"))
    with np.load(base.with_suffix(".npz")) as z:
        return mejor, [z[f"p{i}"] for i in range(len(mejor["por_fold"]))]


def _restaurar(ctx: Contexto) -> None:
    shutil.copyfile(ctx.salida / "experimentos" / f"{incumbente(ctx)[0]['id']:03d}.py", ctx.entrenar)


def correr(ctx: Contexto, descripcion: str, linea_base: bool = False) -> Dict:
    """Evaluates the current ``entrenar.py``; returns the ledger fields of the run. An interrupted run is logged as such and
    leaves ``entrenar.py`` untouched (it was not evaluated, so it can be retried)."""
    huella_base = verificar_bloqueo(ctx)
    with uso_exclusivo(ctx):
        cerrar_interrumpidas(ctx)
        try:
            return _correr(ctx, descripcion, linea_base, huella_base)
        finally:
            cerrar_interrumpidas(ctx)


def _correr(ctx: Contexto, descripcion: str, linea_base: bool, huella_base: str) -> Dict:
    filas = leer_libro(ctx)
    if linea_base:
        if filas:
            raise ErrorEvaluacion("el libro ya tiene filas: la linea base se evalua una sola vez")
    else:
        if not filas or filas[0]["estado"] != "linea_base":
            raise ErrorEvaluacion("falta la linea base: ejecute --linea-base primero")
        if presupuesto_restante(ctx) <= 0:
            raise ErrorPresupuesto(f"presupuesto agotado ({ctx.max_experimentos} experimentos): STOP")
    fuente = ctx.entrenar.read_bytes()
    violaciones = revisar_fuente(fuente.decode("utf-8"))
    if violaciones:
        raise ErrorGuardia("; ".join(violaciones))
    sha = hash_bytes(fuente)
    if linea_base and sha != huella_base:
        raise ErrorBloqueo("entrenar.py no es la linea base registrada al bloquear")
    if any(f["sha256_12"] == sha[:12] and f["estado"] != "interrumpida" for f in filas):
        raise ErrorDuplicado("este codigo ya fue evaluado (mismo hash)")

    id_ = len(filas)
    (ctx.salida / "experimentos").mkdir(parents=True, exist_ok=True)
    archivo = ctx.salida / "experimentos" / f"{id_:03d}.py"
    archivo.write_bytes(fuente)
    log = archivo.with_suffix(".log")
    log.write_bytes(b"")
    fila = {"id": str(id_), "sha256_12": sha[:12], "estado": "en_curso", "descripcion": _limpio(descripcion)}
    filas = [*filas, fila]
    _escribir_libro(ctx, filas)

    frame, sem = cargar_datos(ctx)
    folds = P.construir_folds(frame)
    ys = [frame.iloc[f.idx_valid]["y"].to_numpy() for f in folds]
    grupos = [frame.iloc[f.idx_valid]["grupo"].to_numpy() for f in folds]
    t0 = time.perf_counter()
    est, nota, preds = predecir_folds(ctx, archivo, frame, sem, folds, log)
    segundos = time.perf_counter() - t0
    final = {**fila, "segundos": f"{segundos:.1f}"}             # ``fila`` stays en_curso until the single final write

    if est != "ok":
        if linea_base:
            raise ErrorEvaluacion(f"la linea base no corrio ({est}: {nota}; {_tipo_excepcion(log)})")
        final.update({"estado": est, "nota": _limpio(nota)})
        _escribir_libro(ctx, [*filas[:-1], final])
        _restaurar(ctx)
        print(f"experimento {id_}: {est} ({_limpio(nota)})")
        if est == "falla" and _tipo_excepcion(log):
            print(f"  excepcion: {_tipo_excepcion(log)} (detalle en experimentos/{log.name})")
            for ln in _ubicacion(log):
                print(f"  | {ln}")
        return {"id": id_, "estado": est, "nota": nota, "segundos": segundos}

    punt = puntuar(ys, preds)
    res = {"id": id_, "ap_media": punt["ap_media"], "brier_media": punt["brier_media"], "eo_media": punt["eo_media"],
           "segundos": segundos}
    if linea_base:
        res.update({"estado": "linea_base", "nota": "", "delta_ap": None, "ic_lo": None, "ic_hi": None, "delta_brier": None})
    else:
        inc, p_inc = incumbente(ctx)
        bs = bootstrap_pareado(ys, grupos, preds, p_inc, ctx.n_boot)
        d_ap, d_br = punt["ap_media"] - inc["ap_media"], punt["brier_media"] - inc["brier_media"]
        dec, nota = decidir(bs["ic_lo"], bs["ic_hi"], d_br, bs["brier_ic_hi"], punt["eo_media"], inc["eo_media"])
        res.update({"estado": dec, "nota": nota, "delta_ap": d_ap, "ic_lo": bs["ic_lo"], "ic_hi": bs["ic_hi"], "delta_brier": d_br})
    final.update({"estado": res["estado"], "nota": res["nota"], "ap_media": _fmt(res["ap_media"]), "delta_ap": _fmt(res["delta_ap"]),
                  "ic_lo": _fmt(res["ic_lo"]), "ic_hi": _fmt(res["ic_hi"]), "brier_media": _fmt(res["brier_media"]),
                  "delta_brier": _fmt(res["delta_brier"]), "eo_media": _fmt(res["eo_media"])})
    _guardar_resultado(ctx, id_, sha, punt, preds)
    _escribir_libro(ctx, [*filas[:-1], final])                  # the commit point: atomic replace of the ledger
    _restaurar(ctx)                                             # entrenar.py = archived source of the incumbent, kept or not
    _imprimir(res, punt, folds)
    return res


def _imprimir(res: Dict, punt: Dict, folds: Sequence[P.Fold]) -> None:
    print(f"experimento {res['id']}: {res['estado']}" + (f" ({res['nota']})" if res["nota"] else ""))
    print(f"  ap_media={res['ap_media']:.4f}  brier_media={res['brier_media']:.4f}  |ln E/O| medio={res['eo_media']:.4f}")
    if res["delta_ap"] is not None:
        print(f"  delta_ap={res['delta_ap']:+.4f}  IC95=[{res['ic_lo']:+.4f}, {res['ic_hi']:+.4f}]  delta_brier={res['delta_brier']:+.5f}")
    for f, m in zip(folds, punt["por_fold"]):
        print(f"  fold {f.valor}: ap={m['ap']:.4f} brier={m['brier']:.4f} |ln E/O|={m['eo']:.4f}")


# ---------------------------------------------------------------------------------------------
# smoke test and status
# ---------------------------------------------------------------------------------------------
def humo(ctx: Contexto) -> bool:
    """Runs ``entrenar.py`` end to end on synthetic data and checks the contract. Writes nothing to the ledger, prints no metric."""
    violaciones = revisar_fuente(ctx.entrenar.read_text(encoding="utf-8"))
    if violaciones:
        raise ErrorGuardia("; ".join(violaciones))
    frame, sem = S.generar_congelado(n_por_cohorte=ctx.n_humo, semilla=0, k=ctx.k_humo)
    folds = P.construir_folds(frame)
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "humo.log"
        est, nota, _ = predecir_folds(ctx, ctx.entrenar, frame, sem, folds, log)
        if est != "ok":
            raise ErrorEvaluacion(f"humo: {est} ({nota}) {_tipo_excepcion(log)}\n" + "\n".join(_ultimas_lineas(log)))
    print(f"humo: ok ({len(folds)} folds, datos sinteticos, contrato cumplido)")
    return True


def estado(ctx: Contexto) -> None:
    filas = leer_libro(ctx)
    usados = experimentos_usados(ctx)
    cuentas = {e: sum(1 for f in filas if f["estado"] == e) for e in ESTADOS_QUE_CUENTAN}
    print(f"experimentos usados: {usados}/{ctx.max_experimentos}   presupuesto restante: {presupuesto_restante(ctx)}")
    print("  " + "  ".join(f"{e}={n}" for e, n in cuentas.items()))
    if any(f["estado"] in ESTADOS_INCUMBENTE for f in filas):
        mejor, _ = incumbente(ctx)
        print(f"incumbente: experimento {mejor['id']}  ap_media={mejor['ap_media']:.4f}  brier_media={mejor['brier_media']:.4f}")
    print(f"conserva esperados por azar con un modelo sin efecto: {0.025 * usados:.2f} hasta ahora, "
          f"{0.025 * ctx.max_experimentos:.2f} con el presupuesto completo (cota superior: IC95 bilateral, un lado 2,5 %)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Evaluador bloqueado del piloto T1")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--bloquear", action="store_true")
    g.add_argument("--linea-base", action="store_true")
    g.add_argument("--experimento", metavar="DESCRIPCION")
    g.add_argument("--humo", action="store_true")
    g.add_argument("--estado", action="store_true")
    args = ap.parse_args(argv)
    ctx = Contexto()
    try:
        if args.bloquear:
            print(f"bloqueados {len(bloquear(ctx))} archivos")
        elif args.linea_base:
            correr(ctx, "linea base", linea_base=True)
        elif args.experimento is not None:
            correr(ctx, args.experimento)
        elif args.humo:
            humo(ctx)
        else:
            estado(ctx)
    except ErrorEvaluacion as e:
        print(f"RECHAZADO ({type(e).__name__}): {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
