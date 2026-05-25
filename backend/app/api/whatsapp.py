"""
Módulo: api/whatsapp.py
Responsabilidade: Endpoints de gerenciamento da instância WhatsApp do usuário.
Permite provisionar instância (container Evolution API), consultar status,
obter QR Code para conexão e listar grupos do WhatsApp conectado.
"""
import asyncio
import logging
import uuid as uuid_mod
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.nucleo.banco import obter_sessao
from app.nucleo.dependencias import obter_usuario_atual
from app.esquemas.comum import RespostaBase
from app.nucleo.config import obter_configuracoes
from pydantic import BaseModel, Field

roteador = APIRouter()
logger = logging.getLogger("afiliadoia.whatsapp")
_cfg = obter_configuracoes()


# ── Schemas locais (não precisam ir em esquemas/) ────────────────────────

class CriarGrupoRequest(BaseModel):
    """Body para POST /whatsapp/grupos/criar"""
    subject: str = Field(..., min_length=1, max_length=100, description="Nome do grupo")
    description: str = Field("", max_length=2048, description="Descrição do grupo (opcional)")
    participants: list[str] = Field(default_factory=list, description="Números de telefone. Vazio = só você.")
    image_url: str = Field("", description="URL de imagem para foto do grupo (opcional)")
    image_base64: str = Field("", description="Imagem em base64 (data:image/...) — prioridade sobre image_url")


class EditarGrupoRequest(BaseModel):
    """Body para PUT /whatsapp/grupos/editar"""
    group_jid: str = Field(..., description="ID do grupo (ex: 120363...@g.us)")
    subject: str | None = Field(None, max_length=100, description="Novo nome do grupo")
    description: str | None = Field(None, max_length=2048, description="Nova descrição do grupo")
    image_url: str | None = Field(None, description="URL da nova foto do grupo")
    image_base64: str | None = Field(None, description="Imagem em base64 (data:image/...) — prioridade sobre image_url")


class PairingCodeRequest(BaseModel):
    """Body para POST /whatsapp/pairing-code"""
    numero: str = Field(
        ...,
        min_length=10,
        max_length=20,
        description="Número WhatsApp no formato internacional, apenas dígitos (ex: 5511999999999)",
    )



# ── Helpers ──────────────────────────────────────────────────────────────

async def _obter_instancia(usuario_id, sessao: AsyncSession):
    """Carrega instância WhatsApp do usuário, ou None."""
    from app.modelos.instancia_whatsapp import InstanciaWhatsapp
    resultado = await sessao.execute(
        select(InstanciaWhatsapp).where(InstanciaWhatsapp.usuario_id == usuario_id)
    )
    return resultado.scalar_one_or_none()


def _base_url_instancia(instancia) -> str:
    """Retorna a base URL do container Evolution API compartilhado."""
    return _cfg.evolution_api_base_url


def _criar_cliente(instancia):
    """Cria ClienteEvolutionAPI para a instância."""
    from app.modulos.publicador.evolution import ClienteEvolutionAPI
    base_url = _base_url_instancia(instancia)
    return ClienteEvolutionAPI(
        base_url=base_url,
        token=instancia.token_api,
        instancia=f"evolution_{instancia.usuario_id}",
    )


# ── POST /whatsapp/provisionar ───────────────────────────────────────────

