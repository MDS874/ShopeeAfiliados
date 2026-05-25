import api from './api'
import type { RespostaBase } from '../tipos'
import type {
  ResumoDashboard,
  GraficoDashboard,
  PersonasDashboard,
  TopOfertasDashboard,
  StatusSistema,
  PipelineDashboard,
} from '../tipos'

type Periodo = 'hoje' | '7d' | '30d' | 'custom'

interface ParamsPeriodo {
  periodo?: Periodo
  data_inicio?: string
  data_fim?: string
}

export const dashboardServico = {
  async resumo(params: ParamsPeriodo = {}): Promise<RespostaBase<ResumoDashboard>> {
    const { data } = await api.get<RespostaBase<ResumoDashboard>>('/dashboard/resumo', { params })
    return data
  },

  async grafico(params: ParamsPeriodo = {}): Promise<RespostaBase<GraficoDashboard>> {
    const { data } = await api.get<RespostaBase<GraficoDashboard>>('/dashboard/grafico', { params })
    return data
  },

  async personas(params: ParamsPeriodo = {}): Promise<RespostaBase<PersonasDashboard>> {
    const { data } = await api.get<RespostaBase<PersonasDashboard>>('/dashboard/personas', { params })
    return data
  },

  async topOfertas(params: ParamsPeriodo = {}): Promise<RespostaBase<TopOfertasDashboard>> {
    const { data } = await api.get<RespostaBase<TopOfertasDashboard>>('/dashboard/top-ofertas', { params })
    return data
  },

  async statusSistema(): Promise<RespostaBase<StatusSistema>> {
    const { data } = await api.get<RespostaBase<StatusSistema>>('/dashboard/status-sistema')
    return data
  },

  async pipeline(): Promise<RespostaBase<PipelineDashboard>> {
    const { data } = await api.get<RespostaBase<PipelineDashboard>>('/dashboard/pipeline')
    return data
  },
}
