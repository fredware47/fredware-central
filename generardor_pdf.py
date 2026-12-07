import os
import sys
import json
import threading
import subprocess
import textwrap
from datetime import datetime, timedelta
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing

# ============================================================
# 🛠️ FUNCIÓN DE RUTA PARA PYINSTALLER
# ============================================================
def ruta_recurso(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

# 🔒 LOCK para escritura segura del JSON de etiquetas
etiquetas_lock = threading.Lock()

# Intentar importar win32api para obtener la impresora predeterminada
try:
    import win32print
    IMPRESION_DIRECTA = True
except ImportError:
    IMPRESION_DIRECTA = False
    print("⚠️ pywin32 no instalado.")

# =========================================================================
# 🎛️ CONFIGURACIÓN DE IMPRESORA CENTRAL
# =========================================================================
TIPO_IMPRESORA = "BROTHER"

# 🔥 NOMBRE EXACTO DE TU IMPRESORA
IMPRESORA_FORZADA = "Brother QL-810W"

ARCHIVO_ETIQUETAS_DIA = ruta_recurso("etiquetas_dia.json")

# ============================================================
# 🔥 TAMAÑOS DE ETIQUETA DISPONIBLES
# ============================================================
def obtener_medidas_rollo(tamano='normal'):
    """
    Devuelve (ancho, alto) según el tamaño de etiqueta.
    - normal: 62 x 60 mm (rollo troquelado actual)
    - grande: 62 x 100 mm (rollo continuo DK-22205 o similar)
    """
    if tamano == 'grande':
        return 62 * mm, 100 * mm
    return 62 * mm, 60 * mm


def preparar_titulo_producto(nombre, max_lineas=2, chars_por_linea=22):
    """
    Prepara el nombre del producto para que quepa en la etiqueta.
    - Recorta a 60 chars máximo
    - Divide en líneas si es muy largo
    - Calcula el fontSize óptimo
    Retorna (texto_html, fontSize).
    """
    nombre = (nombre or 'S/P').upper()[:60]
    lineas = textwrap.wrap(nombre, width=chars_por_linea) or [nombre]
    lineas = lineas[:max_lineas]
    texto_html = '<br/>'.join(lineas)

    largo_max = max(len(l) for l in lineas)
    if largo_max <= 18:
        size = 12
    elif largo_max <= 24:
        size = 11
    elif largo_max <= 30:
        size = 10
    else:
        size = 9

    if len(lineas) > 1:
        size = max(8, size - 1)

    return texto_html, size


# ============================================================
# 🔥 IMPRESIÓN DIRECTA CON SUMATRAPDF
# ============================================================
def imprimir_pdf(nombre_archivo):
    """
    Imprime el PDF directamente usando SumatraPDF.
    🔥 FIX: -print-settings "1-999" fuerza imprimir TODAS las páginas.
    🔥 FIX: timeout ampliado a 120s para lotes grandes.
    """
    print("🖨️  Imprimiendo directamente con SumatraPDF...")

    num_paginas = '?'
    try:
        from pypdf import PdfReader
        reader = PdfReader(nombre_archivo)
        num_paginas = len(reader.pages)
        print(f"📄 El PDF tiene {num_paginas} página(s)")
    except ImportError:
        pass
    except Exception as e:
        print(f"⚠️ No se pudo verificar páginas: {e}")

    try:
        if IMPRESORA_FORZADA:
            nombre_impresora = IMPRESORA_FORZADA
        else:
            try:
                nombre_impresora = win32print.GetDefaultPrinter()
            except:
                nombre_impresora = "Brother QL-810W"

        print(f"🖨️  Impresora: {nombre_impresora}")
        print(f"🖨️  Archivo: {nombre_archivo}")

        sumatra_path = os.path.join(os.path.dirname(__file__), "SumatraPDF.exe")

        if not os.path.exists(sumatra_path):
            import shutil
            sumatra_path = shutil.which("SumatraPDF.exe")

        if not sumatra_path or not os.path.exists(sumatra_path):
            print("❌ SumatraPDF no encontrado.")
            return False

        print(f"✅ SumatraPDF encontrado: {sumatra_path}")

        comando = [
            sumatra_path,
            "-print-to", nombre_impresora,
            "-print-settings", "1-999",
            "-silent",
            nombre_archivo
        ]

        print(f"🖨️  Ejecutando: {' '.join(comando)}")

        resultado = subprocess.run(
            comando,
            capture_output=True,
            text=True,
            timeout=120,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        )

        if resultado.returncode == 0:
            print(f"✅ {num_paginas} etiqueta(s) enviadas a {nombre_impresora}")
            return True
        else:
            print(f"❌ Error al imprimir: {resultado.stderr}")
            return False

    except subprocess.TimeoutExpired:
        print("❌ Timeout al imprimir (>120s)")
        return False
    except Exception as e:
        print(f"❌ Error en impresión: {e}")
        return False

# =========================================================================
# ACUMULACIÓN DE ETIQUETAS DEL DÍA
# =========================================================================
def cargar_etiquetas_dia():
    if os.path.exists(ARCHIVO_ETIQUETAS_DIA):
        try:
            with open(ARCHIVO_ETIQUETAS_DIA, 'r', encoding='utf-8') as f:
                datos = json.load(f)
                hoy = datetime.now().strftime("%Y-%m-%d")
                if datos.get("fecha") == hoy:
                    return datos.get("etiquetas", [])
                else:
                    return []
        except Exception as e:
            print(f"Error al cargar etiquetas: {e}")
    return []

def guardar_etiquetas_dia(etiquetas):
    hoy = datetime.now().strftime("%Y-%m-%d")
    datos = {"fecha": hoy, "etiquetas": etiquetas}
    try:
        with etiquetas_lock:
            with open(ARCHIVO_ETIQUETAS_DIA, 'w', encoding='utf-8') as f:
                json.dump(datos, f, ensure_ascii=False, indent=4)
        return True
    except Exception as e:
        print(f"Error al guardar etiquetas: {e}")
        return False

def acumular_etiqueta(etiqueta):
    etiquetas = cargar_etiquetas_dia()
    etiquetas.append(etiqueta)
    guardar_etiquetas_dia(etiquetas)
    total = len(etiquetas)
    print(f"📌 Etiqueta acumulada: {etiqueta.get('producto', 'S/P')} - Total día: {total}")
    return total

def get_total_etiquetas_dia():
    return len(cargar_etiquetas_dia())

def get_etiquetas_dia():
    return cargar_etiquetas_dia()

# =========================================================================
# GUARDAR ETIQUETAS EN SUPABASE
# =========================================================================
def guardar_etiquetas_supabase(etiquetas, supabase_client=None):
    if supabase_client is None:
        try:
            from supabase import create_client
            SUPABASE_URL = "https://bhyprsjokwgazzzlfnbf.supabase.co"
            SUPABASE_KEY = "sb_publishable_i-g5o4tO1R8u6Fe7Fc2Q8Q_V_FV271y"
            supabase_client = create_client(SUPABASE_URL, SUPABASE_KEY)
        except ImportError:
            print("⚠️ Supabase no disponible para guardar etiquetas")
            return False

    try:
        hoy = datetime.now().strftime("%Y-%m-%d")
        datos = {
            "fecha": hoy,
            "total_etiquetas": len(etiquetas),
            "etiquetas": json.dumps(etiquetas, ensure_ascii=False),
            "fecha_registro": datetime.now().isoformat()
        }

        response = supabase_client.table('registro_etiquetas')\
            .select('*')\
            .eq('fecha', hoy)\
            .execute()

        if response.data and len(response.data) > 0:
            supabase_client.table('registro_etiquetas')\
                .update(datos)\
                .eq('fecha', hoy)\
                .execute()
            print(f"☁️ Registro de etiquetas actualizado en Supabase ({len(etiquetas)} etiquetas)")
        else:
            supabase_client.table('registro_etiquetas')\
                .insert(datos)\
                .execute()
            print(f"☁️ Registro de etiquetas creado en Supabase ({len(etiquetas)} etiquetas)")

        return True
    except Exception as e:
        print(f"⚠️ Error guardando etiquetas en Supabase: {e}")
        return False

# =========================================================================
# GUARDADO AUTOMÁTICO A LAS 00:00
# =========================================================================
def programar_guardado_automatico(supabase_client=None):
    ahora = datetime.now()
    manana = ahora + timedelta(days=1)
    medianoche = manana.replace(hour=0, minute=0, second=0, microsecond=0)
    segundos_hasta_medianoche = (medianoche - ahora).total_seconds()

    print(f"⏰ Próximo guardado automático programado en {segundos_hasta_medianoche/3600:.1f} horas")

    threading.Timer(segundos_hasta_medianoche, ejecutar_guardado_automatico, args=[supabase_client]).start()

def ejecutar_guardado_automatico(supabase_client=None):
    print("🔄 Ejecutando guardado automático de etiquetas...")

    etiquetas = cargar_etiquetas_dia()
    if etiquetas:
        guardar_etiquetas_supabase(etiquetas, supabase_client)
        generar_resumen_dia()
    else:
        print("📭 No hay etiquetas para guardar hoy")

    programar_guardado_automatico(supabase_client)

def generar_resumen_dia(nombre_archivo=None):
    etiquetas = cargar_etiquetas_dia()
    if not etiquetas:
        print("No hay etiquetas para hoy.")
        return False

    if nombre_archivo is None:
        hoy = datetime.now().strftime("%d%m%Y")
        nombre_archivo = f"Resumen_Dia_{hoy}.pdf"

    for etiq in etiquetas:
        etiq.setdefault('producto', 'S/P')
        etiq.setdefault('unidad', '1 de 1')
        etiq.setdefault('fecha', datetime.now().strftime("%d/%m/%Y"))
        etiq.setdefault('texto_qr', 'FREDWARE')

    generar_etiquetas_recepcion(etiquetas, nombre_archivo, es_resumen=True)
    return True

# =========================================================================
# GENERADORES DE PDF
# =========================================================================

def generar_ficha_a4(datos_fichas, nombre_archivo="Ficha_Trazabilidad.pdf"):
    if isinstance(datos_fichas, dict):
        fichas = [datos_fichas]
    else:
        fichas = datos_fichas

    doc = SimpleDocTemplate(nombre_archivo, pagesize=A4, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    styles = getSampleStyleSheet()

    style_titulo = ParagraphStyle('TxtTitA4', parent=styles['Heading1'], fontName='Helvetica-Bold', fontSize=20, leading=24, textColor=colors.HexColor("#1E293B"), spaceAfter=15)
    style_label = ParagraphStyle('TxtLblA4', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=11, leading=14, textColor=colors.HexColor("#475569"))
    style_valor = ParagraphStyle('TxtValA4', parent=styles['Normal'], fontName='Helvetica', fontSize=11, leading=14, textColor=colors.HexColor("#0F172A"))
    style_ingredientes = ParagraphStyle('TxtIngA4', parent=styles['Normal'], fontName='Courier', fontSize=10, leading=14, textColor=colors.HexColor("#1E293B"))

    story = []
    for i, ficha in enumerate(fichas):
        story.append(Paragraph("FREDWARE • FICHA DE PRODUCCION", style_titulo))
        story.append(Spacer(1, 10))

        datos_tabla = [
            [Paragraph("Producto / Preparación:", style_label), Paragraph(ficha.get('nombre', 'N/A'), style_valor)],
            [Paragraph("Número de Lote Interno:", style_label), Paragraph(ficha.get('lote', 'N/A'), style_valor)],
            [Paragraph("Fecha de Elaboración:", style_label), Paragraph(ficha.get('fecha_prep', 'N/A'), style_valor)]
        ]

        t_info = Table(datos_tabla, colWidths=[150, 320])
        t_info.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#F8FAFC")),
            ('ALIGN', (0,0), (-1,-1), 'LEFT'),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('PADDING', (0,0), (-1,-1), 8),
            ('LINEBELOW', (0,0), (-1,-1), 0.5, colors.HexColor("#E2E8F0")),
            ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#CBD5E1")),
        ]))
        story.append(t_info)
        story.append(Spacer(1, 20))

        story.append(Paragraph("📋 COMPOSICIÓN Y TRAZABILIDAD DE INGREDIENTES:", style_label))
        story.append(Spacer(1, 8))

        texto_ingredientes_limpio = ficha.get('ingredientes', 'Sin ingredientes registrados.').replace('\r', '')
        p_ingredientes = Paragraph(texto_ingredientes_limpio.replace('\n', '<br/>'), style_ingredientes)

        t_ingredientes = Table([[p_ingredientes]], colWidths=[470])
        t_ingredientes.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#FFFFFF")),
            ('PADDING', (0,0), (-1,-1), 12),
            ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#94A3B8")),
            ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ]))
        story.append(t_ingredientes)
        story.append(Spacer(1, 25))

        story.append(Paragraph("🔒 CÓDIGO QR DE VERIFICACIÓN:", style_label))
        story.append(Spacer(1, 10))

        contenido_qr = f"Producto:{ficha.get('nombre', 'N/A')} Lote:{ficha.get('lote', 'N/A')} Fecha:{ficha.get('fecha_prep', 'N/A')}"
        qr_widget = QrCodeWidget(contenido_qr)
        qr_widget.barWidth = 100
        qr_widget.barHeight = 100
        qr_widget.qrVersion = 4

        dibujo_qr = Drawing(100, 100)
        dibujo_qr.add(qr_widget)

        t_qr = Table([[dibujo_qr]], colWidths=[470])
        t_qr.setStyle(TableStyle([('ALIGN', (0,0), (-1,-1), 'LEFT'), ('PADDING', (0,0), (-1,-1), 0)]))
        story.append(t_qr)

        if i < len(fichas) - 1:
            story.append(PageBreak())

    doc.build(story)
    try:
        os.startfile(nombre_archivo)
    except:
        pass

