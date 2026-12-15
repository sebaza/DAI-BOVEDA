"""DAI Quantum D144: the LLM call (``asistente_llm``, with a fake client: no real API, no billed call) and the endpoints
``GET`` / ``POST /simulador/quantum/asistente``: access, availability, the exact request sent to the provider, refusal / cut-off / network / invalid
answers, and that neither the key, the provider's own message nor the user's text ever reaches a response or a log."""
from __future__ import annotations

import json
import logging
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from app.config import get_settings
from app.services import costos
from app.services.simulador import asistente_llm
from app.services.simulador.quantum import datos, sugerencias
from tests.test_quantum_api import _h, api, estado, hacer_finanzas, repo_esc, AJENO, LECTOR, SOLO_NEURAL  # noqa: F401 - fixtures

RUTA = "/simulador/quantum/asistente"
CLAVE = "sk-ant-CLAVE-SECRETA-123"
MENSAJE_PROVEEDOR = "mensaje-crudo-del-proveedor-XYZ"
UCN = {"tipo": "ucn", "valores": []}
TEXTO = "una reducción de 30 % en la gratuidad, textoUnico987"


def cuerpo(texto=TEXTO, vista=None, horizonte=5, previos=(), propuesta=None) -> dict:
    return {"texto": texto, "alcance_vista": vista or UCN, "horizonte_anios": horizonte, "textos_previos": list(previos), "propuesta": propuesta}


def cruda_ok() -> dict:
    return {"nombre": "Menos gratuidad", "resumen": "Baja la cobertura de gratuidad.", "sin_variable": [{"frase": "el clima", "motivo": "Sin relación."}],
            "sugerencias": [{"tipo": "cobertura_gratuidad", "origen": "dicho", "frase": "reducción de 30 % en la gratuidad", "porque": "Lo pidió el texto.",
                             "alternativa": None, "valor": -30, "unidad": "pp", "relativo": True, "alcance": UCN, "aplicacion": {"modo": "inmediata", "desde": None, "hasta": None}}]}


def respuesta(cruda=None, stop="end_turn", texto=None, bloques=None):
    contenido = bloques if bloques is not None else [SimpleNamespace(type="thinking", thinking="..."),
                                                     SimpleNamespace(type="text", text=texto if texto is not None else json.dumps(cruda_ok() if cruda is None else cruda))]
    return SimpleNamespace(stop_reason=stop, content=contenido, usage=SimpleNamespace(input_tokens=1200, output_tokens=300, cache_read_input_tokens=900,
                                                                                          cache_creation_input_tokens=0))


class Falso:
    """Stands in for ``anthropic.Anthropic``: records the constructor and ``beta.messages.create`` calls and answers (or raises) what the test says."""

    instancias: list = []
    salida: object = None

    def __init__(self, **kw):
        self.kw = kw
        self.llamadas: list = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._crear))
        Falso.instancias.append(self)

    def _crear(self, **kw):
        self.llamadas.append(kw)
        if isinstance(Falso.salida, BaseException):
            raise Falso.salida
        return Falso.salida if Falso.salida is not None else respuesta()


@pytest.fixture(autouse=True)
def _sin_historia(monkeypatch):
    monkeypatch.setattr(datos, "historia_finanzas", lambda conn: None)


@pytest.fixture()
def falso(monkeypatch):
    Falso.instancias, Falso.salida = [], None
    monkeypatch.setattr(anthropic, "Anthropic", Falso)
    return Falso


@pytest.fixture()
def con_clave(monkeypatch, estado):
    monkeypatch.setattr(get_settings(), "anthropic_api_key", CLAVE)
    monkeypatch.setattr(get_settings(), "quantum_asistente_modelo", "")
    estado["finanzas"] = hacer_finanzas(estado["paquetes"]["v1"])
    return estado


def post(api, cuerpo_, email=LECTOR):
    return api.post(RUTA, json=cuerpo_, headers=_h(email))


def _error(clase, estatus=None):
    peticion = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    if clase in (anthropic.APITimeoutError,):
        return clase(request=peticion)
    if clase is anthropic.APIConnectionError:
        return clase(message=f"{MENSAJE_PROVEEDOR} {CLAVE}", request=peticion)
    return clase(message=f"{MENSAJE_PROVEEDOR} {CLAVE}", response=httpx.Response(estatus, request=peticion), body={"error": MENSAJE_PROVEEDOR})


