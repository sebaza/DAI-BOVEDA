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

from app.services.simulador.quantum import nucleo, serializacion, sugerencias
from app.services.simulador.quantum.motor import VERSION_MOTOR
from app.services.simulador.quantum.palancas import ErrorPalanca, Escenario
from app.services.simulador.quantum.schemas import SolicitudBarrido
from app.services.simulador.quantum.sugerencias import SolicitudAsistente

_MSG_PAQUETE = "El paquete de datos no corresponde a esta versión del motor."
_MSG_MOTOR = "El motor de proyección no pudo completar el cálculo."
_MSG_SOLICITUD = {
    "texto": "El texto debe tener entre 1 y 1000 caracteres.",
    "textos_previos": "Hay demasiados textos anteriores o alguno es demasiado largo. Empiece una descripción nueva.",
    "propuesta": "La propuesta actual no es válida. Genere una nueva a partir del texto.",
    "alcance_vista": "El alcance de la vista no es válido.",
    "horizonte_anios": "El horizonte de la vista no es válido.",
    "solicitud": "La solicitud al asistente no es válida.",
}


class _SolicitudInvalida(Exception):
    def __init__(self, campo, mensaje):
        super().__init__(mensaje)
        self.campo = campo
        self.mensaje = mensaje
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


def _solicitud_asistente(carga):
    """La solicitud del asistente de texto. Si no es valida, el error dice que falla (el texto, los textos anteriores, la propuesta) y no
    «El escenario no es valido»."""
    try:
        return SolicitudAsistente.model_validate(carga["solicitud"])
    except (ValidationError, KeyError, TypeError) as e:
        campo = str(e.errors()[0]["loc"][0]) if isinstance(e, ValidationError) and e.errors() and e.errors()[0]["loc"] else "solicitud"
        if campo not in _MSG_SOLICITUD:
            campo = "solicitud"
        raise _SolicitudInvalida(campo, _MSG_SOLICITUD[campo])


def _ordenado(obj):
    """El mismo objeto con las claves ordenadas (como las lee el modelo en el servidor local) y sin tipos que JSON no tenga."""
    return json.loads(json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False))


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
        elif tipo == "asistente_mensaje":
            sol = _solicitud_asistente(carga)
            datos = {"version_datos": _insumos.version_datos, "mensaje": _ordenado(sugerencias.mensaje_usuario(_insumos, sol, carga.get("historia_finanzas")))}
        elif tipo == "asistente_propuesta":
            sol = _solicitud_asistente(carga)
            propuesta = sugerencias.resolver_propuesta(_insumos, sol, carga.get("respuesta"), carga.get("historia_finanzas"))
            modelo = carga.get("modelo")
            if isinstance(modelo, str) and modelo.strip():
                propuesta = propuesta.model_copy(update={"modelo": modelo.strip()[:80]})
            datos = propuesta.model_dump(mode="json")
        else:
            return _error("motor", _MSG_MOTOR)
        return _salida({"ok": True, "datos": datos})
    except _SolicitudInvalida as e:
        return _error("palanca", e.mensaje, e.campo)
    except ErrorPalanca as e:
        return _error("palanca", e.mensaje, e.campo)
    except ValidationError:
        return _error("palanca", "El escenario no es válido.", "escenario")
    except Exception:
        return _error("motor", _MSG_MOTOR)
`;
