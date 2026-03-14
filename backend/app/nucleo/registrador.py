"""
Módulo: nucleo/registrador.py
Responsabilidade: Configuração de logging estruturado em JSON.
Todos os logs incluem contexto: modulo, usuario_id, persona_id, etc.
Nunca loga valores sensíveis (senhas, tokens, credenciais).
"""
import logging
import sys
from typing import Any

from pythonjsonlogger import jsonlogger

from app.nucleo.config import obter_configuracoes

_cfg = obter_configuracoes()


class FiltroCamposSensiveis(logging.Filter):
    """Remove campos sensíveis de todos os registros de log."""

    CAMPOS_SENSIVEIS = {
        "senha", "password", "token", "secret", "api_key",
        "credenciais", "encryption_key", "jwt_secret",
    }

    def filter(self, record: logging.LogRecord) -> bool:
        # Sanitiza kwargs extras que podem ter sido passados
        if hasattr(record, "__dict__"):
            for campo in self.CAMPOS_SENSIVEIS:
                if campo in record.__dict__:
                    record.__dict__[campo] = "***REDACTED***"
        return True


def configurar_logging() -> None:
    """
    Configura o sistema de logging da aplicação.
    Formato JSON estruturado com campos de contexto padrão.
    Chamado uma única vez na inicialização do FastAPI.
    """
    nivel = getattr(logging, _cfg.log_level.upper(), logging.INFO)

    # Formatter JSON
    class FormatterContexto(jsonlogger.JsonFormatter):
        def add_fields(
            self,
            log_record: dict[str, Any],
            record: logging.LogRecord,
            message_dict: dict[str, Any],
        ) -> None:
            super().add_fields(log_record, record, message_dict)
            log_record["nivel"] = record.levelname
            log_record["modulo"] = record.name
            log_record["ambiente"] = _cfg.ambiente
            # Campos de contexto adicionados via extra={} no logger
            for campo in ("usuario_id", "persona_id", "oferta_id", "acao"):
                if campo in record.__dict__:
                    log_record[campo] = record.__dict__[campo]

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        FormatterContexto("%(timestamp)s %(nivel)s %(modulo)s %(message)s")
    )
    handler.addFilter(FiltroCamposSensiveis())

    logging.basicConfig(level=nivel, handlers=[handler])

    # Silenciar loggers muito verbosos de libs externas
    logging.getLogger("sqlalchemy.engine").setLevel(
        logging.WARNING if _cfg.em_producao else logging.INFO
    )
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("celery").setLevel(logging.INFO)


def obter_logger(nome: str) -> logging.Logger:
    """
    Fábrica de logger com nome de módulo padronizado.
    Uso: logger = obter_logger("afiliadoia.modulos.scraper.mercado_livre")
    """
    return logging.getLogger(nome)
