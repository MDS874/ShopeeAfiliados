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
  token_type: 'bearer'
  expira_em: string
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
  plano: PlanoResumido | null
  trial_expira_em: string | null
  em_trial: boolean
  criado_em: string
}

// ── Plano ───────────────────────────────────────────────────────────────────

export interface PlanoCompleto {
  id: string
  nome: string
  preco_mensal: number
  max_personas: number
  max_grupos_por_persona: number
  marketplaces_permitidos: string[]
  max_publicacoes_dia: number
  duracao_trial_dias: number
  stripe_price_id: string | null
  ativo: boolean
}

export interface LimitePlanoResposta {
  personas: { usado: number; maximo: number; percentual: number }
  grupos: { usado: number; maximo: number; percentual: number }
  publicacoes_hoje: { usado: number; maximo: number; percentual: number }
  marketplaces: string[]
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
  atual: number
  anterior: number
  variacao_percentual: number
  tendencia: 'alta' | 'baixa' | 'estavel'
}

export interface KPIsDashboard {
  publicacoes_hoje: KPIComparativo
  ofertas_processadas: KPIComparativo
  receita_estimada: KPIComparativo
  taxa_aprovacao_ia: KPIComparativo
}

export interface DashboardCompleto {
  kpis: KPIsDashboard
  graficos: {
    publicacoes_por_dia: Array<{ data: string; quantidade: number }>
    receita_por_marketplace: Array<{ marketplace: string; receita: number }>
  }
  top_ofertas: Array<{
    oferta_id: string
    titulo: string
    cliques: number
    conversoes: number
    receita: number
  }>
}

// ── API genérico ─────────────────────────────────────────────────────────────

export interface RespostaBase<T> {
  sucesso: boolean
  dados: T | null
  mensagem: string | null
}

export interface RespostaPaginada<T> {
  sucesso: boolean
  dados: T[]
  total: number
  pagina: number
  tamanho: number
  mensagem: string | null
}
