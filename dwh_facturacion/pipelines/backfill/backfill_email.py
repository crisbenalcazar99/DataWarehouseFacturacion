"""
Correo resumen del backfill diario (dwh_facturacion_backfill_dag).

Se arma aqui y no en el DAG para poder probarlo sin Airflow (ver __main__). El estilo
comun de los correos del ETL esta en dwh_facturacion.utils.email_layout.
"""
from __future__ import annotations

import datetime as dt
from html import escape

from dwh_facturacion.utils.email_layout import (
    AMBER_INK, MESES, RULE, SLATE, SUBJECT_PREFIX,
    callout, cell, fecha_corta, footnote, h2, integer, layout, money, paragraph, table,
)

TABLAS = {
    "backfill_facturas": "Facturas",
    "backfill_clientes": "Clientes",
    "backfill_vendedores": "Vendedores",
    "backfill_rencon": "Contabilidad, líneas",
    "backfill_enccon": "Contabilidad, asientos",
}

MAX_FILAS_SIN_DETALLE = 15
MAX_CLAVES = 10
ADJUNTO_SIN_DETALLE = "facturas_sin_detalle.csv"


def _rango(por_fecha: dict) -> str:
    if not por_fecha:
        return ""
    fechas = sorted(por_fecha)
    ini, fin = fechas[0], fechas[-1]
    if ini == fin:
        return fecha_corta(ini)
    if ini[:7] == fin[:7]:
        return f"{dt.date.fromisoformat(ini).day}–{fecha_corta(fin)}"
    return f"{fecha_corta(ini)} a {fecha_corta(fin)}"


def _num(n: int) -> str:
    """Conteo; el cero va tenue para que resalten las columnas con cambios."""
    return integer(n) if n else f"<span style='color:{RULE};'>0</span>"


def _seccion_sincronizado(found: dict) -> str:
    if not found:
        return ""  # el resumen del encabezado ya lo dice

    filas = ""
    for task_id, res in found.items():
        fechas = {**res["por_fecha"], **res["updated_por_fecha"], **res["deleted_por_fecha"]}
        filas += (
            "<tr>"
            + cell(escape(TABLAS.get(task_id, task_id)), weight="600")
            + cell(_num(len(res["keys"])), align="right")
            + cell(_num(len(res["updated"])), align="right")
            + cell(_num(len(res["deleted"])), align="right")
            + cell(_rango(fechas), color=SLATE)
            + "</tr>"
        )

    glosario = []
    if any(r["keys"] for r in found.values()):
        glosario.append("<b>Recuperados</b>: estaban en Fenix y no habían llegado a Quanta.")
    if any(r["updated"] for r in found.values()):
        glosario.append("<b>Actualizados</b>: Fenix los modificó después de cargarlos "
                        "(fecha de emisión o montos en facturas, valores en contabilidad).")
    if any(r["deleted"] for r in found.values()):
        glosario.append("<b>Eliminados</b>: ya no existen en Fenix.")

    return (
        h2("Qué se sincronizó")
        + table([("Tabla", "left"), ("Recuperados", "right"), ("Actualizados", "right"),
                 ("Eliminados", "right"), ("Fechas", "left")], filas)
        + paragraph("<br>".join(glosario), color=SLATE, size=13, margin="10px 0 32px")
    )