# --------------------------------------------------------------------------- #
# Access and availability
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("metodo", ["get", "post"])
def test_requires_module_access(api, falso, con_clave, metodo):
    kw = {"json": cuerpo()} if metodo == "post" else {}
    assert getattr(api, metodo)(RUTA, **kw).status_code == 401
    for correo in (AJENO, SOLO_NEURAL):
        assert getattr(api, metodo)(RUTA, headers=_h(correo), **kw).status_code == 403
    assert falso.instancias == []


def test_availability_follows_the_key_and_never_shows_it(api, monkeypatch):
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "")
    r = api.get(RUTA, headers=_h(LECTOR))
    assert r.status_code == 200 and r.json() == {"disponible": False}
    monkeypatch.setattr(get_settings(), "anthropic_api_key", CLAVE)
    r = api.get(RUTA, headers=_h(LECTOR))
    assert r.json() == {"disponible": True} and CLAVE not in r.text


RUTA_CONTEXTO = RUTA + "/contexto"


def test_context_document_follows_the_module_access(api, estado):
    assert api.get(RUTA_CONTEXTO).status_code == 401
    for correo in (AJENO, SOLO_NEURAL):
        assert api.get(RUTA_CONTEXTO, headers=_h(correo)).status_code == 403
    assert api.get(RUTA_CONTEXTO, headers=_h(LECTOR)).status_code == 200


def test_context_document_needs_no_key_is_never_audited_and_never_carries_the_costs(api, monkeypatch, estado, repo_esc, falso):
    from tests.test_quantum_costos import costos_de_prueba

    monkeypatch.setattr(get_settings(), "anthropic_api_key", "")
    estado["finanzas"] = hacer_finanzas(estado["paquetes"]["v1"])
    estado["costos"] = costos_de_prueba(estado["paquetes"]["v1"])
    r = api.get(RUTA_CONTEXTO, headers=_h(LECTOR))
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/json")
    doc = r.json()
    assert doc["formato"] == 1 and doc["version_datos"] == "v1" and doc["encabezado"] == sugerencias.ENCABEZADO_MENSAJE and doc["historia_finanzas"] is None
    assert doc["instrucciones"].startswith(sugerencias.INSTRUCCIONES) and "planta_academica" not in r.text and "honorarios_hora" not in r.text
    assert "arancel" in doc["esquema"]["properties"]["sugerencias"]["items"]["properties"]["tipo"]["enum"]
    assert falso.instancias == [] and api.get("/simulador/quantum/escenarios", headers=_h(LECTOR)).json() == []


def test_context_document_and_package_carry_the_same_data_version(api, estado):
    paquete = api.get("/simulador/quantum/paquete", headers=_h(LECTOR)).json()
    assert api.get(RUTA_CONTEXTO, headers=_h(LECTOR)).json()["version_datos"] == paquete["version_datos"]


def test_without_a_key_post_is_503_with_a_fixed_message(api, monkeypatch, falso):
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "")
    r = post(api, cuerpo())
    assert r.status_code == 503 and r.json()["detail"] == asistente_llm.MSG_SIN_CLAVE and falso.instancias == []


# --------------------------------------------------------------------------- #
# Happy path and the request sent to the provider
# --------------------------------------------------------------------------- #
def test_post_returns_the_validated_proposal_with_the_arithmetic_done_by_the_server(api, con_clave, falso, caplog):
    caplog.set_level(logging.DEBUG)
    r = post(api, cuerpo())
    assert r.status_code == 200, r.text
    j = r.json()
    assert set(j) == {"nombre", "resumen", "sugerencias", "sin_variable", "conflicto", "modelo"}
    assert j["nombre"] == "Menos gratuidad" and j["modelo"] == "claude-opus-5-5" and j["conflicto"] is None
    s = j["sugerencias"][0]
    assert s["id"] == "s1" and s["relativo"] is True and s["valor_pedido"] == -30 and s["base"] == pytest.approx(40.0) and s["valor"] == -12.0
    assert s["resultante"] == pytest.approx(28.0) and s["problema"] is None and s["codigo_problema"] is None and s["carreras"] == 3
    assert set(s) == {"id", "tipo", "origen", "frase", "porque", "alternativa", "valor", "unidad", "alcance", "aplicacion", "valor_pedido", "relativo", "base",
                      "resultante", "problema", "codigo_problema", "carreras", "con_historia"}
    assert j["sin_variable"] == [{"frase": "el clima", "motivo": "Sin relación."}]
    assert CLAVE not in r.text and CLAVE not in caplog.text and "textoUnico987" not in caplog.text


