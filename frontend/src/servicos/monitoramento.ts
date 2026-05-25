/**
 * Serviço: Monitoramento de grupos WhatsApp externos
 * Acessa os endpoints /monitoramento/* do backend
 */
import api from './api'
import type { RespostaBase } from '../tipos'

export interface GrupoMonitoramento {
  id: string              // JID do grupo (ex: 120363...@g.us)
  nome: string
  mensagens_nao_lidas: number
  ultima_atividade: string | null
}

export interface MensagemMonitoramento {
  id: string
  group_jid: string
  group_nome: string
  tipo: string
  remetente: string
  de_mim: boolean
  texto: string
  thumbnail: string | null  // jpeg base64 (sem prefixo data:)
  link: string
  timestamp: number         // Unix timestamp (segundos)
}

export type MarketplaceCaptura = 'shopee' | 'ml' | 'amazon' | 'outro'

export type VisibilidadeCaptura = 'global' | 'ruby' | 'diamante'

export interface MensagemCapturada {
  id: string
  grupo_jid: string
  grupo_nome: string
  marketplace: MarketplaceCaptura
  produto_id: string | null
  link: string
  texto: string
  thumbnail: string | null
  timestamp_msg: number
  capturado_em: string | null
  visibilidade: VisibilidadeCaptura
}

export interface GrupoMonitorado {
  jid: string
  nome: string
  ultimo_checkpoint: number | null
  visibilidade?: VisibilidadeCaptura
}

export interface GrupoMonitoradoStats extends GrupoMonitorado {
  ativo: boolean
  capturas: number
  processados: number
  enviados: number
}

export const monitoramentoServico = {
  // ── Leitura direta do Evolution DB ───────────────────────────────────

  async listarGrupos(): Promise<RespostaBase<GrupoMonitoramento[]>> {
    const { data } = await api.get<RespostaBase<GrupoMonitoramento[]>>(
      '/monitoramento/grupos'
    )
    return data
  },

  async listarMensagens(
    groupJid: string,
    limite = 30
  ): Promise<RespostaBase<MensagemMonitoramento[]>> {
    const { data } = await api.get<RespostaBase<MensagemMonitoramento[]>>(
      '/monitoramento/mensagens',
      { params: { group_jid: groupJid, limite } }
    )
    return data
  },

  async listarMensagensSelecionados(
    groupJids: string[],
    limitePorGrupo = 20
  ): Promise<RespostaBase<MensagemMonitoramento[]>> {
    const { data } = await api.get<RespostaBase<MensagemMonitoramento[]>>(
      '/monitoramento/mensagens-selecionados',
      { params: { group_jids: groupJids, limite_por_grupo: limitePorGrupo } }
    )
    return data
  },

  // ── Monitoramento automático (grupos salvos no DB) ────────────────────

  async salvarGruposMonitorados(
    grupos: { jid: string; nome: string }[]
  ): Promise<RespostaBase<GrupoMonitorado[]>> {
    const { data } = await api.post<RespostaBase<GrupoMonitorado[]>>(
      '/monitoramento/grupos-monitorados',
      grupos
    )
    return data
  },

  async listarGruposMonitorados(): Promise<RespostaBase<GrupoMonitorado[]>> {
    const { data } = await api.get<RespostaBase<GrupoMonitorado[]>>(
      '/monitoramento/grupos-monitorados'
    )
    return data
  },

  async statsGruposMonitorados(): Promise<RespostaBase<GrupoMonitoradoStats[]>> {
    const { data } = await api.get<RespostaBase<GrupoMonitoradoStats[]>>(
      '/monitoramento/grupos-monitorados/stats'
    )
    return data
  },

  async desativarMonitoramento(jids?: string[]): Promise<RespostaBase<{ desativados: number }>> {
    const params = jids && jids.length > 0 ? { jids } : undefined
    const { data } = await api.delete<RespostaBase<{ desativados: number }>>(
      '/monitoramento/grupos-monitorados',
      { params }
    )
    return data
  },

  // ── Capturas salvas pelo worker ───────────────────────────────────────

  async listarCapturas(params?: {
    marketplace?: MarketplaceCaptura
    grupo_jid?: string
    limite?: number
    pagina?: number
  }): Promise<RespostaBase<MensagemCapturada[]>> {
    const { data } = await api.get<RespostaBase<MensagemCapturada[]>>(
      '/monitoramento/capturas',
      { params }
    )
    return data
  },
}
