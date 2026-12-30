"""python -m deriva.web  ->  http://127.0.0.1:8600"""
import uvicorn

# Solo este ordenador: los casos no salen de él y no hay control de acceso.
uvicorn.run("deriva.web.servidor:app", host="127.0.0.1", port=8600, log_level="warning")