def test_the_exact_call_made_to_the_provider(api, con_clave, falso):
    post(api, cuerpo(previos=["antes"]))
    (cliente,) = falso.instancias
    assert cliente.kw == {"api_key": CLAVE, "timeout": 90.0, "max_retries": 1}
    (llamada,) = cliente.llamadas
    assert llamada["model"] == "claude-opus-5-5" and llamada["max_tokens"] == 16000
    assert llamada["betas"] == ["server-side-fallback-2026-07-01"] and llamada["fallbacks"] == "default"
    assert llamada["output_config"]["effort"] == "medium"
    fmt = llamada["output_config"]["format"]
    assert fmt["type"] == "json_schema" and fmt["schema"] is sugerencias.ESQUEMA
    assert "temperature" not in llamada and "thinking" not in llamada
    (sistema,) = llamada["system"]
    assert sistema["type"] == "text" and sistema["cache_control"] == {"type": "ephemeral"} and sistema["text"].startswith(sugerencias.INSTRUCCIONES)
    (mensaje,) = llamada["messages"]
    assert mensaje["role"] == "user" and "textoUnico987" in mensaje["content"] and "antes" in mensaje["content"]
    assert "textoUnico987" not in sistema["text"] and CLAVE not in sistema["text"] + mensaje["content"]
    for prohibido in ("3000000", "NO-DEBE-SALIR", "persona_key"):
        assert prohibido not in sistema["text"] + mensaje["content"]


def test_a_model_without_fallback_support_is_called_without_it(api, con_clave, falso, monkeypatch):
    monkeypatch.setattr(get_settings(), "quantum_asistente_modelo", "claude-haiku-5-5")
    assert post(api, cuerpo()).json()["modelo"] == "claude-haiku-5-5"
    llamada = falso.instancias[0].llamadas[0]
    assert llamada["model"] == "claude-haiku-5-5" and "betas" not in llamada and "fallbacks" not in llamada


def test_usage_is_registered_without_the_text(api, con_clave, falso, monkeypatch):
    registros = []
    monkeypatch.setattr(asistente_llm, "registrar_uso_llm", lambda *a, **k: registros.append((a, k)))
    post(api, cuerpo())
    ((args, _),) = registros
    assert args[0] == "claude-opus-5-5" and args[1] == "quantum_asistente"
    assert args[2] == {"input_tokens": 1200, "output_tokens": 300, "cache_read_input_tokens": 900, "cache_creation_input_tokens": 0}
    assert "textoUnico987" not in repr(registros)


def test_a_follow_up_sends_the_current_proposal_back(api, con_clave, falso):
    primera = post(api, cuerpo()).json()
    post(api, cuerpo("sube menos", previos=[TEXTO], propuesta=primera))
    contenido = falso.instancias[1].llamadas[0]["messages"][0]["content"]
    assert "propuesta_vigente" in contenido and "Lo pidió el texto." in contenido and "sube menos" in contenido


# --------------------------------------------------------------------------- #
# Validation of the request, before paying
# --------------------------------------------------------------------------- #
def test_view_scope_is_validated_before_the_call_is_made(api, con_clave, falso):
    r = post(api, cuerpo(vista={"tipo": "carreras", "valores": ["NOPE"]}))
    assert r.status_code == 422 and r.json()["detail"]["campo"] == "alcance_vista" and falso.instancias == []


@pytest.mark.parametrize("malo", [cuerpo(texto="   "), cuerpo(texto="x" * 1001), cuerpo(previos=["a"] * 10), cuerpo(horizonte=4)])
def test_invalid_requests_are_422_and_never_reach_the_provider(api, con_clave, falso, malo):
    assert post(api, malo).status_code == 422 and falso.instancias == []


