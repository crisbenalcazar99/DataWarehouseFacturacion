"""
Estilo comun de los correos del ETL (DAGs de dwh_facturacion en Airflow).

HTML de correo: tablas y estilos en linea, sin fuentes web ni CSS externo, para que
Outlook lo muestre igual que un navegador. Los atributos style van entre comillas simples,
asi que ningun valor de aqui puede llevar comillas simples (por eso FONT va sin comillas).

Tambien arma los correos de fallo de tarea y de dbt test con advertencia, que antes
estaban duplicados en cada DAG. El correo del backfill esta en
dwh_facturacion.pipelines.backfill.backfill_email.
"""
from __future__ import annotations

import datetime as dt
from html import escape

# Paleta
INK = "#1D2B3A"
SLATE = "#5A6676"
RULE = "#DCE1E8"
CANVAS = "#EEF1F4"
AMBER_INK = "#7A4300"
AMBER_BG = "#FFF5E1"
AMBER_RULE = "#EBC47A"
RED_INK = "#8E1B1B"
RED_BG = "#FDEDED"
RED_RULE = "#E3A3A3"
LINK = "#1F5FA8"
FONT = "Segoe UI, Calibri, Arial, sans-serif"
MONO = "Consolas, Menlo, monospace"

MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
SUBJECT_PREFIX = "[DWH Facturación]"


# ---------------------------------------------------------------------------
# Formato
# ---------------------------------------------------------------------------

def money(value: float) -> str:
    """Dolares en formato local: 1023.11 -> '$1.023,11'; -5 -> '-$5,00'."""
    texto = f"{abs(value):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{'-' if value < 0 else ''}${texto}"


