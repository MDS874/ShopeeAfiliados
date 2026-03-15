import api from './api'
import type {
  RespostaBase,
  AdminUsuarioLista,
  AdminUsuarioDetalhe,
  AdminPersonaResumo,
  AdminGrupoResumo,
  AdminDashboardGerencial,
} from '../tipos'

export const adminServico = {
  async listarUsuarios(params?: {
    busca?: string
    status?: string
    pagina?: number
    por_pagina?: number
  }): Promise<RespostaBase<AdminUsuarioLista[]>> {
    const { data } = await api.get<RespostaBase<AdminUsuarioLista[]>>('/admin/usuarios', {
      params,
    })
    return data
  },

  async obterUsuario(id: string): Promise<RespostaBase<AdminUsuarioDetalhe>> {
    const { data } = await api.get<RespostaBase<AdminUsuarioDetalhe>>(`/admin/usuarios/${id}`)
    return data
  },

  async listarPersonasUsuario(id: string): Promise<RespostaBase<AdminPersonaResumo[]>> {
    const { data } = await api.get<RespostaBase<AdminPersonaResumo[]>>(
      `/admin/usuarios/${id}/personas`,
    )
    return data
  },

  async listarGruposUsuario(id: string): Promise<RespostaBase<AdminGrupoResumo[]>> {
    const { data } = await api.get<RespostaBase<AdminGrupoResumo[]>>(
      `/admin/usuarios/${id}/grupos`,
    )
    return data
  },

  async dashboardGerencial(dias?: number): Promise<RespostaBase<AdminDashboardGerencial>> {
    const { data } = await api.get<RespostaBase<AdminDashboardGerencial>>('/admin/dashboard', {
      params: dias ? { dias } : undefined,
    })
    return data
  },
}
