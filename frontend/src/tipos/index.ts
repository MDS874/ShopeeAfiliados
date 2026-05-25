/**
 * Tipos TypeScript que espelham os esquemas Pydantic do backend.
 * Mantido em sync com backend/app/esquemas/*.py
 */

// ── Autenticação ────────────────────────────────────────────────────────────

export interface RegistroUsuario {
  nome: string
  email: string
  telefone: string
  senha: string
}

export interface LoginUsuario {
  email: string
  senha: string
}

export interface TokenResposta {
  access_token: string
  tipo_token: string
  expira_em: number
}

// ── Usuário ─────────────────────────────────────────────────────────────────

export type StatusUsuario = 'ativo' | 'suspenso' | 'cancelado'

export interface PlanoResumido {
  id: string
  nome: string
  preco_mensal: number
}

export interface UsuarioResposta {
  id: string
  nome: string
  email: string
  status: StatusUsuario
  perfil_admin: boolean
  plano: PlanoResumido | null
  trial_expira_em: string | null
  em_trial: boolean
  criado_em: string
}

// ── Plano ───────────────────────────────────────────────────────────────────

export interface PlanoResumido {
  id: string
  nome: string
  preco_mensal: number
  max_personas: number
  max_grupos_por_persona: number
  marketplaces_permitidos: string[]
  max_publicacoes_dia: number
  duracao_trial_dias: number
  nivel_monitoramento: number
}

export interface PlanoCompleto extends PlanoResumido {
  stripe_price_id: string | null
  ativo: boolean
  criado_em: string
}

export interface LimitePlanoResposta {
  plano_nome: string
  personas_usadas: number
  personas_max: number
  publicacoes_hoje: number
  publicacoes_max_dia: number
  marketplaces_disponiveis: string[]
  features_disponiveis: string[]
  trial_ativo: boolean
  trial_expira_em: string | null
}

// ── Persona ─────────────────────────────────────────────────────────────────

export interface PersonaFetchProfile {
  category_ids: number[]
  min_commission?: number | null
}

export interface EstiloLinguagem {
  tom: number        // 0=Casual, 10=Formal
  linguagem: number  // 0=Simples, 10=Técnica
  abordagem: number  // 0=Informativa, 10=Persuasiva
  energia: number    // 0=Tranquila, 10=Empolgante
  emoji: number      // 0=Sem emojis, 10=Muitos emojis
}

export const ESTILO_PADRAO: EstiloLinguagem = {
  tom: 5,
  linguagem: 5,
  abordagem: 5,
  energia: 5,
  emoji: 5,
}

export interface PersonaCriar {
  nome: string
  descricao_perfil: string
  categorias_interesse: string[]
  estilo_linguagem: EstiloLinguagem
  pontuacao_minima: number
  min_comissao: number
  fetch_profile?: PersonaFetchProfile | null
}

export type PersonaAtualizar = Partial<PersonaCriar>

export interface PersonaResposta {
  id: string
  nome: string
  descricao_perfil: string
  categorias_interesse: string[]
  estilo_linguagem?: EstiloLinguagem | null
  pontuacao_minima: number
  min_comissao: number
  fetch_profile?: PersonaFetchProfile | null
  ativa: boolean
  criado_em: string
  total_grupos?: number
}

// ── Grupo ───────────────────────────────────────────────────────────────────

export interface GrupoCriar {
  id_grupo_whatsapp: string
  nome: string
  membros_estimados?: number
}

export interface GrupoResposta {
  id: string
  persona_id: string
  id_grupo_whatsapp: string
  nome: string
  membros_estimados: number | null
  ativo: boolean
  criado_em: string
}

// ── Dashboard ───────────────────────────────────────────────────────────────

export interface KPIComparativo {
  valor_atual: number
  valor_anterior: number
  variacao_percentual: number
}

export interface KPIsConsolidados {
  receita_estimada: KPIComparativo
  cliques: KPIComparativo
  conversoes: KPIComparativo
  publicacoes_enviadas: KPIComparativo
}

export interface ResumoDashboard {
  kpis: KPIsConsolidados
  periodo: string
  plano_basico: boolean
}

