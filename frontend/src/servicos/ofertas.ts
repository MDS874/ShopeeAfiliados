import api from './api'
import type {
  OfertaResposta,
  OfertasStats,
  ScraperResultado,
  RespostaPaginada,
} from '../tipos'

interface ListarParams {
  marketplace?: string
  busca?: string
  desconto_min?: number
  ordenar?: string
  pagina?: number
  por_pagina?: number
}

interface ExecutarScraperBody {
  marketplace?: string
  categorias?: string[]
  limite?: number
}

/** Envelope padrão do backend */
interface RespostaBase<T> {
  dados: T
  erro: string | null
}

export const ofertasServico = {
  async listarTodas(params: ListarParams = {}): Promise<RespostaPaginada<OfertaResposta>> {
    const { data } = await api.get<RespostaBase<RespostaPaginada<OfertaResposta>>>('/ofertas/todas', {
      params: {
        pagina: params.pagina ?? 1,
        por_pagina: params.por_pagina ?? 20,
        ...(params.marketplace && { marketplace: params.marketplace }),
        ...(params.busca && { busca: params.busca }),
        ...(params.desconto_min !== undefined && { desconto_min: params.desconto_min }),
        ...(params.ordenar && { ordenar: params.ordenar }),
      },
    })
    return data.dados
  },

  async executarScraper(body: ExecutarScraperBody = {}): Promise<ScraperResultado> {
    const { data } = await api.post<RespostaBase<ScraperResultado>>('/ofertas/scraper/executar', {
      marketplace: body.marketplace ?? 'ml',
      ...(body.categorias && { categorias: body.categorias }),
      limite: body.limite ?? 20,
    })
    return data.dados
  },

  async obterStats(): Promise<OfertasStats> {
    const { data } = await api.get<RespostaBase<OfertasStats>>('/ofertas/stats')
    return data.dados
  },
}