def integer(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def fecha_corta(value) -> str:
    """'2026-12-07' o date -> '7 dic'."""
    d = value if isinstance(value, dt.date) else dt.date.fromisoformat(str(value)[:10])
    return f"{d.day} {MESES[d.month - 1]}"


def fecha_hora(value) -> str:
    """datetime/str -> '16 dic 2026, 03:05'. Si no se puede leer, el texto tal cual."""
    if isinstance(value, str):
        try:
            value = dt.datetime.fromisoformat(value)
        except ValueError:
            return value
    if isinstance(value, dt.datetime):
        if value.tzinfo is not None:
            # Airflow entrega logical_date en UTC; los correos van en hora local.
            from zoneinfo import ZoneInfo
            value = value.astimezone(ZoneInfo("America/Guayaquil"))
        return f"{value.day} {MESES[value.month - 1]} {value.year}, {value:%H:%M}"
    return str(value)


# ---------------------------------------------------------------------------
# Piezas
# ---------------------------------------------------------------------------

def cell(content: str, *, align: str = "left", color: str = INK, weight: str = "400",
         font: str = FONT) -> str:
    return (f"<td style='padding:9px 10px;border-bottom:1px solid {RULE};text-align:{align};"
            f"font-family:{font};color:{color};font-weight:{weight};font-size:14px;"
            f"vertical-align:top;'>{content}</td>")


def head(content: str, align: str = "left") -> str:
    return (f"<td style='padding:0 10px 6px;border-bottom:2px solid {INK};text-align:{align};"
            f"font-family:{FONT};color:{SLATE};font-size:12px;'>{content}</td>")


def table(header: list[tuple[str, str]], rows: str) -> str:
    """header: [(titulo, align)]; rows: <tr> ya armados con cell()."""
    return ("<table role='presentation' width='100%' cellpadding='0' cellspacing='0' "
            "style='border-collapse:collapse;'>"
            "<tr>" + "".join(head(t, a) for t, a in header) + "</tr>" + rows + "</table>")


def key_values(pairs: list[tuple[str, str]]) -> str:
    """Tabla de dos columnas etiqueta / valor (valores ya escapados)."""
    rows = "".join(
        "<tr>" + cell(escape(k), color=SLATE) + cell(v) + "</tr>" for k, v in pairs
    )
    return ("<table role='presentation' width='100%' cellpadding='0' cellspacing='0' "
            f"style='border-collapse:collapse;border-top:1px solid {RULE};'>{rows}</table>")


def h2(text: str, color: str = INK) -> str:
    return f"<h2 style='margin:0 0 12px;font-size:16px;color:{color};'>{text}</h2>"


def paragraph(html: str, *, color: str = INK, size: int = 14, margin: str = "0 0 16px") -> str:
    return (f"<p style='margin:{margin};font-size:{size}px;line-height:1.55;"
            f"color:{color};'>{html}</p>")


def callout(body_html: str, tone: str = "amber") -> str:
    """Bloque con borde izquierdo de color: 'amber' (aviso) o 'red' (error)."""
    bg, rule = (RED_BG, RED_RULE) if tone == "red" else (AMBER_BG, AMBER_RULE)
    return (f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0' "
            f"style='border-collapse:collapse;background:{bg};border-left:4px solid {rule};'>"
            f"<tr><td style='padding:20px 22px 22px;font-family:{FONT};'>{body_html}</td></tr></table>")


def link(url: str, text: str) -> str:
    return f"<a href='{escape(url, quote=True)}' style='color:{LINK};'>{escape(text)}</a>"


def code_block(text: str) -> str:
    return (f"<pre style='margin:0;padding:14px 16px;background:#F6F8FA;border:1px solid {RULE};"
            f"font-family:{MONO};font-size:12px;line-height:1.5;color:{INK};"
            f"white-space:pre-wrap;word-break:break-word;'>{escape(text)}</pre>")


def footnote(title: str, html: str) -> str:
    return (f"<p style='margin:32px 0 6px;color:{SLATE};font-size:12px;'>{escape(title)}</p>"
            f"<p style='margin:0;color:{SLATE};font-size:12px;line-height:1.6;'>{html}</p>")


def layout(*, kicker: str, title: str, lead_html: str, body_html: str) -> str:
    """Documento completo: columna blanca de 640 px sobre fondo gris claro."""
    return (
        "<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'></head>"
        f"<body style='margin:0;padding:0;background:{CANVAS};'>"
        f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0' style='background:{CANVAS};'>"
        "<tr><td align='center' style='padding:28px 12px;'>"
        "<table role='presentation' width='640' cellpadding='0' cellspacing='0' "
        f"style='width:100%;max-width:640px;background:#FFFFFF;font-family:{FONT};color:{INK};'>"
        f"<tr><td style='padding:30px 32px 34px;font-family:{FONT};'>"
        f"<p style='margin:0 0 4px;color:{SLATE};font-size:13px;'>{escape(kicker)}</p>"
        f"<h1 style='margin:0 0 10px;font-size:24px;line-height:1.25;color:{INK};'>{escape(title)}</h1>"
        + paragraph(lead_html, size=15, margin="0 0 28px")
        + body_html
        + "</td></tr></table></td></tr></table></body></html>"
    )


# ---------------------------------------------------------------------------
# Correos comunes a los DAGs
# ---------------------------------------------------------------------------

def _primera_linea_error(exception) -> str:
    if exception is None:
        return "Airflow no entregó el detalle del error."
    texto = str(exception).strip().splitlines()
    mensaje = texto[0] if texto else ""
    nombre = type(exception).__name__ if isinstance(exception, BaseException) else ""
    return f"{nombre}: {mensaje}" if nombre and mensaje else (nombre or mensaje or "Sin detalle")


def build_failure_email(*, dag_id: str, task_id: str, execution_date, exception,
                        log_url: str | None, try_number: int | None = None) -> tuple[str, str]:
    """Correo de tarea fallida (on_failure_callback). Retorna (asunto, html)."""
    import traceback

    if isinstance(exception, BaseException) and exception.__traceback__ is not None:
        detalle = "".join(traceback.format_exception(type(exception), exception, exception.__traceback__))
    else:
        detalle = str(exception) if exception is not None else "Sin detalle"

    datos = [("DAG", escape(dag_id)), ("Tarea", escape(task_id)),
             ("Ejecución", escape(fecha_hora(execution_date)))]
    if try_number:
        datos.append(("Intento", escape(str(try_number))))

    cuerpo = (
        callout(
            h2("Error", RED_INK)
            + f"<p style='margin:0;font-family:{MONO};font-size:13px;line-height:1.5;"
              f"color:{RED_INK};word-break:break-word;'>{escape(_primera_linea_error(exception))}</p>",
            tone="red",
        )
        + "<div style='height:24px;line-height:24px;'>&nbsp;</div>"
        + key_values(datos)
        + (paragraph(link(log_url, "Abrir el log de la tarea en Airflow"), margin="16px 0 0")
           if log_url else "")
        + f"<p style='margin:32px 0 8px;color:{SLATE};font-size:12px;'>Traza completa</p>"
        + code_block(detalle)
    )
    html = layout(
        kicker=f"DWH Facturación, {dag_id}",
        title=f"Falló la tarea {task_id}",
        lead_html=("La tarea terminó con error después de los reintentos configurados. "
                   "Las demás tareas del DAG siguen según sus dependencias."),
        body_html=cuerpo,
    )
    return f"{SUBJECT_PREFIX} Falló {task_id} en {dag_id}", html


def build_dbt_warning_email(*, dag_id: str, task_id: str, test_names: list, test_results: list,
                            log_url: str | None) -> tuple[str, str]:
    """Correo de dbt test con severity warn. Retorna (asunto, html)."""
    n = len(test_names)
    if n:
        filas = "".join(
            "<tr>" + cell(escape(str(name)), font=MONO) + cell(escape(str(msg)), color=SLATE) + "</tr>"
            for name, msg in zip(test_names, test_results)
        )
        detalle = callout(
            h2(f"{n} {'test' if n == 1 else 'tests'} con advertencia", AMBER_INK)
            + table([("Test", "left"), ("Resultado", "left")], filas)
        )
    else:
        # Cosmos siempre manda test_names; esto evita un correo vacio si cambia.
        detalle = paragraph("Cosmos no entregó el detalle de los tests: revisa el log de la tarea.",
                            color=SLATE)

    cuerpo = detalle + (paragraph(link(log_url, "Abrir el log de la tarea en Airflow"), margin="16px 0 0")
                        if log_url else "")
    html = layout(
        kicker=f"DWH Facturación, {dag_id}",
        title=f"dbt test con advertencia en {task_id}",
        lead_html=("La corrida sigue normalmente: estos tests tienen severity warn y no la "
                   "detienen. Conviene revisarlos si se repiten seguido."),
        body_html=cuerpo,
    )
    plural = "test" if n == 1 else "tests"
    return f"{SUBJECT_PREFIX} {n or 'Algún'} {plural} dbt con advertencia en {task_id}", html
