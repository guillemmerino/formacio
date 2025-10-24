import shutil
import sys
import tempfile
import PyPDF2
import os
import re
import csv
import asyncio
import aiofiles
import logging
from app import push_log
logging.basicConfig(level=logging.INFO)

# Afegit: ús opcional de pdfminer per millorar l'extracció
try:
    from pdfminer.high_level import extract_text as pdfminer_extract_text
    from pdfminer.layout import LAParams
    USE_PDFMINER = True
except Exception:
    USE_PDFMINER = False

ENV = os.getenv("APP_ENV", "DEV")

if ENV == "DEV":
    BASE_PATH = os.getcwd()  # o una ruta fixa local
else:
    BASE_PATH = "/app/dades"  # ruta dins el contenidor en producció

ruta = os.path.join(BASE_PATH, "Certificats/Certificats_entreno")

DOC_EXTS = {".pdf", ".doc", ".docx", ".txt", ".xls", ".xlsx", ".ppt", ".pptx"}

# Funció per llegir un PDF de manera asíncrona
async def llegir_pdf(ruta_pdf):
    # Si hi ha pdfminer, fem servir paràmetres de layout per evitar espais erronis
    if USE_PDFMINER:
        laparams = LAParams(
            word_margin=0.05,  # més petit => menys espais “inventats”
            char_margin=2.0,
            line_margin=0.5,
        )
        # Executem pdfminer en un fil separat
        return await asyncio.to_thread(pdfminer_extract_text, ruta_pdf, laparams=laparams)

    # Fallback a PyPDF2
    def processar_pypdf2():
        with open(ruta_pdf, "rb") as file:
            reader = PyPDF2.PdfReader(file)
            num_pages = len(reader.pages)
            final_text = ""
            for i in range(num_pages):
                page = reader.pages[i]
                text = page.extract_text()
                final_text += text or ""
            return final_text

    # Executem PyPDF2 en un fil separat
    return await asyncio.to_thread(processar_pypdf2)

# Funció per llistar documents de manera asíncrona
async def llistar_documents(path: str, extensions=None, recursive: bool = True):
    path = os.path.abspath(path)
    if not os.path.exists(path):
        print(f"La ruta no existeix: {path}")
        return []

    resultats = []
    if recursive:
        # Executar os.walk en un fil separat
        for root, _, files in await asyncio.to_thread(os.walk, path):
            for name in files:
                if not extensions or os.path.splitext(name)[1].lower() in extensions:
                    resultats.append(os.path.join(root, name))
    else:
        # Executar os.listdir en un fil separat
        noms = await asyncio.to_thread(os.listdir, path)
        for name in noms:
            full = os.path.join(path, name)
            if os.path.isfile(full):
                if not extensions or os.path.splitext(name)[1].lower() in extensions:
                    resultats.append(full)
    return resultats

# Pedaç: uneix espais “falsos” després d’una vocal accentuada (p. ex. LÓ PEZ -> LÓPEZ)
def arregla_trencaments_nom(linia: str) -> str:
    # Uneix espais entre una vocal accentuada i el següent bloc curt en majúscules
    return re.sub(r"(?<=[ÀÁÈÉÌÍÒÓÙÚ])\s+(?=[A-ZÑÇ]{2,4}\b)", "", linia)

# Funció síncrona per extreure informació
def extreure_info(text: str):
    # Extracció bàsica: nom i especialitat
    especialitat = text.split("\n")[9]
    especialitat = re.search(r":\s*(.+)", especialitat)
    nom = text.split("\n")[6]
    nom = arregla_trencaments_nom(nom.strip())

    try:
        especialitat = especialitat.group(1)
        if "GESTIÓ" in especialitat:
            especialitat = "GIO"
        elif "ARBITRATGE" in especialitat:
            especialitat = "AIE"
        elif "JOC" in especialitat:
            especialitat = "JIE"
    except Exception:
        nom = text.split("\n")[7]
        nom = arregla_trencaments_nom(nom.strip())
        especialitat = "PA"

    return nom, especialitat

# Funció asíncrona per copiar fitxers
async def copiar_fitxer(origen, desti):
    await asyncio.to_thread(shutil.copy2, origen, desti)

# Funció per processar un document
async def processar_document(p, dir_actual):
    try:
        # Obrim el document i el processem
        text = await llegir_pdf(p)
        #logging.info("text llegit: %s", text)  # Mostrem els primers 100 caràcters
        nom, especialitat = extreure_info(text)

        # Unim el nom amb barres baixes
        nom = nom.replace(" ", "_").replace("-", "_")

        # Guardem en una carpeta segons l'especialitat
        dir_especialitat = os.path.join(dir_actual, especialitat)
        os.makedirs(dir_especialitat, exist_ok=True)

        # Construïm la nova ruta
        nova_ruta = os.path.join(dir_especialitat, f"Certificat_{nom}_{especialitat}.pdf")
        await copiar_fitxer(p, nova_ruta)
        logging.info("Copiat: %s -> %s", p, nova_ruta)
    except Exception as e:
        logging.error("Error copiant %s: %s", p, e)

# Funció principal
async def main(ruta, output_dir, task_id: str | None = None):
    dir_actual = os.path.join(output_dir, "Certificats_generats")
    os.makedirs(dir_actual, exist_ok=True)

    await push_log(task_id, "Iniciant processament de documents...", 20)
    docs = await llistar_documents(ruta, extensions=DOC_EXTS, recursive=True)
    if not docs:
        await push_log(task_id, "No s'ha trobat cap document.", 100)
        return None

    #await push_log(task_id, "Documents trobats: %d", len(docs))
    tasks = [processar_document(p, dir_actual) for p in docs]
    await asyncio.gather(*tasks)

    return dir_actual

# Punt d'entrada
if __name__ == "__main__":
    output_dir = os.path.join(BASE_PATH, "Sortida")
    os.makedirs(output_dir, exist_ok=True)
    asyncio.run(main(ruta, output_dir))