@roteador.post(
    "/provisionar",
    response_model=RespostaBase[dict],
    status_code=status.HTTP_201_CREATED,
    summary="Provisionar instância WhatsApp",
)
async def provisionar(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Cria container Docker Evolution API dedicado ao usuário.
    Retorna 409 se já existir uma instância provisionada.
    """
    from app.modelos.instancia_whatsapp import InstanciaWhatsapp, StatusInstancia
    from app.modulos.publicador.evolution import provisionar_instancia

    existente = await _obter_instancia(usuario.id, sessao)
    if existente:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Instância WhatsApp já provisionada. Use GET /whatsapp/status para verificar.",
        )

    token_api = str(uuid_mod.uuid4())

    try:
        resultado = provisionar_instancia(str(usuario.id), token_api)
    except Exception as exc:
        logger.error("Falha ao provisionar instância", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Não foi possível provisionar a instância WhatsApp. Tente novamente.",
        )

    nova_instancia = InstanciaWhatsapp(
        usuario_id=usuario.id,
        container_id=resultado.get("container_id"),
        porta_host=resultado.get("porta_host"),
        token_api=token_api,
        status=StatusInstancia.PENDENTE,
    )
    sessao.add(nova_instancia)
    await sessao.commit()
    await sessao.refresh(nova_instancia)

    logger.info("Instância provisionada", extra={"usuario_id": str(usuario.id)})
    return RespostaBase.sucesso({
        "id": str(nova_instancia.id),
        "status": nova_instancia.status.value,
        "container_id": nova_instancia.container_id,
    })


# ── GET /whatsapp/status ─────────────────────────────────────────────────

@roteador.get(
    "/status",
    response_model=RespostaBase[dict],
    summary="Status da instância WhatsApp",
)
async def obter_status(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Retorna status da instância: pendente, conectado, desconectado.
    Se não houver instância, retorna {provisionada: false}.
    Também tenta atualizar o status consultando a Evolution API.
    """
    from app.modelos.instancia_whatsapp import StatusInstancia

    instancia = await _obter_instancia(usuario.id, sessao)
    if not instancia:
        return RespostaBase.sucesso({
            "provisionada": False,
            "status": None,
            "numero_whatsapp": None,
        })

    # Verificar se a instância ainda existe na Evolution API
    # Começa True (otimista): só remove se a Evolution API CONFIRMAR ausência (200 + lista sem a instância).
    # Respostas não-200 (401, 403, 500) ou exceções mantêm True para não apagar indevidamente.
    instancia_existe = True
    instancia_nome = f"evolution_{usuario.id}"
    base_url = _base_url_instancia(instancia)
    try:
        import httpx as _httpx
        async with _httpx.AsyncClient(timeout=5.0) as http:
            r = await http.get(
                f"{base_url}/instance/fetchInstances",
                headers={"apikey": _cfg.evolution_api_key},
            )
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, list):
                    # Evolution API v2 usa "name"; v1 usa "instanceName" ou "instance.instanceName"
                    instancia_existe = any(
                        i.get("name") == instancia_nome
                        or i.get("instanceName") == instancia_nome
                        or i.get("instance", {}).get("instanceName") == instancia_nome
                        for i in data
                    )
                # Se retornou 200 mas não é lista, não podemos confirmar — mantém True
    except Exception:
        logger.debug("Não foi possível verificar instância na Evolution API", exc_info=True)
        # instancia_existe já é True — não remove

    if not instancia_existe:
        await sessao.delete(instancia)
        await sessao.commit()
        logger.info("Registro órfão de instância removido", extra={"usuario_id": str(usuario.id)})
        return RespostaBase.sucesso({
            "provisionada": False,
            "status": None,
            "numero_whatsapp": None,
        })

    # Tentar atualizar status via Evolution API (best-effort)
    status_atual = instancia.status.value
    try:
        cliente = _criar_cliente(instancia)
        estado = await cliente.obter_status_conexao()
        mapa = {"open": StatusInstancia.CONECTADO, "close": StatusInstancia.DESCONECTADO}
        novo_status = mapa.get(estado, StatusInstancia.PENDENTE)
        atualizar = False
        if novo_status != instancia.status:
            instancia.status = novo_status
            atualizar = True
        # Salvar número conectado (ownerJid) se ainda não temos
        if novo_status == StatusInstancia.CONECTADO and not instancia.numero_whatsapp:
            try:
                numero = await cliente.obter_numero_conectado()
                if numero:
                    instancia.numero_whatsapp = numero
                    atualizar = True
                    logger.info("Número WhatsApp salvo: %s", numero)
            except Exception:
                logger.debug("Não foi possível obter número conectado", exc_info=True)
        if atualizar:
            await sessao.commit()
        status_atual = novo_status.value
    except Exception:
        logger.debug("Não foi possível consultar Evolution API para status", exc_info=True)

    return RespostaBase.sucesso({
        "provisionada": True,
        "status": status_atual,
        "numero_whatsapp": instancia.numero_whatsapp,
    })


# ── GET /whatsapp/qrcode ─────────────────────────────────────────────────

