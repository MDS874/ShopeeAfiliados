/**
 * Serviço de comunicação com a API /whatsapp.
 * Provisionamento, status, QR Code, listagem de grupos da instância e grupos do usuário.
 */
import api from './api'
import type {
  RespostaBase,
  WhatsappStatusResposta,
  WhatsappProvisionarResposta,
  WhatsappQRCodeResposta,
  GrupoWhatsappLive,
  GrupoUnificado,
  CriarGrupoWhatsappRequest,
  CriarGrupoWhatsappResposta,
  EditarGrupoWhatsappRequest,
  InfoGrupoResposta,
  GrupoPendenteResposta,
} from '../tipos'

export const whatsappServico = {
  async obterStatus(): Promise<RespostaBase<WhatsappStatusResposta>> {
    const { data } = await api.get<RespostaBase<WhatsappStatusResposta>>('/whatsapp/status')
    return data
  },

  async provisionar(): Promise<RespostaBase<WhatsappProvisionarResposta>> {
    const { data } = await api.post<RespostaBase<WhatsappProvisionarResposta>>('/whatsapp/provisionar')
    return data
  },

  async obterQRCode(): Promise<RespostaBase<WhatsappQRCodeResposta>> {
    const { data } = await api.get<RespostaBase<WhatsappQRCodeResposta>>('/whatsapp/qrcode')
    return data
  },

  async solicitarPairingCode(numero: string): Promise<RespostaBase<{ pairing_code: string; numero: string }>> {
    const { data } = await api.post<RespostaBase<{ pairing_code: string; numero: string }>>('/whatsapp/pairing-code', { numero })
    return data
  },

  async listarGruposInstancia(): Promise<RespostaBase<GrupoWhatsappLive[]>> {
    const { data } = await api.get<RespostaBase<GrupoWhatsappLive[]>>('/whatsapp/grupos')
    return data
  },

  async desconectar(): Promise<RespostaBase<{ desconectado: boolean }>> {
    const { data } = await api.post<RespostaBase<{ desconectado: boolean }>>('/whatsapp/desconectar')
    return data
  },

  async listarMeusGrupos(): Promise<RespostaBase<GrupoUnificado[]>> {
    const { data } = await api.get<RespostaBase<GrupoUnificado[]>>('/whatsapp/meus-grupos')
    return data
  },

  async criarGrupo(body: CriarGrupoWhatsappRequest): Promise<RespostaBase<CriarGrupoWhatsappResposta>> {
    const { data } = await api.post<RespostaBase<CriarGrupoWhatsappResposta>>('/whatsapp/grupos/criar', body)
    return data
  },

  async obterInfoGrupo(groupJid: string): Promise<RespostaBase<InfoGrupoResposta>> {
    const { data } = await api.get<RespostaBase<InfoGrupoResposta>>('/whatsapp/grupos/info', {
      params: { group_jid: groupJid },
    })
    return data
  },

  async editarGrupo(body: EditarGrupoWhatsappRequest): Promise<RespostaBase<{ atualizados: Record<string, string>; erros: string[]; group_jid: string }>> {
    const { data } = await api.put<RespostaBase<{ atualizados: Record<string, string>; erros: string[]; group_jid: string }>>('/whatsapp/grupos/editar', body)
    return data
  },

  // ── Grupos Pendentes ──────────────────────────────────────────────────

  async listarGruposPendentes(): Promise<RespostaBase<GrupoPendenteResposta[]>> {
    const { data } = await api.get<RespostaBase<GrupoPendenteResposta[]>>('/whatsapp/grupos-pendentes')
    return data
  },

  async salvarGrupoPendente(body: { id_grupo_whatsapp: string; nome: string; membros_estimados?: number | null }): Promise<RespostaBase<GrupoPendenteResposta>> {
    const { data } = await api.post<RespostaBase<GrupoPendenteResposta>>('/whatsapp/grupos-pendentes', body)
    return data
  },

  async removerGrupoPendente(id: string): Promise<RespostaBase<{ removido: boolean }>> {
    const { data } = await api.delete<RespostaBase<{ removido: boolean }>>(`/whatsapp/grupos-pendentes/${encodeURIComponent(id)}`)
    return data
  },
}
