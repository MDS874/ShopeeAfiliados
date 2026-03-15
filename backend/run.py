"""
Ponto de entrada para executar o backend localmente no Windows.
Configura o event loop ANTES do uvicorn iniciar (psycopg v3 async
não funciona com ProactorEventLoop do Windows).
"""
import asyncio
import sys

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import uvicorn  # noqa: E402 — importar DEPOIS de configurar a policy

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8080,
        reload=False,
        log_level="info",
    )
