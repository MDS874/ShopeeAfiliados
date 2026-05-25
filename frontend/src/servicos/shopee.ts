import api from './api'
import type {
  AnaliseProdutoPersonaResposta,
  AtividadeMonitoramentoShopee,
  CampanhaShopeeAtualizar,
  CampanhaShopeeCriar,
  CampanhaShopeeResposta,
  GrupoMonitoradoShopee,
  GrupoWhatsAppCampanhaResposta,
  GrupoWhatsAppEvolution,
  MetricasCampanhasResposta,
  ProdutoCapturadoResposta,
  ProdutoComAnalisesResposta,
  ProdutoShopeeResposta,
  RespostaBase,
  RespostaPaginada,
  StatusConversaoProduto,
  StatusProdutoShopee,
} from '../tipos'

interface ListarProdutosParams {
  pagina?: number
  por_pagina?: number
  status?: StatusProdutoShopee
}

export const shopeeServico = {
  async listarProdutos(params: ListarProdutosParams = {}): Promise<RespostaPaginada<ProdutoShopeeResposta>> {
    const { data } = await api.get<RespostaBase<RespostaPaginada<ProdutoShopeeResposta>>>('/shopee/produtos', {
      params: {
        pagina: params.pagina ?? 1,
        por_pagina: params.por_pagina ?? 20,
        ...(params.status ? { status: params.status } : {}),
      },
    })
    return data.dados as RespostaPaginada<ProdutoShopeeResposta>
  },

  async listarProdutosComAnalises(params: ListarProdutosParams & {
    apenas_com_analises?: boolean
    apenas_relevantes?: boolean
    persona_id?: string
    busca?: string
    categorias?: string[]
    comissao_min_pct?: number
    comissao_min_brl?: number
    data_de?: string
    data_ate?: string
    ordenar_por?: string
    ordem?: string
    origem?: string
  } = {}): Promise<RespostaPaginada<ProdutoComAnalisesResposta>> {
    const { data } = await api.get<RespostaBase<RespostaPaginada<ProdutoComAnalisesResposta>>>('/shopee/produtos-com-analises', {
      params: {
        pagina: params.pagina ?? 1,
        por_pagina: params.por_pagina ?? 20,
        ...(params.status ? { status: params.status } : {}),
        ...(params.apenas_com_analises ? { apenas_com_analises: params.apenas_com_analises } : {}),
        ...(params.apenas_relevantes ? { apenas_relevantes: params.apenas_relevantes } : {}),
        ...(params.persona_id ? { persona_id: params.persona_id } : {}),
        ...(params.busca ? { busca: params.busca } : {}),
        ...(params.categorias?.length ? { categorias: params.categorias.join(',') } : {}),
        ...(params.comissao_min_pct != null ? { comissao_min_pct: params.comissao_min_pct } : {}),
        ...(params.comissao_min_brl != null ? { comissao_min_brl: params.comissao_min_brl } : {}),
        ...(params.data_de ? { data_de: params.data_de } : {}),
        ...(params.data_ate ? { data_ate: params.data_ate } : {}),
        ...(params.ordenar_por ? { ordenar_por: params.ordenar_por } : {}),
        ...(params.ordem ? { ordem: params.ordem } : {}),
        ...(params.origem ? { origem: params.origem } : {}),
      },
    })
    return data.dados as RespostaPaginada<ProdutoComAnalisesResposta>
  },

  async listarAnalisesProduto(produtoId: string): Promise<AnaliseProdutoPersonaResposta[]> {
    const { data } = await api.get<RespostaBase<AnaliseProdutoPersonaResposta[]>>(`/shopee/produtos/${produtoId}/analises`)
    return data.dados as AnaliseProdutoPersonaResposta[]
  },

  async buscarProdutosAgora(): Promise<{ task_id: string; mensagem: string }> {
    const { data } = await api.post<RespostaBase<{ task_id: string; mensagem: string }>>('/shopee/produtos/buscar-agora')
    return data.dados as { task_id: string; mensagem: string }
  },

  async atualizarStatusProduto(produtoId: string, novoStatus: StatusProdutoShopee): Promise<ProdutoShopeeResposta> {
    const { data } = await api.patch<RespostaBase<ProdutoShopeeResposta>>(
      `/shopee/produtos/${produtoId}/status`,
      { status: novoStatus }
    )
    return data.dados as ProdutoShopeeResposta
  },

  async coletarNovamente(produtoId: string): Promise<ProdutoShopeeResposta> {
    const { data } = await api.post<RespostaBase<ProdutoShopeeResposta>>(
      `/shopee/produtos/${produtoId}/coletar-novamente`
    )
    return data.dados as ProdutoShopeeResposta
  },

  async listarCampanhas(): Promise<CampanhaShopeeResposta[]> {
    const { data } = await api.get<RespostaBase<CampanhaShopeeResposta[]>>('/shopee/campanhas')
    return data.dados as CampanhaShopeeResposta[]
  },

  async buscarMetricasCampanhas(): Promise<MetricasCampanhasResposta> {
    const { data } = await api.get<RespostaBase<MetricasCampanhasResposta>>('/shopee/campanhas/metricas')
    return data.dados as MetricasCampanhasResposta
  },

  async criarCampanha(payload: CampanhaShopeeCriar): Promise<CampanhaShopeeResposta> {
    const { data } = await api.post<RespostaBase<CampanhaShopeeResposta>>('/shopee/campanhas', payload)
    return data.dados as CampanhaShopeeResposta
  },

  async atualizarCampanha(campanhaId: string, payload: CampanhaShopeeAtualizar): Promise<CampanhaShopeeResposta> {
    const { data } = await api.put<RespostaBase<CampanhaShopeeResposta>>(`/shopee/campanhas/${campanhaId}`, payload)
    return data.dados as CampanhaShopeeResposta
  },

  async listarGruposCampanha(campanhaId: string): Promise<GrupoWhatsAppCampanhaResposta[]> {
    const { data } = await api.get<RespostaBase<GrupoWhatsAppCampanhaResposta[]>>(`/shopee/campanhas/${campanhaId}/grupos`)
    return data.dados as GrupoWhatsAppCampanhaResposta[]
  },

  async adicionarGrupoCampanha(campanhaId: string, idGrupoWhatsapp: string, nomeExibicao?: string): Promise<GrupoWhatsAppCampanhaResposta> {
    const { data } = await api.post<RespostaBase<GrupoWhatsAppCampanhaResposta>>(
      `/shopee/campanhas/${campanhaId}/grupos`,
      { id_grupo_whatsapp: idGrupoWhatsapp, nome_exibicao: nomeExibicao }
    )
    return data.dados as GrupoWhatsAppCampanhaResposta
  },

  async removerGrupoCampanha(campanhaId: string, grupoId: string): Promise<void> {
    await api.delete(`/shopee/campanhas/${campanhaId}/grupos/${grupoId}`)
  },

  async listarGruposWhatsApp(): Promise<GrupoWhatsAppEvolution[]> {
    const { data } = await api.get<RespostaBase<GrupoWhatsAppEvolution[]>>('/shopee/whatsapp/grupos')
    return data.dados as GrupoWhatsAppEvolution[]
  },

  async listarGruposMonitorados(): Promise<GrupoMonitoradoShopee[]> {
    const { data } = await api.get<RespostaBase<GrupoMonitoradoShopee[]>>('/shopee/monitoramento/grupos')
    return data.dados as GrupoMonitoradoShopee[]
  },

  async toggleGrupoMonitorado(groupJid: string): Promise<GrupoMonitoradoShopee> {
    const { data } = await api.post<RespostaBase<GrupoMonitoradoShopee>>(
      `/shopee/monitoramento/grupos/${encodeURIComponent(groupJid)}/toggle`,
    )
    return data.dados as GrupoMonitoradoShopee
  },

  async obterAtividadeMonitoramento(): Promise<AtividadeMonitoramentoShopee> {
    const { data } = await api.get<RespostaBase<AtividadeMonitoramentoShopee>>('/shopee/monitoramento/atividade')
    return data.dados as AtividadeMonitoramentoShopee
  },

  async listarProdutosCapturados(params: {
    pagina?: number
    por_pagina?: number
    status?: StatusConversaoProduto
    categorias?: string[]
    comissao_min_pct?: number
    comissao_min_brl?: number
    horas?: number
  } = {}): Promise<RespostaPaginada<ProdutoCapturadoResposta>> {
    const { data } = await api.get<RespostaBase<RespostaPaginada<ProdutoCapturadoResposta>>>(
      '/shopee/produtos-capturados',
      {
        params: {
          pagina: params.pagina ?? 1,
          por_pagina: params.por_pagina ?? 20,
          ...(params.status ? { status: params.status } : {}),
          ...(params.categorias?.length ? { categorias: params.categorias.join(',') } : {}),
          ...(params.comissao_min_pct != null ? { comissao_min_pct: params.comissao_min_pct } : {}),
          ...(params.comissao_min_brl != null ? { comissao_min_brl: params.comissao_min_brl } : {}),
          ...(params.horas != null ? { horas: params.horas } : {}),
        },
      },
    )
    return data.dados as RespostaPaginada<ProdutoCapturadoResposta>
  },

  async listarStats(): Promise<{ total: number; aprovados: number; pendentes: number; enviados: number; rejeitados: number }> {
    const { data } = await api.get<RespostaBase<{ total: number; aprovados: number; pendentes: number; enviados: number; rejeitados: number }>>('/shopee/stats')
    return data.dados as { total: number; aprovados: number; pendentes: number; enviados: number; rejeitados: number }
  },

  async listarCategorias(): Promise<string[]> {
    const { data } = await api.get<RespostaBase<string[]>>('/shopee/categorias')
    return data.dados as string[]
  },

  async enviarProdutoCapturado(clonadoId: number): Promise<{ total: number; mensagem: string; analise_disparada: boolean }> {
    const { data } = await api.post<RespostaBase<{ total: number; mensagem: string; analise_disparada: boolean }>>(
      `/shopee/produtos-capturados/${clonadoId}/enviar`,
    )
    return data.dados as { total: number; mensagem: string; analise_disparada: boolean }
  },

  // Dispara análise de todos os produtos pendentes
  async analisarTodosProdutos(): Promise<{ mensagem: string }> {
    const { data } = await api.post<RespostaBase<{ mensagem: string }>>('/shopee/produtos/analisar-todos')
    return data.dados as { mensagem: string }
  },

  // Remove análises anteriores e despacha nova análise de IA para um produto
  async reanalisarProduto(produtoId: string): Promise<{ mensagem: string; produto_id: string }> {
    const { data } = await api.post<RespostaBase<{ mensagem: string; produto_id: string }>>(
      `/shopee/produtos/${produtoId}/reanalisar`
    )
    return data.dados as { mensagem: string; produto_id: string }
  },

  // Envia produto aprovado para grupo WhatsApp
  async enviarProdutoParaGrupo(produtoId: string, forcarReenvio: boolean = false): Promise<{ mensagem: string; total: number; analise_disparada: boolean }> {
    const { data } = await api.post<RespostaBase<{ mensagem: string; total: number; analise_disparada: boolean }>>(
      `/shopee/produtos/${produtoId}/enviar-grupo`,
      null,
      { params: { forcar_reenvio: forcarReenvio } }
    )
    return data.dados as { mensagem: string; total: number; analise_disparada: boolean }
  },

  // Envia produto manualmente para campanha específica — sem análise IA
  async enviarManual(produtoId: string, campanhaId: string): Promise<{ mensagem: string; item_id: number; ja_enfileirado: boolean }> {
    const { data } = await api.post<RespostaBase<{ mensagem: string; item_id: number; ja_enfileirado: boolean }>>(
      `/shopee/produtos/${produtoId}/enviar-manual`,
      { campanha_id: campanhaId }
    )
    return data.dados as { mensagem: string; item_id: number; ja_enfileirado: boolean }
  },
}
