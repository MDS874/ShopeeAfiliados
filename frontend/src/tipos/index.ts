/**
 * Tipos TypeScript que espelham os esquemas Pydantic do backend.
 * Mantido em sync com backend/app/esquemas/*.py
 */

// ── Autenticação ────────────────────────────────────────────────────────────

export interface RegistroUsuario {
  nome: string
  email: string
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
  trial_ativo: boolean
  trial_expira_em: string | null
}

// ── Persona ─────────────────────────────────────────────────────────────────

export interface PersonaCriar {
  nome: string
  descricao_perfil: string
  categorias_interesse: string[]
  tom_de_voz: string
  pontuacao_minima: number
}

export type PersonaAtualizar = Partial<PersonaCriar>

export interface PersonaResposta {
  id: string
  usuario_id: string
  nome: string
  descricao_perfil: string
  categorias_interesse: string[]
  tom_de_voz: string
  pontuacao_minima: number
  ativa: boolean
  criado_em: string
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