def _seccion_sin_detalle(sin_detalle: dict) -> str:
    facturas = sin_detalle.get("facturas") or []
    if not facturas:
        return ""

    n = len(facturas)
    por_fecha: dict[str, list[float]] = {}
    for f in facturas:
        por_fecha.setdefault(f["emision"], []).append(f["subtotal"])
    filas_fecha = "".join(
        "<tr>"
        + cell(fecha_corta(fecha))
        + cell(_num(len(subs)), align="right")
        + cell(money(sum(subs)), align="right")
        + "</tr>"
        for fecha, subs in sorted(por_fecha.items())
    )
    filas = "".join(
        "<tr>"
        + cell(fecha_corta(f["emision"]), color=SLATE)
        + cell(escape(f["numfac"]))
        + cell(escape(f["cliente"] or ""))
        + cell(escape(f["comen3"] or ""), color=SLATE)
        + cell(money(f["subtotal"]), align="right")
        + "</tr>"
        for f in facturas[:MAX_FILAS_SIN_DETALLE]
    )
    if n > MAX_FILAS_SIN_DETALLE:
        pie = (f"Se muestran {MAX_FILAS_SIN_DETALLE} de {n}. La lista completa va en el "
               f"adjunto {ADJUNTO_SIN_DETALLE}.")
    else:
        pie = f"La lista también va en el adjunto {ADJUNTO_SIN_DETALLE}."

    titulo = "1 factura no tiene detalle en Fenix" if n == 1 else f"{n} facturas no tienen detalle en Fenix"
    sub_h = f"margin:22px 0 8px;font-size:13px;font-weight:600;color:{AMBER_INK};"
    return callout(
        f"<h2 style='margin:0 0 4px;font-size:16px;color:{AMBER_INK};'>{titulo}</h2>"
        f"<p style='margin:0 0 14px;font-size:30px;line-height:1.2;font-weight:600;color:{AMBER_INK};'>"
        f"{money(sin_detalle['subtotal'])}"
        f"<span style='font-size:14px;font-weight:400;'> de subtotal que Quanta no muestra</span></p>"
        + paragraph(
            "Fenix guardó estas facturas sin sus líneas de artículos (tranfac). Quanta calcula "
            "la facturación desde esas líneas, así que el total de Fenix será mayor que el de "
            "Quanta por este monto hasta que Fenix complete el detalle. No se puede corregir "
            "desde el DWH: hay que revisarlas en Fenix.", margin="0")
        + f"<p style='{sub_h}'>Por fecha de emisión</p>"
        + table([("Emisión", "left"), ("Facturas", "right"), ("Subtotal", "right")], filas_fecha)
        + f"<p style='{sub_h}'>Facturas</p>"
        + table([("Emisión", "left"), ("Factura", "left"), ("Cliente", "left"), ("Código", "left"),
                 ("Subtotal", "right")], filas)
        + f"<p style='margin:10px 0 0;color:{AMBER_INK};font-size:13px;'>{pie}</p>"
    )


def sin_detalle_csv(sin_detalle: dict) -> str:
    """CSV (separador ; y coma decimal, para abrirlo directo en Excel en español) con
    todas las facturas sin detalle. Montos sin $, para que Excel los lea como numeros.
    Vacio si no hay."""
    facturas = (sin_detalle or {}).get("facturas") or []
    if not facturas:
        return ""
    cols = ("emision", "numfac", "numdoc", "numero_factura", "cliente", "codven", "comen3",
            "subtotal", "total", "fecha_hora")
    lineas = [";".join(cols)]
    for f in facturas:
        valores = []
        for c in cols:
            v = f.get(c)
            if isinstance(v, float):
                v = f"{v:.2f}".replace(".", ",")
            valores.append(str(v if v is not None else "").replace(";", ","))
        lineas.append(";".join(valores))
    return "\r\n".join(lineas) + "\r\n"


def _detalle_tecnico(found: dict, sin_detalle: dict) -> str:
    lineas = []
    for task_id, res in found.items():
        partes = []
        for key, nombre in (("keys", "recuperados"), ("updated", "actualizados"), ("deleted", "eliminados")):
            claves = res[key]
            if claves:
                extra = f" y {len(claves) - MAX_CLAVES} más" if len(claves) > MAX_CLAVES else ""
                partes.append(f"{nombre}: {escape(', '.join(map(str, claves[:MAX_CLAVES])))}{extra}")
        lineas.append(f"<b>{escape(TABLAS.get(task_id, task_id))}</b> (watermark "
                      f"{escape(str(res['watermark'] or 'sin datos'))}). " + "; ".join(partes))
    if sin_detalle.get("facturas"):
        lineas.append(f"Facturas sin detalle: revisadas desde {escape(sin_detalle['desde'])} "
                      "directamente en Fenix, sin notas de crédito ni facturas con IVA en cero.")
    return footnote("Detalle técnico", "<br>".join(lineas)) if lineas else ""


