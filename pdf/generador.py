"""
Generación del PDF de una cotización, con reportlab.

No sabe nada de FastAPI ni de la base de datos: recibe un dict con los datos
ya armados (ver `obtener_cotizacion_completa` en base_datos/conexion.py) y
devuelve los bytes del PDF. Igual que motor_calculo/calculadora.py, es una
pieza "lego" independiente y fácil de probar por separado.
"""

import io
from xml.sax.saxutils import escape as _esc
from datetime import datetime

from PIL import Image as ImagenPIL
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image as ImagenPDF
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ANCHO_MAXIMO_IMAGEN = 8 * cm
ALTO_MAXIMO_IMAGEN = 8 * cm


def _imagen_pdf_desde_bytes(imagen_bytes: bytes) -> ImagenPDF | None:
    """Arma un flowable de imagen para el PDF, escalada para no pasarse del ancho/alto
    máximo pero manteniendo su proporción original. Devuelve None si los bytes no se
    pueden leer como imagen (archivo corrupto, formato no soportado, etc.)."""
    try:
        ancho_original, alto_original = ImagenPIL.open(io.BytesIO(imagen_bytes)).size
    except Exception:
        return None
    if not ancho_original or not alto_original:
        return None
    factor = min(ANCHO_MAXIMO_IMAGEN / ancho_original, ALTO_MAXIMO_IMAGEN / alto_original, 1)
    ancho_final = ancho_original * factor
    alto_final = alto_original * factor
    return ImagenPDF(io.BytesIO(imagen_bytes), width=ancho_final, height=alto_final)


def _formatear_fecha(fecha_iso: str) -> str:
    try:
        return datetime.fromisoformat(fecha_iso).strftime("%d-%m-%Y %H:%M")
    except ValueError:
        return fecha_iso


def _formatear_monto(monto: float) -> str:
    return f"${monto:,.0f}".replace(",", ".")


def generar_pdf_cotizacion(datos: dict) -> bytes:
    """
    datos: dict con las llaves que devuelve
    `base_datos.conexion.obtener_cotizacion_completa`:
    id, fecha, codigo, descripcion, empresa_nombre, tipo_joya_nombre,
    metales (lista), piedras (lista), cadenas (lista), margen_aplicado,
    impuestos_incluidos, forma_pago, total.
    """
    buffer = io.BytesIO()
    documento = SimpleDocTemplate(
        buffer, pagesize=letter, topMargin=2 * cm, bottomMargin=2 * cm,
        leftMargin=2 * cm, rightMargin=2 * cm,
    )
    estilos = getSampleStyleSheet()
    elementos = []

    elementos.append(Paragraph(_esc(datos["empresa_nombre"]), estilos["Title"]))
    elementos.append(
        Paragraph(
            _esc(f"Cotización {datos.get('codigo') or ('#' + datos['id'][:8])} — {_formatear_fecha(datos['fecha'])}"),
            estilos["Normal"],
        )
    )
    if datos.get("cliente_nombre"):
        elementos.append(Paragraph(_esc(f"Cliente: {datos['cliente_nombre']}"), estilos["Normal"]))
    elementos.append(Spacer(1, 0.6 * cm))

    titulo_pieza = datos.get("tipo_joya_nombre") or "Cotización"
    elementos.append(Paragraph(_esc(titulo_pieza), estilos["Heading2"]))
    if datos.get("descripcion"):
        elementos.append(Paragraph(_esc(datos["descripcion"]), estilos["Normal"]))
    elementos.append(Spacer(1, 0.4 * cm))

    if datos.get("imagen_bytes"):
        imagen_pdf = _imagen_pdf_desde_bytes(datos["imagen_bytes"])
        if imagen_pdf:
            elementos.append(imagen_pdf)
            elementos.append(Spacer(1, 0.4 * cm))

    # Detalle por concepto — metales, piedras y cadenas se muestran por
    # separado, cada uno con su propia descripción, para que quede claro qué
    # compone el precio. El detalle va envuelto en Paragraph para que el
    # texto largo (varias dimensiones, descripciones largas) haga salto de
    # línea dentro de la columna en vez de salirse y pisar la columna de al lado.
    estilo_celda = estilos["Normal"]
    filas_detalle = [["Concepto", "Detalle", "Costo"]]
    for metal in datos.get("metales", []):
        dimensiones = ", ".join(f"{clave}: {valor}" for clave, valor in metal.get("dimensiones", {}).items())
        detalle = f"{metal['metal_nombre']} — {metal['gramos']} g"
        if dimensiones:
            detalle += f" ({dimensiones})"
        filas_detalle.append(["Metal", Paragraph(_esc(detalle), estilo_celda), _formatear_monto(metal["costo"])])
    for piedra in datos.get("piedras", []):
        filas_detalle.append(["Piedra", Paragraph(_esc(piedra["descripcion"]), estilo_celda), _formatear_monto(piedra["costo"])])
    for cadena in datos.get("cadenas", []):
        filas_detalle.append(["Cadena", Paragraph(_esc(cadena["descripcion"]), estilo_celda), _formatear_monto(cadena["costo"])])

    if len(filas_detalle) > 1:
        tabla_detalle = Table(filas_detalle, colWidths=[2.5 * cm, 9 * cm, 3.5 * cm])
        tabla_detalle.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f0f0f0")),
                    ("ALIGN", (2, 0), (2, -1), "RIGHT"),
                ]
            )
        )
        elementos.append(tabla_detalle)
        elementos.append(Spacer(1, 0.4 * cm))

    filas_costos = [["Concepto", "Monto"]]
    filas_costos.append(["Mano de obra", _formatear_monto(datos["mano_obra"])])
    filas_costos.append([f"Margen aplicado ({datos['margen_aplicado']}%)", ""])
    filas_costos.append(["Total sin IVA", _formatear_monto(datos["subtotal_con_margen"])])
    for impuesto in datos["impuestos_incluidos"]:
        if impuesto.get("incluir"):
            filas_costos.append([f"{impuesto['nombre']} ({impuesto['porcentaje']}%)", "incluido"])
    filas_costos.append(["Total a pagar", _formatear_monto(datos["total"])])

    tabla_costos = Table(filas_costos, colWidths=[11 * cm, 4 * cm])
    tabla_costos.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f0f0f0")),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ]
        )
    )
    elementos.append(tabla_costos)

    if datos["forma_pago"]:
        elementos.append(Spacer(1, 0.6 * cm))
        elementos.append(Paragraph("Forma de pago", estilos["Heading3"]))
        filas_pago = [["Cuota", "Monto", "Porcentaje"]]
        for cuota in datos["forma_pago"]:
            filas_pago.append(
                [cuota["nombre"], _formatear_monto(cuota["monto"]), f"{cuota['porcentaje']}%"]
            )
        tabla_pago = Table(filas_pago, colWidths=[7 * cm, 4 * cm, 4 * cm])
        tabla_pago.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f0f0f0")),
                    ("ALIGN", (1, 0), (2, -1), "RIGHT"),
                ]
            )
        )
        elementos.append(tabla_pago)

    documento.build(elementos)
    return buffer.getvalue()
