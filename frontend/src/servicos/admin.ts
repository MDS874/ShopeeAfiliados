import api from './api'
import type {
  RespostaBase,
  AdminUsuarioLista,
  AdminUsuarioDetalhe,
  AdminPersonaResumo,
  AdminGrupoResumo,
  AdminDashboardGerencial,
  AdminSessaoWhatsApp,
  FeatureFlag,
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

  async listarFlags(): Promise<RespostaBase<FeatureFlag[]>> {
    const { data } = await api.get<RespostaBase<FeatureFlag[]>>('/admin/flags')
    return data
  },

  async atualizarFlag(nome: string, ativo: boolean): Promise<RespostaBase<FeatureFlag>> {
    const { data } = await api.patch<RespostaBase<FeatureFlag>>(`/admin/flags/${nome}`, { ativo })
    return data
  },

  async importarIdsShopee(arquivo: File): Promise<RespostaBase<{ enfileirados: number }>> {
    const form = new FormData()
    form.append('arquivo', arquivo)
    const { data } = await api.post<RespostaBase<{ enfileirados: number }>>(
      '/admin/importar-ids-shopee',
      form,
      { headers: { 'Content-Type': 'multipart/form-data' } },
    )
    return data
  },

  async importarIdsShopeeTexto(ids: string[]): Promise<RespostaBase<{ enfileirados: number }>> {
    const { data } = await api.post<RespostaBase<{ enfileirados: number }>>(
      '/admin/importar-ids-shopee-lista',
      { ids },
    )
    return data
  },

  async listarSessoesWhatsApp(): Promise<RespostaBase<AdminSessaoWhatsApp[]>> {
    const { data } = await api.get<RespostaBase<AdminSessaoWhatsApp[]>>(
      '/admin/sessoes-whatsapp',
    )
    return data
  },

  async atualizarWarming(
    instanciaId: string,
    warmingOverrideDias: number | null,
  ): Promise<RespostaBase<AdminSessaoWhatsApp>> {
    const { data } = await api.patch<RespostaBase<AdminSessaoWhatsApp>>(
      `/admin/sessoes-whatsapp/${instanciaId}/warming`,
      { warming_override_dias: warmingOverrideDias },
    )
    return data
  },
}