@roteador.get(
    "/qrcode",
    response_model=RespostaBase[dict],
    summary="QR Code para conexão WhatsApp",
)
async def obter_qrcode(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Retorna QR Code (base64) da Evolution API para o usuário escanear.
    A instância deve ter sido provisionada antes (POST /whatsapp/provisionar).
    """
    import httpx

    instancia = await _obter_instancia(usuario.id, sessao)
    if not instancia:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nenhuma instância WhatsApp provisionada. Use POST /whatsapp/provisionar primeiro.",
        )

    instancia_nome = f"evolution_{usuario.id}"
    base_url = _base_url_instancia(instancia)
    # Operações de instância usam o token da instância; criação usa a chave global (admin)
    instance_headers = {"apikey": instancia.token_api}
    admin_headers = {"apikey": _cfg.evolution_api_key}

    try:
        async with httpx.AsyncClient(timeout=15.0) as http:
            # 1) Garantir que a instância existe na Evolution API (idempotente)
            #    Criação é operação admin → usa chave global.
            #    Se já existir, retorna 403/409 — ignoramos erros esperados.
            try:
                create_resp = await http.post(
                    f"{base_url}/instance/create",
                    json={
                        "instanceName": instancia_nome,
                        "token": instancia.token_api,
                        "integration": "WHATSAPP-BAILEYS",
                        "qrcode": True,
                    },
                    headers=admin_headers,
                )
                # Se criou agora, pode já vir com QR
                if create_resp.status_code in (200, 201):
                    create_data = create_resp.json()
                    qr_from_create = create_data.get("qrcode", {}).get("base64") or create_data.get("base64")
                    if qr_from_create:
                        return RespostaBase.sucesso({
                            "qr_base64": qr_from_create,
                            "pairing_code": create_data.get("qrcode", {}).get("pairingCode") or create_data.get("pairingCode"),
                        })
            except Exception:
                logger.debug("Tentativa de criar instância na Evolution API (pode já existir)", exc_info=True)

            # 2) Chamar connect para obter QR code
            url = f"{base_url}/instance/connect/{instancia_nome}"
            resp = await http.get(url, headers=instance_headers)
            resp.raise_for_status()
            dados = resp.json()

        # Evolution API v2 retorna {base64: "...", pairingCode: "..."}
        qr_base64 = dados.get("base64") or dados.get("qrcode", {}).get("base64")
        pairing_code = dados.get("pairingCode")

        return RespostaBase.sucesso({
            "qr_base64": qr_base64,
            "pairing_code": pairing_code,
        })
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Instância não encontrada na Evolution API.",
            )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Erro ao comunicar com a Evolution API.",
        )
    except Exception:
        logger.error("Erro ao obter QR Code", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Não foi possível obter o QR Code.",
        )


# ── POST /whatsapp/pairing-code ──────────────────────────────────────────

@roteador.post(
    "/pairing-code",
    response_model=RespostaBase[dict],
    summary="Solicitar código de pareamento WhatsApp (sem QR Code)",
)
async def solicitar_pairing_code(
    body: PairingCodeRequest,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Solicita um código de pareamento numérico de 8 dígitos via Evolution API.
    Alternativa ao QR Code — ideal para usuários mobile.

    Fluxo:
      1. Chama POST /instance/connect/{instanceName} com o número do usuário
      2. Evolution API retorna pairingCode (8 dígitos)
      3. Usuário digita o código em WhatsApp > Dispositivos vinculados > Conectar com número
    """
    import re
    import httpx

    # Sanitizar: só dígitos
    numero_limpo = re.sub(r"\D", "", body.numero)
    if len(numero_limpo) < 10 or len(numero_limpo) > 15:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Número inválido. Use formato internacional com código do país (ex: 5511999999999).",
        )

    instancia = await _obter_instancia(usuario.id, sessao)
    if not instancia:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nenhuma instância WhatsApp provisionada. Use POST /whatsapp/provisionar primeiro.",
        )

    instancia_nome = f"evolution_{usuario.id}"
    base_url = _base_url_instancia(instancia)
    instance_headers = {"apikey": instancia.token_api}
    admin_headers = {"apikey": _cfg.evolution_api_key}

    try:
        async with httpx.AsyncClient(timeout=30.0) as http:
            # Para pairing code, a instância precisa estar em modo sem QR (qrcode: false).
            # Deletar e recriar garante estado limpo — caso já exista com qrcode: true.
            try:
                del_resp = await http.delete(
                    f"{base_url}/instance/delete/{instancia_nome}",
                    headers=admin_headers,
                )
                logger.debug("Delete pré-pairing: status=%s", del_resp.status_code)
                # Aguarda o DB propagar o delete antes de recriar
                await asyncio.sleep(1)
            except Exception:
                logger.debug("Delete da instância antes do pairing (pode não existir)", exc_info=True)

            create_resp = await http.post(
                f"{base_url}/instance/create",
                json={
                    "instanceName": instancia_nome,
                    "token": instancia.token_api,
                    "integration": "WHATSAPP-BAILEYS",
                    "qrcode": False,   # OBRIGATÓRIO para pairing code funcionar
                },
                headers=admin_headers,
            )
            logger.debug("Create para pairing: status=%s", create_resp.status_code)
            if create_resp.status_code == 403:
                # 403 = já existe no DB (delete ainda propagando); aguarda e tenta de novo
                await asyncio.sleep(2)
                create_resp = await http.post(
                    f"{base_url}/instance/create",
                    json={
                        "instanceName": instancia_nome,
                        "token": instancia.token_api,
                        "integration": "WHATSAPP-BAILEYS",
                        "qrcode": False,
                    },
                    headers=admin_headers,
                )
                logger.debug("Create retry para pairing: status=%s", create_resp.status_code)

            # Aguarda socket inicializar antes de solicitar pairing code
            await asyncio.sleep(2)

            # Evolution API v2.3.7: pairing code via GET /instance/connect/{name}?number={phone}
            # POST /instance/connect NÃO EXISTE — apenas GET
            url = f"{base_url}/instance/connect/{instancia_nome}"
            resp = await http.get(url, params={"number": numero_limpo}, headers=instance_headers)
            resp.raise_for_status()
            dados = resp.json()

        pairing_code = dados.get("pairingCode") or dados.get("pairing_code")
        if not pairing_code:
            logger.warning("Evolution API não retornou pairingCode: %s", dados)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="A Evolution API não retornou o código de pareamento. Verifique se o número está correto e tente novamente.",
            )

        return RespostaBase.sucesso({
            "pairing_code": str(pairing_code),
            "numero": numero_limpo,
        })

    except HTTPException:
        raise
    except httpx.HTTPStatusError as exc:
        logger.error("Erro HTTP ao solicitar pairing code: %s", exc.response.text, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Erro ao comunicar com a Evolution API. Verifique se o número está correto.",
        )
    except Exception:
        logger.error("Erro ao solicitar pairing code", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Não foi possível obter o código de pareamento.",
        )


