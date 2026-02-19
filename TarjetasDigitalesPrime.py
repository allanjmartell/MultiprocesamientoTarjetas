import os
import sys
import time
from io import BytesIO
from multiprocessing import Pool, cpu_count, freeze_support
from tkinter import Tk, filedialog
from tqdm import tqdm

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from pypdf import PdfReader, PdfWriter

# Variables globales por proceso
plantilla_bytes = None

# ---------------------------
# Obtener ruta en raíz
# ---------------------------
def obtener_ruta_base():
    if getattr(sys, 'frozen', False):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))

# ---------------------------
# Seleccionar carpeta de salida
# ---------------------------
def seleccionar_carpeta():                                         
    root = Tk()                                                 
    root.withdraw()                     
    carpeta = filedialog.askdirectory()                             #define la carpeta como ventana de dialogo
    return carpeta

# ---------------------------
# Seleccionar TXT
# ---------------------------
def seleccionar_txt():
    root = Tk()
    root.withdraw()
    archivo = filedialog.askopenfilename(
        title="Selecciona archivo TXT",
        filetypes=[("Archivos TXT", "*.txt")]
    )
    return archivo

# ---------------------------
# Leer registros válidos
# ---------------------------
def leer_registros(txt_path):
    registros = []
    with open(txt_path, "r", encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if linea.startswith("02||05||"):
                registros.append(linea.split("||"))
    return registros

# ---------------------------
# Crear overlay
# ---------------------------
def crear_overlay(datos):
    packet = BytesIO()

    c = canvas.Canvas(packet, pagesize=letter)

    c.setFont("arial", 5.5)
    # ==================================================
    c.drawString(66.56, 67.61, datos[6])   #CONTRATANTE
    c.drawString(66.56, 61.27, datos[8])   #TIT
    c.drawString(66.56, 54.93, datos[9] + " " + datos[10] + datos[11])   #POLIZA
    c.drawString(66.56, 48.22, datos[14])   #VIGENCIA
    c.drawString(66.56, 41.88, datos[4])    #CERTIFICADO
    c.drawString(66.56, 35.35, datos[20])   #TIPO ASEGURADO
    c.drawString(66.56, 28.45, datos[22])   #ANTIGUEDAD

    c.drawString(186.45, 48.22, datos[12] + " " + datos[13] ) #SUMA ASEGURADA
    c.drawString(186.45, 42.07, datos[15] + " " + datos[16] ) #DEDUCIBLE
    c.drawString(186.45, 35.54, datos[18] + " " + datos[19] ) #COASEGURO
    c.drawString(186.45, 29.01, datos[21])  #EDAD

    c.setFont("arialbd", 5.5)
    c.drawRightString(239.96, 76.37, datos[26])  #item25
    # ==================================================
    c.save()

    packet.seek(0)
    return PdfReader(packet)

# ---------------------------
# Procesar un registro
# ---------------------------
def procesar_registro(datos_salida):

    datos, salida_dir = datos_salida

    try:
        salida_pdf = os.path.join(salida_dir, f"{datos[4]}.pdf")

        overlay_pdf = crear_overlay(datos)
        writer = PdfWriter()

        # Crear un reader nuevo desde memoria (rápido y limpio)
        plantilla_reader = PdfReader(BytesIO(plantilla_bytes))

        writer = PdfWriter()

        # Página 1
        pagina1 = plantilla_reader.pages[0]
        pagina1.merge_page(overlay_pdf.pages[0])
        writer.add_page(pagina1)

        # Resto de páginas
        for p in range(1, len(plantilla_reader.pages)):
            writer.add_page(plantilla_reader.pages[p])

        writer.encrypt(datos[4])

        with open(salida_pdf, "wb") as f_out:
            writer.write(f_out)

        return None  # OK

    except Exception as e:
        # Devuelve error para el log
        return f"{datos[4]} -> {str(e)}"

# ---------------------------
# Carga de archivos requeridos
# ---------------------------
def inicializar_proceso(plantilla_path, font_path, font_path2):
    global plantilla_bytes

    # Registrar fuentes (una vez por proceso)
    pdfmetrics.registerFont(TTFont("arial", font_path))
    pdfmetrics.registerFont(TTFont("arialbd", font_path2))

    # Cargar plantilla como bytes (NO como PdfReader)
    with open(plantilla_path, "rb") as f:
        plantilla_bytes = f.read()

# ---------------------------
# Programa Principal
# ---------------------------

def main():
    txt_path = seleccionar_txt()
    output_folder = seleccionar_carpeta()

    if not txt_path:
        print("No se seleccionó archivo.")
        return

    base_dir = obtener_ruta_base()
    recursos = os.path.join(base_dir, "Recursos")

    font_path = os.path.join(recursos, "arial.ttf")
    font_path2 = os.path.join(recursos, "arialbd.ttf")
    plantilla_path = os.path.join(recursos, "TarjetaMetlife.pdf")

    pdfmetrics.registerFont(TTFont("arial", font_path))
    pdfmetrics.registerFont(TTFont("arialbd", font_path2))

    registros = leer_registros(txt_path)
    total = len(registros)

    if total == 0:
        print("No hay registros que empiecen con 02||05||")
        return

    print(f"\nRegistros encontrados: {total} \n")

    # ==========================================
    # INICIO DE MEDICIÓN DE TIEMPO
    # ==========================================
    # Preparar argumentos
    args_list = [(datos, output_folder) for datos in registros]

    # Configuración óptima
    #nucleos = 4   
    nucleos = cpu_count()
    chunksize = 30

    inicio = time.time()
    errores = []

    with Pool(
        processes=nucleos,
        initializer=inicializar_proceso,
        initargs=(plantilla_path, font_path, font_path2)
    ) as pool:

        for resultado in tqdm(
            pool.imap_unordered(procesar_registro, args_list, chunksize=chunksize),
            total=total,
            desc="Generando PDFs",
            unit="pdf"
        ):
            if resultado:
                errores.append(resultado)

    fin = time.time()

    # Guardar log
    if errores:
        log_path = os.path.join(output_folder, "errores.log")
        with open(log_path, "w", encoding="utf-8") as f:
            for err in errores:
                f.write(err + "\n")
        print(f"\nSe generó log de errores: {log_path}")
    else:
        print("\nSin errores.")

    tiempo_total = fin - inicio
    print(f"\nTiempo total: {int(tiempo_total//60)} min {int(tiempo_total%60)} seg")
    print(f"\nArchivos generados en: {output_folder}")
    input("\nPresiona cualquier tecla para finalizar...")


if __name__ == "__main__":
    try:
        freeze_support()
        main()
    except Exception as e:
        print("\nERROR:")
        print(e)
        input("\nPresiona Enter para cerrar...")
