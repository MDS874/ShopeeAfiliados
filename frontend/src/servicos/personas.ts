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
  async listar(pagina = 1, por_pagina = 20): Promise<RespostaPaginada<PersonaResposta>> {
    const { data } = await api.get<RespostaPaginada<PersonaResposta>>('/personas', {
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
}