# ── GET /whatsapp/grupos ─────────────────────────────────────────────────

@roteador.get(
    "/grupos",
    response_model=RespostaBase[list],
    summary="Listar grupos WhatsApp da instância conectada",
)
async def listar_grupos_instancia(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Lista grupos WhatsApp diretamente da instância conectada via Evolution API.
    Usado no onboarding para o usuário selecionar grupos para vincular.
    Requer instância provisionada e status 'conectado'.
    """
    from app.modelos.instancia_whatsapp import StatusInstancia

    instancia = await _obter_instancia(usuario.id, sessao)
    if not instancia:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nenhuma instância WhatsApp provisionada.",
        )

    if instancia.status != StatusInstancia.CONECTADO:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="WhatsApp não conectado. Escaneie o QR Code primeiro.",
        )

    try:
        cliente = _criar_cliente(instancia)
        grupos_raw = await cliente.listar_grupos()
        # Normalizar resposta: id, nome, membros
        grupos = [
            {
                "id_grupo_whatsapp": g.get("id", ""),
                "nome": g.get("subject", g.get("name", "Sem nome")),
                "membros": len(g.get("participants", [])) if g.get("participants") else None,
            }
            for g in grupos_raw
        ]
        return RespostaBase.sucesso(grupos)
    except Exception:
        logger.error("Erro ao listar grupos da instância", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Erro ao consultar grupos do WhatsApp.",
        )


# ── POST /whatsapp/grupos/criar ───────────────────────────────────────────

@roteador.post(
    "/grupos/criar",
    response_model=RespostaBase[dict],
    status_code=status.HTTP_201_CREATED,
    summary="Criar novo grupo WhatsApp",
)
async def criar_grupo(
    body: CriarGrupoRequest,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Cria um novo grupo WhatsApp via Evolution API.
    Requer instância provisionada e status 'conectado'.
    Retorna dados do grupo criado (id, subject, participants).
    """
    from app.modelos.instancia_whatsapp import StatusInstancia

    instancia = await _obter_instancia(usuario.id, sessao)
    if not instancia:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nenhuma instância WhatsApp provisionada.",
        )

    if instancia.status != StatusInstancia.CONECTADO:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="WhatsApp não conectado. Escaneie o QR Code primeiro.",
        )

    # Garantir que o número do próprio usuário está na lista de participantes
    participantes = list(body.participants)
    cliente = _criar_cliente(instancia)

    # Obter número do usuário: DB primeiro, fallback para API
    numero_usuario = instancia.numero_whatsapp
    if not numero_usuario:
        try:
            numero_usuario = await cliente.obter_numero_conectado()
            if numero_usuario:
                instancia.numero_whatsapp = numero_usuario
                await sessao.commit()
                logger.info("Número WhatsApp salvo via criar_grupo: %s", numero_usuario)
        except Exception:
            logger.debug("Não foi possível obter número conectado", exc_info=True)

    if numero_usuario:
        numero_limpo = numero_usuario.replace("@s.whatsapp.net", "").strip()
        if numero_limpo and numero_limpo not in participantes:
            participantes.insert(0, numero_limpo)

    try:
        resultado = await cliente.criar_grupo(body.subject, participantes)
        grupo_jid = resultado.get("id", "")
        logger.info(
            "Grupo criado via API: %s",
            grupo_jid,
            extra={"usuario_id": str(usuario.id)},
        )

        # Aplicar descrição e foto após criação (se informados)
        if body.description.strip() and grupo_jid:
            try:
                await cliente.atualizar_descricao_grupo(grupo_jid, body.description.strip())
            except Exception:
                logger.warning("Falha ao definir descrição do grupo recém-criado", exc_info=True)

        imagem = (body.image_base64 or "").strip() or (body.image_url or "").strip()
        if imagem and grupo_jid:
            try:
                await cliente.atualizar_foto_grupo(grupo_jid, imagem)
            except Exception:
                logger.warning("Falha ao definir foto do grupo recém-criado", exc_info=True)

        return RespostaBase.sucesso({
            "id_grupo_whatsapp": grupo_jid,
            "nome": resultado.get("subject", body.subject),
            "membros": resultado.get("size", len(participantes)),
            "participantes": resultado.get("participants", []),
        })
    except Exception as exc:
        logger.error("Erro ao criar grupo WhatsApp", exc_info=True)
        detail = "Erro ao criar grupo no WhatsApp."
        # Tentar extrair mensagem da Evolution API
        if hasattr(exc, 'response'):
            try:
                err_data = exc.response.json()
                detail = err_data.get("message", detail)
            except Exception:
                pass
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=detail,
        )