# ============================================================
# 🔥 GENERAR ETIQUETAS STICKER (62mm x 60mm)
# ============================================================
def generar_etiquetas_sticker(datos_fichas, nombre_archivo="Etiquetas_Stickers.pdf"):
    if isinstance(datos_fichas, dict):
        fichas = [datos_fichas]
    else:
        fichas = datos_fichas

    ancho, alto = obtener_medidas_rollo('normal')

    print(f"📏 Generando sticker: {ancho/mm:.1f}mm x {alto/mm:.1f}mm")

    doc = SimpleDocTemplate(
        nombre_archivo,
        pagesize=(ancho, alto),
        rightMargin=2*mm,
        leftMargin=2*mm,
        topMargin=4*mm,
        bottomMargin=4*mm
    )
    styles = getSampleStyleSheet()

    style_tit_sticker = ParagraphStyle(
        'TitStk',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=12,
        leading=14,
        spaceAfter=2
    )
    style_txt_sticker = ParagraphStyle(
        'TxtStk',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=12,
        spaceAfter=2
    )

    ancho_texto = 38 * mm
    ancho_qr = 20 * mm

    story = []
    for i, ficha in enumerate(fichas):
        story.append(Paragraph("<b>🏷️ FREDWARE</b>", style_tit_sticker))
        story.append(Spacer(1, 1))

        lineas_info = (
            f"<b>PROD:</b> {ficha.get('nombre', 'N/A')[:25].upper()}<br/>"
            f"<b>LOTE:</b> {ficha.get('lote', 'N/A')}<br/>"
            f"<b>FECHA:</b> {ficha.get('fecha_prep', 'N/A')}"
        )
        p_info = Paragraph(lineas_info, style_txt_sticker)

        contenido_qr = f"Producto:{ficha.get('nombre', 'N/A')} Lote:{ficha.get('lote', 'N/A')} Fecha:{ficha.get('fecha_prep', 'N/A')}"
        qr_widget = QrCodeWidget(contenido_qr)
        qr_widget.barWidth = ancho_qr
        qr_widget.barHeight = ancho_qr
        qr_widget.qrVersion = 4

        dibujo_qr = Drawing(ancho_qr, ancho_qr)
        dibujo_qr.add(qr_widget)

        tabla_sticker = Table([[p_info, dibujo_qr]], colWidths=[ancho_texto, ancho_qr + 2*mm])
        tabla_sticker.setStyle(TableStyle([
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('ALIGN', (1,0), (1,0), 'RIGHT'),
            ('PADDING', (0,0), (-1,-1), 1*mm),
        ]))
        story.append(tabla_sticker)

        if i < len(fichas) - 1:
            story.append(PageBreak())

    doc.build(story)
    imprimir_pdf(nombre_archivo)