export interface PontoGrafico {
  data: string
  cliques: number
  conversoes: number
  receita: number
}

export interface DadosGrafico {
  pontos: PontoGrafico[]
}

export interface GraficoDashboard {
  dados: DadosGrafico
  plano_basico: boolean
}

export interface PerformancePersona {
  persona_id: string
  persona_nome: string
  cliques: number
  conversoes: number
  receita_estimada: number
  publicacoes: number
  percentual_receita: number
}

export interface PersonasDashboard {
  personas: PerformancePersona[]
  plano_basico: boolean
}

export interface TopOferta {
  posicao: number
  oferta_id: string
  titulo: string
  marketplace: string
  persona_nome: string
  percentual_desconto: number | null
  cliques: number
  conversoes: number
}

export interface TopOfertasDashboard {
  ofertas: TopOferta[]
  limite: number
}

export interface StatusScraper {
  marketplace: string
  status: 'ativo' | 'lento' | 'falhou' | 'inativo'
  ultimo_ciclo: string | null
  ofertas_capturadas: number
  erros_recentes: number
}

export interface StatusSistema {
  whatsapp_status: string
  whatsapp_numero: string | null
  scrapers: StatusScraper[]
  classificador_status: string
  classificacoes_hoje: number
  plano_nome: string
  publicacoes_hoje: number
  publicacoes_limite: number
  renovacao_ou_expiracao: string | null
}

export interface ProdutosPipeline {
  total: number
  pendente: number
  aprovado: number
  rejeitado: number
  enviado: number
  novos_hoje: number
}

export interface AnaliseIAPipeline {
  total: number
  aprovadas: number
  rejeitadas: number
  taxa_aprovacao: number
}

export interface GruposPipeline {
  total_grupos: number
  total_membros: number
}

export interface MonitoramentoPipeline {
  grupos_monitorados: number
  capturas_hoje: number
}

export interface PipelineDashboard {
  produtos: ProdutosPipeline
  analise_ia: AnaliseIAPipeline
  grupos: GruposPipeline
  monitoramento: MonitoramentoPipeline
  links_gerados: number
}

// ── API genérico ─────────────────────────────────────────────────────────────

export interface RespostaBase<T> {
  dados: T | null
  erro: string | null
}

export interface RespostaPaginada<T> {
  itens: T[]
  total: number
  pagina: number
  por_pagina: number
  total_paginas: number
}

// ── Admin ────────────────────────────────────────────────────────────────────

export interface AdminPlanoResumo {
  id: string
  nome: string
  preco_mensal: number
}

export interface AdminPersonaResumo {
  id: string
  nome: string
  ativa: boolean
  total_grupos: number
  criado_em: string
}

export interface AdminGrupoResumo {
  id: string
  nome: string
  id_grupo_whatsapp: string
  membros_estimados: number | null
  ativo: boolean
  criado_em: string
}

export interface AdminUsuarioLista {
  id: string
  nome: string
  email: string
  status: StatusUsuario
  perfil_admin: boolean
  plano: AdminPlanoResumo | null
  total_personas: number
  total_grupos: number
  em_trial: boolean
  trial_expira_em: string | null
  criado_em: string
}

export interface AdminUsuarioDetalhe {
  id: string
  nome: string
  email: string
  status: StatusUsuario
  perfil_admin: boolean
  plano: AdminPlanoResumo | null
  stripe_cliente_id: string | null
  stripe_assinatura_id: string | null
  em_trial: boolean
  trial_expira_em: string | null
  criado_em: string
  personas: AdminPersonaResumo[]
}

export interface AdminKPIs {
  total_usuarios: number
  usuarios_ativos: number
  usuarios_trial: number
  total_personas: number
  total_grupos: number
  total_publicacoes: number
  publicacoes_hoje: number
  total_ofertas: number
  receita_estimada_total: number
  total_produtos_shopee: number
  analises_ia_hoje: number
  instancias_conectadas: number
  usuarios_com_credenciais_shopee: number
}

export interface AdminUsuariosPorPlano {
  plano: string
  quantidade: number
}