def build_backfill_email(found: dict, sin_detalle: dict | None, hoy: dt.date | None = None) -> tuple[str, str]:
    """found: {task_id: resultado normalizado de run_backfill_*} solo con las tablas que
    tuvieron cambios. sin_detalle: resultado de facturas_sin_tranfac (o None).
    Retorna (asunto, html)."""
    sin_detalle = sin_detalle or {}
    hoy = hoy or dt.date.today()
    total = sum(len(r["keys"]) + len(r["updated"]) + len(r["deleted"]) for r in found.values())
    n_sin = len(sin_detalle.get("facturas") or [])

    if total:
        tablas = len(found)
        resumen = (f"Se sincronizaron <b>{integer(total)}</b> registros de Fenix en "
                   f"{tablas} {'tabla' if tablas == 1 else 'tablas'}. Los reportes de Quanta "
                   "los incluyen desde la próxima corrida horaria; no hace falta correr dbt.")
    else:
        resumen = "Bronze ya estaba igual a Fenix: no hubo nada que sincronizar."
    if n_sin:
        resumen += (" Hay facturas en Fenix sin detalle que explican una diferencia "
                    "entre Fenix y Quanta; están abajo.")

    partes_asunto = []
    if total:
        partes_asunto.append(f"{integer(total)} registros sincronizados")
    if n_sin:
        partes_asunto.append(f"{n_sin} facturas sin detalle en Fenix ({money(sin_detalle['subtotal'])})")
    asunto = f"{SUBJECT_PREFIX} Backfill {hoy.day}/{hoy.month}: " + ", ".join(partes_asunto)

    html = layout(
        kicker="DWH Facturación, backfill diario",
        title=f"Sincronización del {hoy.day} de {MESES[hoy.month - 1]}",
        lead_html=resumen,
        body_html=(_seccion_sincronizado(found) + _seccion_sin_detalle(sin_detalle)
                   + _detalle_tecnico(found, sin_detalle)),
    )
    return asunto, html


if __name__ == "__main__":
    # Vista previa: python -m dwh_facturacion.pipelines.backfill.backfill_email salida.html
    import sys

    demo_found = {
        "backfill_facturas": {
            "keys": ["F004512001", "F004512002"], "por_fecha": {"2026-12-14": 2},
            "updated": ["F004455916"], "updated_por_fecha": {"2026-12-07": 1},
            "deleted": [], "deleted_por_fecha": {}, "watermark": "2026-12-15 23:40:03",
        },
        "backfill_rencon": {
            "keys": [], "por_fecha": {},
            "updated": [str(i) for i in range(5310000, 5310014)],
            "updated_por_fecha": {"2026-11-30": 9, "2026-12-03": 5},
            "deleted": ["5309871", "5309872"], "deleted_por_fecha": {"2026-12-03": 2},
            "watermark": "9120345",
        },
    }
    demo_sin = {"desde": "2026-11-16", "subtotal": 85.43, "facturas": [
        {"numfac": "F004455847", "cliente": "0992262192", "comen3": "F.ON.P.A.R.V2.",
         "subtotal": 25.44, "emision": "2026-12-07"},
        {"numfac": "F004455853", "cliente": "C000650014", "comen3": "F.ON.P.A.N.VRPass.",
         "subtotal": 4.99, "emision": "2026-12-07"},
        {"numfac": "F004394754", "cliente": "1792672732", "comen3": "F.ON.R.A.R.V5.",
         "subtotal": 55.00, "emision": "2026-12-01"},
    ]}
    asunto, html = build_backfill_email(demo_found, demo_sin, dt.date(2026, 12, 16))
    print(asunto)
    with open(sys.argv[1] if len(sys.argv) > 1 else "backfill_email_preview.html", "w", encoding="utf-8") as fh:
        fh.write(html)
