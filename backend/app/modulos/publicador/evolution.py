"""
Módulo: modulos/publicador/evolution.py
Responsabilidade: Provisionamento de instâncias Evolution API e envio de mensagens.
Usa Docker SDK Python para gerenciar containers dinamicamente.
Implementação completa: Fase 3 (provisionamento) e Fase 4 (envio)

Especificação de provisionamento (seção 9.2 do documento técnico):
  - Imagem: evolution-api-custom:v2.3.7 (Node 20 + app v2.3.7)
  - Nome do container: evolution_{usuario_id}
  - Rede: afiliadoia_rede
  - Restart policy: unless-stopped
  - Token: UUID v4 gerado e armazenado em instancias_whatsapp
"""
import logging
import re
import uuid
from typing import Optional
from urllib.parse import urlparse

import httpx

from app.nucleo.config import obter_configuracoes
from app.nucleo.registrador import obter_logger
from app.nucleo.seguranca import gerar_token_api

logger = obter_logger("afiliadoia.modulos.publicador.evolution")
_cfg = obter_configuracoes()


def _evolution_db_url() -> str:
    """Constrói URL do banco evolution_api a partir do DATABASE_URL da app.

    Troca o nome do banco de 'afiliadoia' para 'evolution_api',
    e 'banco' → 'localhost:5433' quando rodando no host (dev).
    """
    url = _cfg.database_url_sync  # usa sync (psycopg)
    parsed = urlparse(url)
    # Ajustar host: dentro do Docker é "banco:5432", no host é "localhost:5433"
    host = parsed.hostname or "localhost"
    port = parsed.port or 5432
    if host in ("banco", "afiliadoia_banco"):
        host = "localhost"
        port = 5433
    return (
        f"postgresql://{parsed.username}:{parsed.password}"
        f"@{host}:{port}/evolution_api"
    )


