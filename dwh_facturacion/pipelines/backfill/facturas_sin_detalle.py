"""
Facturas que en Fenix tienen cabecera (security_data.facturas) pero ninguna linea de
detalle (security_data.tranfac).

Gold (fact_facturacion) se arma desde las lineas de tranfac, asi que estas facturas no
suman en Quanta aunque esten en bronze/silver/dim_facturas: el total de Fenix queda por
encima del de Quanta por su subtotal. Es un problema de origen (visto en dic 2026: 40
facturas en linea F.ON.*, la mayoria el 2026-12-07 entre 18:00 y 22:30), no del ETL, y
no se puede corregir desde el DWH; solo se reporta en el correo del backfill para que la
diferencia Fenix vs Quanta quede explicada.

Se consulta Fenix directamente (no bronze) para no confundir un tranfac que todavia no
llego al DWH con uno que no existe en el origen. Se ignora la ultima hora porque Fenix
puede grabar la cabecera unos segundos antes que el detalle.
"""
from __future__ import annotations

import datetime as dt

from dwh_facturacion.etl.extract.db_extractor import DatabaseExtractor

# Mismos filtros que silver/gold: total_iva = 0 se descarta en dbt_fenix_facturas y
# las notas de credito (DV) no forman parte de la facturacion bruta.
_QUERY = """
    SELECT
        TRIM(f.numfac) AS numfac,
        TRIM(f.numdoc) AS numdoc,
        CONCAT(f.numser, f.pedido) AS numero_factura,
        TRIM(f.cliente) AS cliente,
        TRIM(f.codven) AS codven,
        TRIM(f.comen3) AS comen3,
        f.subtotal,
        f.total,
        DATE(f.emision) AS emision,
        f.fecha_hora
    FROM security_data.facturas f
    WHERE f.emision >= :cutoff
      AND f.total_iva <> 0
      AND f.numfac NOT LIKE 'DV%%'
      AND f.fecha_hora < NOW() - INTERVAL 1 HOUR
      AND NOT EXISTS (
          SELECT 1 FROM security_data.tranfac t WHERE t.numfac = f.numfac
      )
    ORDER BY f.emision, f.numfac
"""


def facturas_sin_tranfac(lookback_days: int = 30) -> dict:
    """Retorna un dict serializable a XCom:
    {"desde": "YYYY-MM-DD", "subtotal": float, "facturas": [{numfac, numdoc,
    numero_factura, cliente, codven, comen3, subtotal, total, emision, fecha_hora}, ...]}."""
    cutoff = dt.date.today() - dt.timedelta(days=lookback_days)
    df = DatabaseExtractor(db_alias="FENIX", query=_QUERY, params={"cutoff": cutoff}).fit_transform(None)
    facturas = [
        {
            "numfac": r.numfac,
            "numdoc": r.numdoc,
            "numero_factura": r.numero_factura,
            "cliente": r.cliente,
            "codven": r.codven,
            "comen3": r.comen3,
            "subtotal": round(float(r.subtotal), 2),
            "total": round(float(r.total), 2),
            "emision": str(r.emision)[:10],
            "fecha_hora": str(r.fecha_hora)[:19],
        }
        for r in df.itertuples(index=False)
    ]
    return {
        "desde": cutoff.isoformat(),
        "subtotal": round(sum(f["subtotal"] for f in facturas), 2),
        "facturas": facturas,
    }