# ── Helper: validar instância conectada ──────────────────────────────
async def _instancia_conectada(usuario_id, sessao: AsyncSession):
    """Valida e retorna instância conectada ou levanta HTTPException."""
    from app.modelos.instancia_whatsapp import StatusInstancia
    instancia = await _obter_instancia(usuario_id, sessao)
    if not instancia:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Nenhuma instância WhatsApp provisionada.")
    if instancia.status != StatusInstancia.CONECTADO:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="WhatsApp não conectado.")
    return instancia


# ── GET /whatsapp/grupos/info ─────────────────────────────────────────

@roteador.get(
    "/grupos/info",
    response_model=RespostaBase[dict],
    summary="Obter informações detalhadas de um grupo",
)
async def obter_info_grupo(
    group_jid: str,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Retorna informações do grupo: nome, descrição, foto, participantes.
    """
    instancia = await _instancia_conectada(usuario.id, sessao)
    try:
        cliente = _criar_cliente(instancia)
        info = await cliente.obter_info_grupo(group_jid)
        return RespostaBase.sucesso({
            "id_grupo_whatsapp": info.get("id", group_jid),
            "nome": info.get("subject", ""),
            "descricao": info.get("desc", "") or "",
            "foto_url": info.get("pictureUrl", "") or "",
            "membros": info.get("size", 0),
            "participantes": info.get("participants", []),
        })
    except Exception:
        logger.error("Erro ao obter info do grupo", exc_info=True)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Erro ao obter informações do grupo.")


# ── PUT /whatsapp/grupos/editar ───────────────────────────────────────

@roteador.put(
    "/grupos/editar",
    response_model=RespostaBase[dict],
    summary="Editar nome, descrição e foto de um grupo",
)
async def editar_grupo(
    body: EditarGrupoRequest,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Edita propriedades de um grupo WhatsApp existente.
    Campos None são ignorados (só atualiza o que foi enviado).
    """
    instancia = await _instancia_conectada(usuario.id, sessao)
    cliente = _criar_cliente(instancia)
    resultados = {}
    erros = []

    if body.subject is not None:
        try:
            await cliente.atualizar_nome_grupo(body.group_jid, body.subject)
            resultados["nome"] = "atualizado"
        except Exception:
            logger.error("Erro ao atualizar nome do grupo", exc_info=True)
            erros.append("nome")

    if body.description is not None:
        try:
            await cliente.atualizar_descricao_grupo(body.group_jid, body.description)
            resultados["descricao"] = "atualizado"
        except Exception:
            logger.error("Erro ao atualizar descrição do grupo", exc_info=True)
            erros.append("descricao")

    if body.image_base64 is not None or body.image_url is not None:
        imagem = (body.image_base64 or "").strip() or (body.image_url or "").strip()
        if imagem:
            try:
                await cliente.atualizar_foto_grupo(body.group_jid, imagem)
                resultados["foto"] = "atualizado"
            except Exception:
                logger.error("Erro ao atualizar foto do grupo", exc_info=True)
                erros.append("foto")

    if erros and not resultados:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Erro ao atualizar: {', '.join(erros)}")

    return RespostaBase.sucesso({
        "atualizados": resultados,
        "erros": erros,
        "group_jid": body.group_jid,
    })


# ── POST /whatsapp/desconectar ──────────────────────────────────────────

@roteador.post(
    "/desconectar",
    response_model=RespostaBase[dict],
    summary="Desconectar instância WhatsApp",
)
async def desconectar(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Para e remove o container Docker da instância e limpa o registro.
    O usuário pode reprovisionar depois.
    """
    from app.modulos.publicador.evolution import desprovisionar_instancia

    instancia = await _obter_instancia(usuario.id, sessao)
    if not instancia:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nenhuma instância WhatsApp para desconectar.",
        )

    try:
        desprovisionar_instancia(str(usuario.id))
    except Exception:
        logger.warning("Erro ao desprovisionar container (pode já ter sido removido)", exc_info=True)

    await sessao.delete(instancia)
    await sessao.commit()

    logger.info("Instância WhatsApp desconectada", extra={"usuario_id": str(usuario.id)})
    return RespostaBase.sucesso({"desconectado": True})


# ── GET /whatsapp/meus-grupos ────────────────────────────────────────────

@roteador.get(
    "/meus-grupos",
    response_model=RespostaBase[list],
    summary="Listar todos os grupos WhatsApp do usuário (todas as personas)",
)
async def listar_meus_grupos(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Lista TODOS os grupos WhatsApp do usuário, de todas as personas.
    Usado na página Grupos para visualização unificada.
    """
    from app.modelos.grupo_whatsapp import GrupoWhatsapp
    from app.modelos.persona import Persona

    resultado = await sessao.execute(
        select(GrupoWhatsapp, Persona.nome)
        .join(Persona, GrupoWhatsapp.persona_id == Persona.id)
        .where(Persona.usuario_id == usuario.id)
        .order_by(GrupoWhatsapp.criado_em.desc())
    )
    rows = resultado.all()

    grupos = [
        {
            "id": str(g.id),
            "persona_id": str(g.persona_id),
            "persona_nome": nome_persona,
            "id_grupo_whatsapp": g.id_grupo_whatsapp,
            "nome": g.nome,
            "membros_estimados": g.membros_estimados,
            "ativo": g.ativo,
            "criado_em": g.criado_em.isoformat() if g.criado_em else None,
        }
        for g, nome_persona in rows
    ]
    return RespostaBase.sucesso(grupos)


# ── Schemas de grupos pendentes ──────────────────────────────────────────

class GrupoPendenteRequest(BaseModel):
    """Body para POST /whatsapp/grupos-pendentes"""
    id_grupo_whatsapp: str = Field(..., min_length=1, description="ID do grupo no WhatsApp")
    nome: str = Field(..., min_length=1, max_length=200, description="Nome do grupo")
    membros_estimados: int | None = Field(None, description="Membros estimados")


# ── POST /whatsapp/grupos-pendentes ──────────────────────────────────────

@roteador.post(
    "/grupos-pendentes",
    response_model=RespostaBase[dict],
    status_code=status.HTTP_201_CREATED,
    summary="Salvar grupo pendente (criado mas não vinculado)",
)
async def salvar_grupo_pendente(
    body: GrupoPendenteRequest,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Persiste um grupo criado no WhatsApp que ainda não foi vinculado a uma persona.
    Evita duplicatas pelo id_grupo_whatsapp do mesmo usuário.
    """
    from app.modelos.grupo_pendente import GrupoPendente

    # Verificar duplicata
    existente = await sessao.execute(
        select(GrupoPendente).where(
            GrupoPendente.usuario_id == usuario.id,
            GrupoPendente.id_grupo_whatsapp == body.id_grupo_whatsapp,
        )
    )
    if existente.scalar_one_or_none():
        return RespostaBase.sucesso({"mensagem": "Grupo pendente já registrado"})

    novo = GrupoPendente(
        usuario_id=usuario.id,
        id_grupo_whatsapp=body.id_grupo_whatsapp,
        nome=body.nome,
        membros_estimados=body.membros_estimados,
    )
    sessao.add(novo)
    await sessao.commit()
    await sessao.refresh(novo)
    logger.info("Grupo pendente salvo: %s", body.id_grupo_whatsapp, extra={"usuario_id": str(usuario.id)})
    return RespostaBase.sucesso({
        "id": str(novo.id),
        "id_grupo_whatsapp": novo.id_grupo_whatsapp,
        "nome": novo.nome,
        "membros_estimados": novo.membros_estimados,
    })


# ── GET /whatsapp/grupos-pendentes ───────────────────────────────────────

@roteador.get(
    "/grupos-pendentes",
    response_model=RespostaBase[list],
    summary="Listar grupos pendentes do usuário",
)
async def listar_grupos_pendentes(
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Retorna todos os grupos pendentes (não vinculados) do usuário.
    """
    from app.modelos.grupo_pendente import GrupoPendente

    resultado = await sessao.execute(
        select(GrupoPendente)
        .where(GrupoPendente.usuario_id == usuario.id)
        .order_by(GrupoPendente.criado_em.desc())
    )
    pendentes = resultado.scalars().all()
    return RespostaBase.sucesso([
        {
            "id": str(gp.id),
            "id_grupo_whatsapp": gp.id_grupo_whatsapp,
            "nome": gp.nome,
            "membros_estimados": gp.membros_estimados,
            "criado_em": gp.criado_em.isoformat() if gp.criado_em else None,
        }
        for gp in pendentes
    ])


# ── DELETE /whatsapp/grupos-pendentes/{id} ────────────────────────────────

@roteador.delete(
    "/grupos-pendentes/{grupo_pendente_id}",
    response_model=RespostaBase[dict],
    summary="Remover grupo pendente (após vincular a persona)",
)
async def remover_grupo_pendente(
    grupo_pendente_id: str,
    sessao: Annotated[AsyncSession, Depends(obter_sessao)],
    usuario=Depends(obter_usuario_atual),
):
    """
    Remove um grupo pendente pelo ID (UUID). Também aceita id_grupo_whatsapp.
    Chamado automaticamente quando o grupo é vinculado a uma persona.
    """
    from app.modelos.grupo_pendente import GrupoPendente

    # Tentar por UUID primeiro
    try:
        gp_uuid = uuid_mod.UUID(grupo_pendente_id)
        resultado = await sessao.execute(
            select(GrupoPendente).where(
                GrupoPendente.id == gp_uuid,
                GrupoPendente.usuario_id == usuario.id,
            )
        )
    except ValueError:
        # Se não é UUID, buscar por id_grupo_whatsapp
        resultado = await sessao.execute(
            select(GrupoPendente).where(
                GrupoPendente.id_grupo_whatsapp == grupo_pendente_id,
                GrupoPendente.usuario_id == usuario.id,
            )
        )

    gp = resultado.scalar_one_or_none()
    if not gp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grupo pendente não encontrado.")

    await sessao.delete(gp)
    await sessao.commit()
    logger.info("Grupo pendente removido: %s", grupo_pendente_id, extra={"usuario_id": str(usuario.id)})
    return RespostaBase.sucesso({"removido": True})