export interface AdminPublicacoesPorDia {
  data: string
  quantidade: number
}

export interface AdminUsuariosPorDia {
  data: string
  quantidade: number
}

export interface AdminDashboardGerencial {
  kpis: AdminKPIs
  usuarios_por_plano: AdminUsuariosPorPlano[]
  cadastros_por_dia: AdminUsuariosPorDia[]
  publicacoes_por_dia: AdminPublicacoesPorDia[]
}

export interface FeatureFlag {
  nome: string
  descricao: string
  ativo: boolean
}

export interface AdminSessaoWhatsApp {
  id: string
  usuario_id: string
  usuario_nome: string
  usuario_email: string
  numero_whatsapp: string | null
  status: 'pendente' | 'conectado' | 'desconectado'
  is_master: boolean
  criado_em: string
  dias_ativo: number
  warming_override_dias: number | null
  nivel_warming: number
  limite_diario: number
  label_nivel: string
  grupos_monitorados: number
  grupos_envio: number
}

// ── Afiliados / Credenciais ──────────────────────────────────────────────────

export interface StatusCredenciaisShopee {
  configurado: boolean
  app_id_prefixo: string | null
  status: 'ativo' | 'expirado' | 'invalido' | null
  criado_em: string | null
  atualizado_em: string | null
}

// ── WhatsApp ─────────────────────────────────────────────────────────────

export type StatusWhatsapp = 'pendente' | 'conectado' | 'desconectado'

export interface WhatsappStatusResposta {
  provisionada: boolean
  status: StatusWhatsapp | null
  numero_whatsapp: string | null
}

export interface WhatsappProvisionarResposta {
  id: string
  status: string
  container_id: string
}

export interface WhatsappQRCodeResposta {
  qr_base64: string | null
  pairing_code: string | null
}

export interface GrupoWhatsappLive {
  id_grupo_whatsapp: string
  nome: string
  membros: number | null
}

export interface CriarGrupoWhatsappRequest {
  subject: string
  participants: string[]
  description?: string
  image_url?: string
  image_base64?: string
}

export interface CriarGrupoWhatsappResposta {
  id_grupo_whatsapp: string
  nome: string
  membros: number
  participantes: Array<{ id: string; admin?: string }>
}

export interface EditarGrupoWhatsappRequest {
  group_jid: string
  subject?: string
  description?: string
  image_url?: string
  image_base64?: string
}

export interface InfoGrupoResposta {
  id_grupo_whatsapp: string
  nome: string
  descricao: string
  foto_url: string
  membros: number
  participantes: Array<{ id: string; admin?: string }>
}

export interface GrupoUnificado {
  id: string
  persona_id: string
  persona_nome: string
  id_grupo_whatsapp: string
  nome: string
  membros_estimados: number | null
  ativo: boolean
  criado_em: string | null
}

export interface GrupoPendenteResposta {
  id: string
  id_grupo_whatsapp: string
  nome: string
  membros_estimados: number | null
  criado_em: string | null
}

// ── Ofertas ──────────────────────────────────────────────────────────────

export interface OfertaResposta {
  id: string
  marketplace: string
  titulo: string
  categorias: string[]
  preco_atual: number
  preco_original: number | null
  percentual_desconto: number | null
  nota_media: number | null
  quantidade_avaliacoes: number | null
  quantidade_vendas: number | null
  url_produto: string
  url_imagem: string | null
  capturado_em: string
  valido_ate: string | null
}

export interface RespostaPaginada<T> {
  itens: T[]
  total: number
  pagina: number
  por_pagina: number
  total_paginas: number
}

export interface OfertasStats {
  total_ofertas: number
  por_marketplace: Record<string, number>
  desconto_medio: number
  maior_desconto: number
  ultimo_scraping: string | null
}

export interface ScraperResultado {
  status: string
  ofertas_coletadas: number
  ofertas_salvas: number
  erros?: number
  marketplace?: string
  mensagem?: string
}

// ── Shopee ───────────────────────────────────────────────────────────────