def provisionar_instancia(usuario_id: str, token: str) -> dict:
    """
    Provisiona container Evolution API para o usuário.
    Conforme especificação da seção 9.2 do documento técnico.

    Args:
        usuario_id: UUID do usuário (string) — usado no nome do container
        token: UUID v4 gerado — autenticação da instância

    Returns:
        Dict com container_id, status e porta_host (porta mapeada no host)

    Raises:
        DockerException: Se o Docker não estiver disponível ou criação falhar
    """
    import docker
    from docker.errors import DockerException
    try:
        cliente = docker.from_env()
        container = cliente.containers.run(
            image="evolution-api-custom:v2.3.7",
            name=f"evolution_{usuario_id}",
            detach=True,
            environment={
                "AUTHENTICATION_API_KEY": token,
                "DATABASE_ENABLED": "true",
                "DATABASE_PROVIDER": "postgresql",
                "DATABASE_CONNECTION_URI": (
                    "postgresql://afiliadoia:afiliadoia_senha"
                    "@afiliadoia_banco:5432/evolution_api"
                ),
                "CACHE_REDIS_ENABLED": "true",
                "CACHE_REDIS_URI": "redis://afiliadoia_cache:6379/3",
                "CACHE_REDIS_PREFIX_KEY": f"evo_{usuario_id[:8]}",
                "CACHE_LOCAL_ENABLED": "false",
                "LOG_LEVEL": "DEBUG",
                "LOG_BAILEYS": "error",
            },
            network=_cfg.docker_network,
            restart_policy={"Name": "unless-stopped"},
            ports={"8080/tcp": None},  # Porta dinâmica no host
        )

        # Reload para obter port bindings atualizados
        container.reload()
        port_bindings = container.attrs.get("NetworkSettings", {}).get("Ports", {})
        porta_8080 = port_bindings.get("8080/tcp")
        porta_host = int(porta_8080[0]["HostPort"]) if porta_8080 else None

        logger.info(
            "Instância Evolution API provisionada",
            extra={
                "usuario_id": usuario_id,
                "container_id": container.id,
                "porta_host": porta_host,
            },
        )
        return {
            "container_id": container.id,
            "status": container.status,
            "porta_host": porta_host,
        }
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

    async def enviar_imagem_com_legenda(
        self,
        id_grupo: str,
        media_url: str,
        legenda: str,
    ) -> dict:
        """
        Envia imagem com legenda para um grupo WhatsApp.
        Usa endpoint sendMedia da Evolution API.
        """
        url = f"{self.base_url}/message/sendMedia/{self.instancia}"
        payload = {
            "number": id_grupo,
            "mediatype": "image",
            "media": media_url,
            "caption": legenda,
        }
        async with httpx.AsyncClient(timeout=30.0) as cliente:
            resposta = await cliente.post(url, json=payload, headers=self._headers())
            resposta.raise_for_status()
            logger.debug(
                "Imagem com legenda enviada para grupo %s",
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

    async def obter_numero_conectado(self) -> str | None:
        """
        Obtém o número WhatsApp conectado (ownerJid) via fetchInstances.
        Returns:
            Número limpo (ex: '554998280609') ou None se não encontrado.
        """
        url = f"{self.base_url}/instance/fetchInstances"
        try:
            async with httpx.AsyncClient(timeout=10.0) as cliente:
                resposta = await cliente.get(
                    url,
                    headers=self._headers(),
                    params={"instanceName": self.instancia},
                )
                resposta.raise_for_status()
                dados = resposta.json()
                # Pode retornar lista ou objeto único
                inst = dados[0] if isinstance(dados, list) else dados
                owner_jid = inst.get("ownerJid", "") or ""
                if owner_jid:
                    return owner_jid.replace("@s.whatsapp.net", "").strip()
        except Exception:
            logger.debug("Não foi possível obter ownerJid", exc_info=True)
        return None

    async def criar_grupo(self, subject: str, participants: list[str]) -> dict:
        """
        Cria um novo grupo WhatsApp via Evolution API.
        Args:
            subject: Nome do grupo
            participants: Lista de números de telefone (sem @s.whatsapp.net)
        Returns:
            Dict com id (JID do grupo), subject, size, participants, etc.
        Raises:
            httpx.HTTPStatusError: se a API retornar erro 4xx/5xx
        """
        url = f"{self.base_url}/group/create/{self.instancia}"
        payload = {"subject": subject, "participants": participants}
        async with httpx.AsyncClient(timeout=30.0) as cliente:
            resposta = await cliente.post(url, json=payload, headers=self._headers())
            resposta.raise_for_status()
            logger.info(
                "Grupo criado: %s",
                subject,
                extra={"instancia": self.instancia},
            )
            return resposta.json()

    async def obter_info_grupo(self, group_jid: str) -> dict:
        """
        Obtém informações detalhadas de um grupo (nome, descrição, foto, participantes).
        """
        url = f"{self.base_url}/group/findGroupInfos/{self.instancia}"
        async with httpx.AsyncClient(timeout=15.0) as cliente:
            resposta = await cliente.get(
                url, headers=self._headers(), params={"groupJid": group_jid}
            )
            resposta.raise_for_status()
            return resposta.json()

    async def atualizar_nome_grupo(self, group_jid: str, subject: str) -> dict:
        """Atualiza o nome (subject) de um grupo."""
        url = f"{self.base_url}/group/updateGroupSubject/{self.instancia}"
        async with httpx.AsyncClient(timeout=15.0) as cliente:
            resposta = await cliente.post(
                url, json={"groupJid": group_jid, "subject": subject}, headers=self._headers()
            )
            resposta.raise_for_status()
            return resposta.json()

    async def atualizar_descricao_grupo(self, group_jid: str, description: str) -> dict:
        """Atualiza a descrição de um grupo."""
        url = f"{self.base_url}/group/updateGroupDescription/{self.instancia}"
        async with httpx.AsyncClient(timeout=15.0) as cliente:
            resposta = await cliente.post(
                url, json={"groupJid": group_jid, "description": description}, headers=self._headers()
            )
            resposta.raise_for_status()
            return resposta.json()

    async def atualizar_foto_grupo(self, group_jid: str, image: str) -> dict:
        """Atualiza a foto de um grupo (aceita URL ou base64 com data URI prefix)."""
        url = f"{self.base_url}/group/updateGroupPicture/{self.instancia}"
        # Se recebeu data URI (data:image/...;base64,...), extrair o base64 puro
        image_payload = image
        if image.startswith("data:"):
            import re
            match = re.match(r"data:[^;]+;base64,(.+)", image, re.DOTALL)
            if match:
                image_payload = match.group(1)
        async with httpx.AsyncClient(timeout=30.0) as cliente:
            resposta = await cliente.post(
                url, json={"groupJid": group_jid, "image": image_payload}, headers=self._headers()
            )
            resposta.raise_for_status()
            return resposta.json()

    async def listar_grupos(self) -> list[dict]:
        """
        Lista grupos WhatsApp disponíveis na instância.
        Usado durante o onboarding para o usuário selecionar seus grupos.

        Estratégia:
          1. Tenta a REST API /group/fetchAllGroups (query live ao WhatsApp)
          2. Se timeout (comum em v2.3.7 durante sincronização), consulta
             diretamente o banco PostgreSQL do Evolution API como fallback.

        Returns:
            Lista de dicts com id, subject (nome) e participants
        """
        # ── Tentativa 1: REST API (query live WhatsApp via Baileys) ──
        try:
            url = f"{self.base_url}/group/fetchAllGroups/{self.instancia}"
            async with httpx.AsyncClient(timeout=5.0) as cliente:
                resposta = await cliente.get(
                    url,
                    headers=self._headers(),
                    params={"getParticipants": "false"},
                )
                resposta.raise_for_status()
                dados = resposta.json()
                if isinstance(dados, list):
                    return dados
                return dados.get("groups", [])
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            logger.warning(
                "fetchAllGroups timeout/erro, usando fallback via DB: %s",
                str(exc),
            )
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "fetchAllGroups HTTP %s, usando fallback via DB",
                exc.response.status_code,
            )

        # ── Fallback: Query direta ao banco evolution_api ──
        return await self._listar_grupos_via_db()

    async def _listar_grupos_via_db(self) -> list[dict]:
        """
        Consulta grupos diretamente no banco PostgreSQL do Evolution API.
        Filtra chats com remoteJid terminando em @g.us e vinculados à instância.
        """
        import psycopg

        db_url = _evolution_db_url()
        logger.debug("Consultando grupos via DB: %s", db_url.split("@")[-1])

        query = """
            SELECT c."remoteJid", c."name"
            FROM "Chat" c
            JOIN "Instance" i ON c."instanceId" = i.id
            WHERE i."name" = %s
              AND c."remoteJid" LIKE '%%@g.us'
            ORDER BY c."name" NULLS LAST
        """

        grupos = []
        try:
            # psycopg 3 (já instalado como dependência do SQLAlchemy+psycopg)
            with psycopg.connect(db_url) as conn:
                with conn.cursor() as cur:
                    cur.execute(query, (self.instancia,))
                    for row in cur.fetchall():
                        remote_jid, nome = row
                        grupos.append({
                            "id": remote_jid,
                            "subject": nome or "Sem nome",
                            "participants": [],
                        })
            logger.info(
                "Grupos obtidos via DB: %d encontrados",
                len(grupos),
            )
        except Exception:
            logger.error("Falha ao consultar grupos via DB", exc_info=True)
            raise

        return grupos
