import api from './api'
import type { RespostaBase, PlanoResumido, LimitePlanoResposta } from '../tipos'

export const cobrancaServico = {
  async listarPlanos(): Promise<RespostaBase<PlanoResumido[]>> {
    const { data } = await api.get<RespostaBase<PlanoResumido[]>>('/usuarios/planos')
    return data
  },

  async obterLimites(): Promise<RespostaBase<LimitePlanoResposta>> {
    const { data } = await api.get<RespostaBase<LimitePlanoResposta>>('/usuarios/me/limites')
    return data
  },

  async criarCheckout(planoId: string): Promise<RespostaBase<{ url: string; session_id: string }>> {
    const { data } = await api.post<RespostaBase<{ url: string; session_id: string }>>(
      '/cobranca/checkout',
      { plano_id: planoId },
    )
    return data
  },

  async acessarPortal(): Promise<RespostaBase<{ url: string }>> {
    const { data } = await api.post<RespostaBase<{ url: string }>>('/cobranca/portal')
    return data
  },
}