# --------------------------------------------------------------------------- #
# Failures: fixed messages, no leaks
# --------------------------------------------------------------------------- #
CASOS = [(anthropic.AuthenticationError, 401, asistente_llm.MSG_CONFIGURACION), (anthropic.PermissionDeniedError, 403, asistente_llm.MSG_CONFIGURACION),
         (anthropic.RateLimitError, 429, asistente_llm.MSG_LIMITE), (anthropic.APITimeoutError, None, asistente_llm.MSG_TIMEOUT),
         (anthropic.APIConnectionError, None, asistente_llm.MSG_CONEXION), (anthropic.InternalServerError, 500, asistente_llm.MSG_CONEXION),
         (anthropic.BadRequestError, 400, asistente_llm.MSG_CONEXION)]


@pytest.mark.parametrize("clase,estatus,mensaje", CASOS)
def test_provider_errors_are_503_with_a_fixed_message_and_leak_nothing(api, con_clave, falso, caplog, clase, estatus, mensaje):
    caplog.set_level(logging.DEBUG)
    falso.salida = _error(clase, estatus)
    r = post(api, cuerpo())
    assert r.status_code == 503 and r.json()["detail"] == mensaje
    for secreto in (CLAVE, MENSAJE_PROVEEDOR, "textoUnico987"):
        assert secreto not in r.text and secreto not in caplog.text
    assert clase.__name__ in caplog.text  # only the class name is logged


def test_a_refusal_is_422_on_the_text_field(api, con_clave, falso):
    falso.salida = respuesta(stop="refusal", bloques=[])
    r = post(api, cuerpo())
    assert r.status_code == 422 and r.json()["detail"] == {"campo": "texto", "mensaje": asistente_llm.MSG_RECHAZO}


@pytest.mark.parametrize("mala", [respuesta(stop="max_tokens", texto='{"nombre": "cortado'), respuesta(texto="no es json"), respuesta(texto="[1, 2]"),
                                  respuesta(bloques=[SimpleNamespace(type="thinking", thinking="x")]), respuesta(texto="")])
def test_cut_off_or_unreadable_answers_are_503_and_register_no_usage(api, con_clave, falso, monkeypatch, mala):
    registros = []
    monkeypatch.setattr(asistente_llm, "registrar_uso_llm", lambda *a, **k: registros.append(a))
    falso.salida = mala
    r = post(api, cuerpo())
    assert r.status_code == 503 and r.json()["detail"] == asistente_llm.MSG_ILEGIBLE and registros == []


def test_a_valid_json_that_is_not_what_we_asked_degrades_to_an_empty_proposal(api, con_clave, falso):
    falso.salida = respuesta(cruda={"cualquier": "cosa"})
    j = post(api, cuerpo()).json()
    assert j["sugerencias"] == [] and j["nombre"] == sugerencias.NOMBRE_POR_DEFECTO


def test_the_text_block_is_picked_by_type_not_by_position(api, con_clave, falso):
    falso.salida = respuesta(bloques=[SimpleNamespace(type="thinking", thinking="x"), SimpleNamespace(type="fallback"),
                                      SimpleNamespace(type="text", text=json.dumps(cruda_ok()))])
    assert post(api, cuerpo()).status_code == 200


def test_the_assistant_never_touches_the_scenarios_or_the_audit(api, con_clave, falso, repo_esc):
    post(api, cuerpo())
    assert api.get("/simulador/quantum/escenarios", headers=_h(LECTOR)).json() == []


# --------------------------------------------------------------------------- #
# Prices
# --------------------------------------------------------------------------- #
def test_new_models_have_their_own_price_and_the_exact_name_wins_over_the_prefix():
    assert costos.precios_para_modelo("claude-opus-5-5") == {"input_usd_por_millon": 4.0, "output_usd_por_millon": 20.0}
    assert costos.precios_para_modelo("claude-sonnet-5-5") == {"input_usd_por_millon": 2.0, "output_usd_por_millon": 10.0}
    assert costos.precios_para_modelo("claude-haiku-5-5") == {"input_usd_por_millon": 0.1, "output_usd_por_millon": 0.5}
    # the older rows are untouched
    assert costos.precios_para_modelo("claude-opus-5")["input_usd_por_millon"] == 5.0
    assert costos.precios_para_modelo("claude-sonnet-5")["input_usd_por_millon"] == 3.0
    assert costos.precios_para_modelo("claude-haiku-4-5")["input_usd_por_millon"] == 1.0
    # a dated variant of the new model still matches its own row first
    assert costos.precios_para_modelo("claude-opus-5-5-20270101")["input_usd_por_millon"] == 4.0