# ============================================================
# 🔥 GENERAR ETIQUETAS RECEPCIÓN
# ============================================================
def generar_etiquetas_recepcion(lote_etiquetas, nombre_archivo="Etiquetas_Recepcion.pdf", 
                                 imprimir=True, es_resumen=False, tamano='normal'):
    ancho, alto = obtener_medidas_rollo(tamano)

    print(f"📏 Generando etiqueta recepción ({tamano}): {ancho/mm:.1f}mm x {alto/mm:.1f}mm")
    print(f"📦 Total de etiquetas a generar: {len(lote_etiquetas)}")

    doc = SimpleDocTemplate(
        nombre_archivo,
        pagesize=(ancho, alto),
        rightMargin=2*mm,
        leftMargin=2*mm,
        topMargin=4*mm,
        bottomMargin=4*mm
    )

    styles = getSampleStyleSheet()

    style_body = ParagraphStyle(
        'BodyRec',
        fontName='Helvetica',
        fontSize=10,
        leading=12,
        spaceAfter=2
    )

    ancho_texto = 38 * mm
    ancho_qr = 20 * mm

    story = []
    for i, etiq in enumerate(lote_etiquetas):
        # 🔥 TÍTULO DINÁMICO (hasta 60 chars, 2 líneas)
        titulo_html, size_tit = preparar_titulo_producto(etiq.get('producto', 'S/P'))
        style_tit_din = ParagraphStyle(
            f'TitRecDin_{i}',
            fontName='Helvetica-Bold',
            fontSize=size_tit,
            leading=size_tit + 2,
            spaceAfter=2
        )
        story.append(Paragraph(f"<b>📥 {titulo_html}</b>", style_tit_din))
        story.append(Spacer(1, 1))

        unidad = etiq.get('unidad', '1 de 1')
        temp = etiq.get('temperatura', '4')
        prov = etiq.get('proveedor', 'S/P')[:18].upper()
        fecha = etiq.get('
