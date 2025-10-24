import json
import sys
from fastapi import FastAPI, UploadFile, File, Header
from fastapi.responses import FileResponse, JSONResponse
from fastapi.responses import StreamingResponse
import shutil
import asyncio
import aiofiles
import tempfile, os
import io
from redis import asyncio as redis
import logging

logging.basicConfig(level=logging.INFO)

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
r = redis.from_url(REDIS_URL, encoding="utf-8", decode_responses=True)

app = FastAPI()

@app.get("/health")
def health():
    return {"status": "ok"}


async def push_log(task_id: str, msg: str, pct: int | None = None):
    if not task_id: 
        return
    data = {"message": msg}
    if pct is not None:
        data["progress"] = pct
    await r.publish(f"logs:{task_id}", json.dumps(data))

@app.post("/process-pdfs/")
async def process_pdfs(files: list[UploadFile] = File(...), x_task_id: str | None = Header(default=None)):
    # Crear un directori temporal per emmagatzemar els fitxers pujats
    with tempfile.TemporaryDirectory() as temp_dir:
        # Desa els fitxers pujats al directori tempora
        # l
        for file in files:
            file_path = os.path.join(temp_dir, file.filename)
            async with aiofiles.open(file_path, "wb") as f:  # Utilitzar aiofiles per escriptura asíncrona
                content = await file.read()
                await f.write(content)

        await push_log(x_task_id, "Processant documents...", 15)
        # Cridar la funció asíncrona main de main.py amb el directori temporal
        from main import main
        result_dir = await main(temp_dir, temp_dir, x_task_id)  # Crida asíncrona a main

        if not result_dir:
            await push_log(x_task_id, "No s'ha pogut processar cap certificat.", 100)
            return JSONResponse(
                {"status": "error", "message": "No s'ha pogut processar cap certificat."},
                status_code=400,
            )

        await push_log(x_task_id, "Certificats generats. Creant arxiu ZIP...", 90)
        # Crear un arxiu ZIP amb els fitxers generats
        logging.info("Creant arxiu ZIP dels certificats generats...")
        zip_buffer = io.BytesIO()
        with tempfile.TemporaryDirectory() as temp_zip_dir:
            zip_path = os.path.join(temp_zip_dir, "certificats_generats.zip")
            await asyncio.to_thread(
                shutil.make_archive,
                base_name=zip_path.replace(".zip", ""),  # Nom sense extensió
                format="zip",
                root_dir=result_dir,  # Carpeta "Certificats_generats" a comprimir
            )
            async with aiofiles.open(zip_path, "rb") as zip_file:  # Lectura asíncrona del fitxer ZIP
                zip_buffer.write(await zip_file.read())
            zip_buffer.seek(0)

        # Retornar el fitxer ZIP com a resposta
        return StreamingResponse(
            zip_buffer,
            media_type="application/zip",
            headers={"Content-Disposition": "attachment; filename=certificats_generats.zip"},
        )