export type StatusProdutoShopee = 'pendente' | 'aprovado' | 'rejeitado' | 'enviado' | 'expirado'
export type OrigemProduto = 'api' | 'monitoramento' | 'manual'

export interface ProdutoShopeeResposta {
  id: string
  shopee_product_id: string
  nome: string
  url_imagem: string | null
  preco_original: number | null
  preco_com_desconto: number
  percentual_desconto: number | null
  percentual_comissao: number
  valor_comissao: number | null
  link_afiliado: string | null
  categoria: string | null
  tags: string[]
  status: StatusProdutoShopee
  origem: OrigemProduto
  avaliacao: number | null
  quantidade_vendida: number | null
  expira_em: string | null
}

export interface AnaliseProdutoPersonaResposta {
  id: string
  produto_id: string
  persona_id: string
  persona_nome: string
  relevante: boolean
  pontuacao_relevancia: number
  justificativa: string | null
  texto_gerado: string | null
  criado_em: string
}

export interface ProdutoComAnalisesResposta extends ProdutoShopeeResposta {
  analises: AnaliseProdutoPersonaResposta[]
  total_analises: number
  analises_relevantes: number
}

export interface CampanhaShopeeResposta {
  id: string
  persona_id: string
  nome: string
  max_membros_por_grupo: number
  horario_inicio_envio: string | null
  horario_fim_envio: string | null
  max_envios_por_dia: number
  ativo: boolean
  total_grupos: number
  // métricas calculadas
  total_membros: number
  total_enviados: number
  total_pendentes: number
  total_falhas: number
  enviados_hoje: number
}

export interface MetricasCampanhasResposta {
  limite_plano: number
  limite_warming: number
  dias_ativo_whatsapp: number
  enviados_hoje_total: number
  total_enviados_geral: number
  nivel_warming_nome: string
  nivel_warming_numero: number
  proximo_nivel_em_dias: number
  proximo_nivel_limite: number
}

export interface CampanhaShopeeCriar {
  persona_id: string
  nome: string
  max_membros_por_grupo?: number
  horario_inicio_envio?: string
  horario_fim_envio?: string
  max_envios_por_dia?: number
}

export interface CampanhaShopeeAtualizar {
  nome?: string
  max_membros_por_grupo?: number
  horario_inicio_envio?: string
  horario_fim_envio?: string
  max_envios_por_dia?: number
  ativo?: boolean
}

export type StatusGrupoCampanha = 'aberto' | 'cheio' | 'criando'

export interface GrupoWhatsAppCampanhaResposta {
  id: string
  campanha_id: string
  numero: number
  nome_exibicao: string | null
  id_grupo_whatsapp: string | null
  status: StatusGrupoCampanha
  total_membros: number
}

export interface GrupoWhatsAppEvolution {
  id: string
  persona_id: string
  id_grupo_whatsapp: string
  nome: string
  membros_estimados: number | null
  ativo: boolean
}

export interface GrupoMonitoradoShopee {
  id: number
  group_jid: string
  nome_grupo: string | null
  ativo: boolean
  capturar_todas_mensagens: boolean
}

export interface AtividadeMonitoramentoShopee {
  total_mensagens: number
  mensagens_com_shopee: number
  produtos_clonados: number
}

// ── Produtos Capturados (via grupos monitorados) ─────────────────────────────

export type StatusConversaoProduto = 'pendente' | 'sucesso' | 'erro'

export interface ProdutoCapturadoResposta {
  id: number
  url_original: string
  url_afiliado: string | null
  item_id: number | null
  nome_produto: string | null
  status_conversao: StatusConversaoProduto
  erro_conversao: string | null
  enviado_para_grupos: boolean
  criado_em: string
  produto_shopee_id: string | null
  produto_nome: string | null
  produto_imagem: string | null
  produto_preco: number | null
  produto_preco_original: number | null
  produto_percentual_desconto: number | null
  produto_comissao: number | null
  produto_valor_comissao: number | null
  produto_link_afiliado: string | null
  produto_status: string | null
  produto_categoria: string | null
  produto_tags: string[]
  produto_avaliacao: number | null
  produto_quantidade_vendida: number | null
  produto_expira_em: string | null
}