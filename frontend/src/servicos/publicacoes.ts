import api from './api'

/** Envelope padrão do backend */
interface RespostaBase<T> {
  dados: T
  erro: string | null
}

interface RespostaPaginada<T> {
  itens: T[]
  total: number
  pagina: number
  por_pagina: number
  total_paginas: number
}

export interface ProdutoResumo {
  id: string
  nome: string
  preco_com_desconto: number
  preco_original: number | null
  percentual_desconto: number | null
  url_imagem: string | null
  shopee_product_id: string | null
  percentual_comissao: number | null
  valor_comissao: number | null
  buscado_em: string | null
}

export interface CupomResumo {
  id: number
  texto_original: string | null
  url_afiliado: string | null
}

export interface CampanhaResumo {
  id: string
  nome: string
}

export interface Envio {
  id: number
  tipo: 'produto' | 'cupom'
  status: 'pending' | 'generating' | 'ready' | 'sending' | 'sent' | 'failed'
  produto: ProdutoResumo | null
  cupom: CupomResumo | null
  campanha: CampanhaResumo | null
  grupos_receberam: number
  membros_alcancados: number
  scheduled_after: string | null
  sent_at: string | null
  criado_em: string
  generated_message: string | null
  affiliate_url: string | null
  error_message: string | null
  /** Prioridade na fila de envio (10=manual, 7=alta IA, 5=média IA, 1=baixa IA) */
  prioridade_envio: number
  /** Origem do envio: 'manual' = usuário enviou diretamente, 'auto' = IA aprovou */
  origin: 'auto' | 'manual'
}

export interface FiltrosCampanha {
  id: string
  nome: string
  total_enviados: number
  total_pendentes: number
}

export interface ListarEnviosParams {
  status?: string[]
  campanha_id?: string
  busca?: string
  data_de?: string
  data_ate?: string
  pagina?: number
  por_pagina?: number
}

export const publicacoesServico = {
  async listar(params: ListarEnviosParams = {}): Promise<RespostaPaginada<Envio>> {
    const query: Record<string, unknown> = {
      pagina: params.pagina ?? 1,
      por_pagina: params.por_pagina ?? 20,
    }
    if (params.status?.length) query.status = params.status
    if (params.campanha_id) query.campanha_id = params.campanha_id
    if (params.busca) query.busca = params.busca
    if (params.data_de) query.data_de = params.data_de
    if (params.data_ate) query.data_ate = params.data_ate

    const { data } = await api.get<RespostaBase<RespostaPaginada<Envio>>>('/publicacoes', {
      params: query,
      // status pode ser um array — axios serializa como status=a&status=b
      paramsSerializer: { indexes: null },
    })
    return data.dados
  },

  async listarCampanhasFiltro(): Promise<FiltrosCampanha[]> {
    const { data } = await api.get<RespostaBase<FiltrosCampanha[]>>(
      '/publicacoes/filtros/campanhas'
    )
    return data.dados ?? []
  },

  async retentar(id: number, tipo: 'produto' | 'cupom'): Promise<void> {
    await api.post(`/publicacoes/${id}/retentar`, null, { params: { tipo } })
  },
}
