// Código Python que el worker ejecuta dentro de Pyodide: carga el paquete de datos con el mismo núcleo del backend (nucleo / serializacion) y expone
// `despachar(tipo, carga_json)`, que devuelve siempre un texto JSON `{"ok": true, "datos": ...}` o `{"ok": false, "error": {codigo, mensaje, campo?}}`.
// Aparte para poder ejecutarlo con CPython en las pruebas de humo. Sin acentos graves ni «${» (va en una plantilla de texto).
export const PYTHON_MOTOR = String.raw`
import json, os, sys

from pydantic import ValidationError

# Sin hilos: Pyodide no los tiene y el motor calcula igual (mismos resultados, sin ThreadPoolExecutor).
os.environ["QUANTUM_HILOS"] = "1"
if "/quantum" not in sys.path:
    sys.path.insert(0, "/quantum")

from app.services.simulador.quantum import nucleo, serializacion
from app.services.simulador.quantum.motor import VERSION_MOTOR
from app.services.simulador.quantum.palancas import ErrorPalanca, Escenario
from app.services.simulador.quantum.schemas import SolicitudBarrido

_MSG_PAQUETE = "El paquete de datos no corresponde a esta versión del motor."
_MSG_MOTOR = "El motor de proyección no pudo completar el cálculo."
_insumos = None


def _salida(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _error(codigo, mensaje, campo=None):
    e = {"codigo": codigo, "mensaje": mensaje}
    if campo is not None:
        e["campo"] = campo
    return _salida({"ok": False, "error": e})


def iniciar(ruta):
    """Carga el paquete JSON de la ruta (y lo borra del sistema de archivos virtual). Devuelve las versiones o el error."""
    global _insumos
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            doc = json.load(f)
        os.remove(ruta)
        _insumos = serializacion.insumos_de_json(doc)
        return _salida({"ok": True, "datos": {"datos": _insumos.version_datos, "motor": VERSION_MOTOR}})
    except serializacion.PaqueteIncompatible:
        return _error("paquete", _MSG_PAQUETE)
    except Exception:
        return _error("motor", _MSG_MOTOR)


def _ejecutar(carga):
    esc = Escenario.model_validate(carga["escenario"])
    vac = carga.get("vacantes_d131")
    r = nucleo.ejecutar(_insumos, esc, vacantes_d131=vac, d131_vigente=False)
    return esc, vac, r


def despachar(tipo, carga_json):
    try:
        carga = json.loads(carga_json) if carga_json else {}
        if tipo == "base":
            datos = nucleo.base(_insumos, carga["tipo"], carga["valor"]).model_dump(mode="json")
        elif tipo == "validacion":
            datos = nucleo.validacion(_insumos).model_dump(mode="json")
        elif tipo == "ejecutar":
            datos = _ejecutar(carga)[2].model_dump(mode="json")
        elif tipo == "barrido":
            datos = nucleo.barrido(_insumos, SolicitudBarrido.model_validate(carga)).model_dump(mode="json")
        elif tipo == "exportar_csv":
            esc, _, r = _ejecutar(carga)
            datos = nucleo.exportar_csv(esc, r)
        elif tipo == "exportar_json":
            esc, vac, r = _ejecutar(carga)
            datos = nucleo.exportar_json(esc, r, vac)
        else:
            return _error("motor", _MSG_MOTOR)
        return _salida({"ok": True, "datos": datos})
    except ErrorPalanca as e:
        return _error("palanca", e.mensaje, e.campo)
    except ValidationError:
        return _error("palanca", "El escenario no es válido.", "escenario")
    except Exception:
        return _error("motor", _MSG_MOTOR)
`;
