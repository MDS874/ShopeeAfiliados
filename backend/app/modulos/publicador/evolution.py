"""
Módulo: modulos/publicador/evolution.py
Responsabilidade: Provisionamento de instâncias Evolution API e envio de mensagens.
Usa Docker SDK Python para gerenciar containers dinamicamente.
Implementação completa: Fase 3 (provisionamento) e Fase 4 (envio)

Especificação de provisionamento (seção 9.2 do documento técnico):
  - Imagem: atendai/evolution-api:latest
  - Nome do container: evolution_{usuario_id}
  - Rede: afiliadoia_rede
  - Restart policy: unless-stopped
  - Token: UUID v4 gerado e armazenado em instancias_whatsapp
"""
import logging
import uuid
from typing import Optional

import httpx

from app.nucleo.config import obter_configuracoes
from app.nucleo.registrador import obter_logger
from app.nucleo.seguranca import gerar_token_api

logger = obter_logger("afiliadoia.modulos.publicador.evolution")
_cfg = obter_configuracoes()


def provisionar_instancia(usuario_id: str, token: str) -> dict:
    """
    Provisiona container Evolution API para o usuário.
    Conforme especificação da seção 9.2 do documento técnico.

    Args:
        usuario_id: UUID do usuário (string) — usado no nome do container
        token: UUID v4 gerado — autenticação da instância

    Returns:
        Dict com container_id e status

    Raises:
        DockerException: Se o Docker não estiver disponível ou criação falhar
    """
    import docker
    from docker.errors import DockerException
    try:
        cliente = docker.from_env()
        container = cliente.containers.run(
            image="atendai/evolution-api:latest",
            name=f"evolution_{usuario_id}",
            detach=True,
            environment={
                "AUTHENTICATION_API_KEY": token,
                "DATABASE_ENABLED": "true",
            },
            network=_cfg.docker_network,
            restart_policy={"Name": "unless-stopped"},
        )
        logger.info(
            "Instância Evolution API provisionada",
            extra={"usuario_id": usuario_id, "container_id": container.id},
        )
        return {"container_id": container.id, "status": container.status}
    except DockerException as exc:
        logger.error(
            "Falha ao provisionar instância Evolution API",
            extra={"usuario_id": usuario_id},
            exc_info=True,
        )
        raise


def desprovisionar_instancia(usuario_id: str) -> bool:
    """
    Remove container Evolution API do usuário.
    Chamado no cancelamento/suspensão da conta.

    Returns:
        True se removido com sucesso, False se não encontrado.
    """
    import docker
    from docker.errors import DockerException, NotFound
    try:
        cliente = docker.from_env()
        container = cliente.containers.get(f"evolution_{usuario_id}")
        container.stop()
        container.remove()
        logger.info(
            "Instância Evolution API removida",
            extra={"usuario_id": usuario_id},
        )
        return True
    except NotFound:
        logger.warning(
            "Container não encontrado para remoção",
            extra={"usuario_id": usuario_id},
        )
        return False
    except DockerException as exc:
        logger.error(
            "Falha ao remover instância Evolution API",
            extra={"usuario_id": usuario_id},
            exc_info=True,
        )
        raise


class ClienteEvolutionAPI:
    """
    Cliente HTTP para a Evolution API de uma instância específica.
    Responsável por: enviar mensagens, obter status, listar grupos.
    """

    def __init__(self, base_url: str, token: str, instancia: str = "default") -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.instancia = instancia

    def _headers(self) -> dict:
        return {"apikey": self.token, "Content-Type": "application/json"}

    async def enviar_mensagem(
        self,
        id_grupo: str,
        mensagem: str,
    ) -> dict:
        """
        Envia mensagem de texto para um grupo WhatsApp.
        Args:
            id_grupo: ID do grupo no formato WhatsApp (ex: 120363XXXXXX@g.us)
            mensagem: Texto da mensagem (máx 300 chars + link)
        Returns:
            Resposta da Evolution API com status do envio
        Raises:
            httpx.HTTPStatusError: se a API retornar erro 4xx/5xx
        """
        url = f"{self.base_url}/message/sendText/{self.instancia}"
        payload = {"number": id_grupo, "text": mensagem}
        async with httpx.AsyncClient(timeout=30.0) as cliente:
            resposta = await cliente.post(url, json=payload, headers=self._headers())
            resposta.raise_for_status()
            logger.debug(
                "Mensagem enviada para grupo %s",
                id_grupo,
                extra={"instancia": self.instancia},
            )
            return resposta.json()

    async def obter_status_conexao(self) -> str:
        """
        Verifica status da conexão WhatsApp.
        Returns:
            'open' = conectado, 'close' = desconectado, 'connecting' = aguardando QR
        """
        url = f"{self.base_url}/instance/connectionState/{self.instancia}"
        async with httpx.AsyncClient(timeout=15.0) as cliente:
            resposta = await cliente.get(url, headers=self._headers())
            resposta.raise_for_status()
            dados = resposta.json()
            # Evolution API v2: {"instance": {"instanceName": ..., "state": "open"}}
            return dados.get("instance", {}).get("state", "close")

    async def listar_grupos(self) -> list[dict]:
        """
        Lista grupos WhatsApp disponíveis na instância.
        Usado durante o onboarding para o usuário selecionar seus grupos.
        Returns:
            Lista de dicts com id, subject (nome) e participants
        """
        url = f"{self.base_url}/group/fetchAllGroups/{self.instancia}"
        async with httpx.AsyncClient(timeout=30.0) as cliente:
            resposta = await cliente.get(
                url,
                headers=self._headers(),
                params={"getParticipants": "false"},
            )
            resposta.raise_for_status()
            dados = resposta.json()
            # Evolution API v2 retorna lista de grupos diretamente
            if isinstance(dados, list):
                return dados
            return dados.get("groups", [])
