"""Quantum staff layer (D158): xlsx reading, classification, aggregation and allocation of JCE. Every figure here is invented."""
import zipfile
from datetime import datetime, timezone

import pytest

from evaluation import quantum_costos_cruce as CR
from evaluation import quantum_docentes as QD
from pipelines.marts import quantum_costos as MC
from pipelines.marts.quantum_tasas import claves_de_persona

AHORA = datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc)
F1, F2 = "Facultad Uno", "Facultad Dos"
FAC = {"A": F1, "B": F1, "C": F2}
CRUCE_PROPIO = (F1, "Departamento Mat")


def fila(sede="Antofagasta", rut="1", unidad="Departamento de Fisica", contrato="INDEFINIDO", jce="1", year="2026"):
    return {"sede": sede, "rut": rut, "unidad": unidad, "tipo_contrato": contrato, "jce": jce, "year": year}


def _celda(ref, valor, tipo):
    if tipo == "inline":
        return f'<c r="{ref}" t="inlineStr"><is><t>{valor}</t></is></c>'
    if tipo == "s":
        return f'<c r="{ref}" t="s"><v>{valor}</v></c>'
    return f'<c r="{ref}"><v>{valor}</v></c>'


def escribir_xlsx(ruta, hoja_filas, compartidas=None):
    """Minimal workbook: sheet ``otra`` first, then ``academicos_f``. ``hoja_filas``: list of rows of ``(valor, tipo)`` (None = empty cell)."""
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    filas_xml = ""
    for i, fila_ in enumerate(hoja_filas, 1):
        celdas = "".join(_celda(f"{chr(65 + j)}{i}", v, t) for j, c in enumerate(fila_) if c is not None for v, t in [c])
        filas_xml += f'<row r="{i}">{celdas}</row>'
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {ns}><sheets><sheet name="otra" sheetId="1" r:id="rId1"/><sheet name="academicos_f" sheetId="2" r:id="rId2"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {ns}><sheetData><row r="1"><c r="A1"><v>9</v></c></row></sheetData></worksheet>')
        z.writestr("xl/worksheets/sheet2.xml", f'<worksheet {ns}><sheetData>{filas_xml}</sheetData></worksheet>')
        if compartidas:
            z.writestr("xl/sharedStrings.xml", f'<sst {ns}>' + "".join(f"<si><t>{t}</t></si>" for t in compartidas) + "</sst>")


def test_lee_cadenas_compartidas_en_linea_y_numeros_ubicando_columnas_por_cabecera(tmp_path):
    ruta = tmp_path / "x.xlsx"
    escribir_xlsx(ruta, [
        [("otra", "inline"), ("sede", "inline"), ("jce", "inline")],            # B and C: the header decides, not the position
        [None, (0, "s"), ("0.5", "n")],
        [("x", "inline"), ("Coquimbo", "inline"), None],
    ], compartidas=["Antofagasta"])
    assert QD.filas_hoja(ruta) == [{"sede": "Antofagasta", "jce": "0.5"}, {"otra": "x", "sede": "Coquimbo"}]


def test_hoja_inexistente_es_error(tmp_path):
    ruta = tmp_path / "x.xlsx"
    escribir_xlsx(ruta, [[("sede", "inline")]])
    with pytest.raises(ValueError, match="no_existe"):
        QD.filas_hoja(ruta, "no_existe")


def test_extraer_separa_planta_honorarios_y_excluye_sin_contrato():
    d = QD.extraer([
        fila(rut="1", jce="1.0"),
        fila(rut="1", jce="0.5", contrato="PLAZO FIJO"),               # same person, second contract: one person, JCE adds up
        fila(rut="2", sede="San Pedro de Atacama", unidad="Instituto Investigaciones Arqueologicas y Museo", jce="0.25"),
        fila(rut="3", sede="Coquimbo", unidad="Escuela de Ingenieria", jce="2"),
        fila(rut="4", contrato="HONORARIO", jce="0.1", unidad="Unidad inventada solo hora"),
        fila(rut="5", contrato="", jce="0.4"),
    ])
    assert (d["anio"], d["personas"], d["personas_hora"], d["excluidas"]) == (2026, 3, 1, 1)
    assert d["jce"] == pytest.approx(3.75) and d["jce_hora"] == pytest.approx(0.1)
    assert d["por_sede"] == {"Antofagasta": pytest.approx(1.75), "Coquimbo": pytest.approx(2.0)}   # San Pedro belongs to Antofagasta
    assert all(set(s) == {"unidad", "seccion", "sede", "jce"} for s in d["secciones"])
    assert "rut" not in str(d)


def test_unidad_con_planta_sin_mapear_es_error_que_la_nombra():
    with pytest.raises(ValueError, match="Unidad Fantasma"):
        QD.extraer([fila(unidad="Unidad Fantasma")])


def test_varios_anios_o_sede_desconocida_son_error():
    with pytest.raises(ValueError, match="one year"):
        QD.extraer([fila(year="2025"), fila(year="2026")])
    with pytest.raises(ValueError, match="sede"):
        QD.extraer([fila(sede="Marte")])


def test_clasifica_facultades_y_el_instituto_de_politicas_por_sede():
    assert QD.clasificar("Facultad de Medicina", "Coquimbo") == (CR.FMEDICINA, CR.FMEDICINA)
    assert QD.clasificar("Instituto de Politicas Publicas", "Antofagasta") == (CR.IPP_A, CR.IPP_A)
    assert QD.clasificar("Instituto de Politicas Publicas", "Coquimbo") == (CR.IPP_C, CR.IPP_C)


