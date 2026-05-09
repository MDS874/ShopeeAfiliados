import api from './api'
import type {
  PersonaCriar,
  PersonaAtualizar,
  PersonaResposta,
  GrupoCriar,
  GrupoResposta,
  RespostaBase,
  RespostaPaginada,
} from '../tipos'

export const personasServico = {
  async listar(pagina = 1, por_pagina = 20): Promise<RespostaBase<RespostaPaginada<PersonaResposta>>> {
    const { data } = await api.get<RespostaBase<RespostaPaginada<PersonaResposta>>>('/personas', {
      params: { pagina, por_pagina },
    })
    return data
  },

  async obter(id: string): Promise<RespostaBase<PersonaResposta>> {
    const { data } = await api.get<RespostaBase<PersonaResposta>>(`/personas/${id}`)
    return data
  },

  async criar(dados: PersonaCriar): Promise<RespostaBase<PersonaResposta>> {
    const { data } = await api.post<RespostaBase<PersonaResposta>>('/personas', dados)
    return data
  },

  async atualizar(id: string, dados: PersonaAtualizar): Promise<RespostaBase<PersonaResposta>> {
    const { data } = await api.patch<RespostaBase<PersonaResposta>>(`/personas/${id}`, dados)
    return data
  },

  async excluir(id: string): Promise<RespostaBase<null>> {
    const { data } = await api.delete<RespostaBase<null>>(`/personas/${id}`)
    return data
  },

  // ── Grupos ──────────────────────────────────────────────────────────

  async listarGrupos(personaId: string): Promise<RespostaPaginada<GrupoResposta>> {
    const { data } = await api.get<RespostaPaginada<GrupoResposta>>(
      `/personas/${personaId}/grupos`,
    )
    return data
  },

  async adicionarGrupo(personaId: string, dados: GrupoCriar): Promise<RespostaBase<GrupoResposta>> {
    const { data } = await api.post<RespostaBase<GrupoResposta>>(
      `/personas/${personaId}/grupos`,
      dados,
    )
    return data
  },

  async removerGrupo(personaId: string, grupoId: string): Promise<RespostaBase<null>> {
    const { data } = await api.delete<RespostaBase<null>>(
      `/personas/${personaId}/grupos/${grupoId}`,
    )
    return data
  },

  // ── IA: identificar categorias Shopee ─────────────────────────────

  async identificarCategorias(dados: {
    nome: string
    descricao_perfil: string
    categorias_interesse: string[]
    tom_de_voz: string
  }): Promise<RespostaBase<{
    category_ids: number[]
    total: number
    categorias_l1: string[]
    subcategorias_l2: string[]
    niveis3_l3: string[]
  }>> {
    // Timeout estendido: 3 chamadas Gemini (L1→L2→L3) podem levar 60-90s
    const { data } = await api.post('/personas/identificar-categorias', dados, { timeout: 120_000 })
    return data
  },
}