def test_toda_unidad_de_la_tabla_cae_en_un_par_del_cruce_o_en_una_unidad_propia():
    pares = {(CR.normalizar(u), CR.normalizar(s)) for u, s in CR.CRUCE.values()}
    for k, (u, s) in QD.UNIDADES.items():
        assert CR.normalizar(u) == CR.normalizar(s) or (CR.normalizar(u), CR.normalizar(s)) in pares, k


def ins(cod, depto, n=10, creditos=100.0, anio=2025):
    return {"cod_carrera": cod, "departamento": depto, "anio": str(anio), "n_estudiantes": n, "n_intentos": 20, "creditos": creditos, "n_con_creditos": 20}


def docentes(secciones, **extra):
    return {"anio": 2026, "personas": 3, "jce": sum(s["jce"] for s in secciones), "personas_hora": 2, "jce_hora": 0.5, "excluidas": 0,
            "por_sede": {"Antofagasta": sum(s["jce"] for s in secciones), "Coquimbo": 0.0}, "secciones": secciones, **extra}


def test_asignar_reparte_por_creditos_y_la_suma_cierra(monkeypatch):
    monkeypatch.setitem(CR.CRUCE, "depto mat", CRUCE_PROPIO)
    d = docentes([{"unidad": F1, "seccion": "Departamento Mat", "sede": "Antofagasta", "jce": 10.0},
                  {"unidad": "Instituto Suelto", "seccion": "Instituto Suelto", "sede": "Antofagasta", "jce": 1.0}])
    a = QD.asignar(d, [ins("A", "Depto Mat", creditos=300.0), ins("B", "Depto Mat", creditos=100.0)], [], FAC, ["A", "B", "C"])
    assert a["jce"] == {"A": pytest.approx(7.5), "B": pytest.approx(2.5), "C": 0.0}
    assert a["buckets"]["sin_repartir"] == pytest.approx(1.0)
    assert a["asignado"] + sum(a["buckets"].values()) == pytest.approx(a["total"]) == pytest.approx(11.0)


def test_asignar_no_escribe_si_menos_del_80_por_ciento_llega_a_carreras(monkeypatch):
    monkeypatch.setitem(CR.CRUCE, "depto mat", CRUCE_PROPIO)
    d = docentes([{"unidad": F1, "seccion": "Departamento Mat", "sede": "Antofagasta", "jce": 5.0},
                  {"unidad": "Instituto Suelto", "seccion": "Instituto Suelto", "sede": "Antofagasta", "jce": 5.0}])
    with pytest.raises(ValueError, match="50.0 %"):
        QD.asignar(d, [ins("A", "Depto Mat")], [], FAC, ["A", "B", "C"])


def test_aplicar_agrega_jce_y_meta_y_copia_el_resto_en_una_version_nueva():
    doc = {"meta": {"version_datos": "viejo", "anio_base": 2024, "totales": {"planta": 1.0}}, "programas": [
        {"cod_programa": "A", "facultad": F1, "planta": 5.0, "n_base": 30}, {"cod_programa": "C", "facultad": F2, "planta": 2.0, "n_base": 10}]}
    d = docentes([{"unidad": F1, "seccion": "x", "sede": "Antofagasta", "jce": 4.0}])
    nuevo = QD.aplicar(doc, d, {"jce": {"A": 4.0}}, ahora=AHORA)
    assert nuevo["meta"]["version_datos"] != "viejo" and doc["meta"]["version_datos"] == "viejo"
    assert nuevo["meta"]["totales"] == {"planta": 1.0} and nuevo["meta"]["anio_base"] == 2024
    assert nuevo["meta"]["docentes"] == {"anio": 2026, "anio_pesos": 2025, "personas": 3, "jce": 4.0, "personas_hora": 2, "jce_hora": 0.5,
                                         "por_sede": {"Antofagasta": 4.0, "Coquimbo": 0.0}}
    assert [(p["cod_programa"], p["jce"], p["planta"], p["n_base"]) for p in nuevo["programas"]] == [("A", 4.0, 5.0, 30), ("C", 0.0, 2.0, 10)]
    assert "jce" not in doc["programas"][0]


def test_el_documento_con_docentes_pasa_el_filtro_de_personas_y_una_llave_rut_no():
    doc = QD.aplicar({"meta": {"version_datos": "v"}, "programas": [{"cod_programa": "A", "facultad": F1}]}, docentes([]), {"jce": {}}, ahora=AHORA)
    assert claves_de_persona(doc) == []
    assert [f[1] for f in MC.filas(doc)] == ["meta", "A"]
    doc["meta"]["docentes"]["rut"] = "1-9"
    assert claves_de_persona(doc) == ["rut"]


def test_el_informe_muestra_jce_por_facultad_y_lo_no_asignado():
    doc = {"meta": {"version_datos": "v"}, "programas": [{"cod_programa": "A", "facultad": F1, "jce": 7.5}, {"cod_programa": "C", "facultad": F2, "jce": 2.0}]}
    texto = QD.informe(doc, {"total": 11.0, "asignado": 9.5})
    assert f"{F1}: 7.5 JCE" in texto and "sin asignar a carreras: 1.5 JCE de 11.0" in texto
