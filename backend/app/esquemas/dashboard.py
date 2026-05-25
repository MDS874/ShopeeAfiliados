"""
Módulo: esquemas/dashboard.py
Responsabilidade: Schemas Pydantic para endpoints do dashboard.
Diferenciados por nível de plano (básico vs completo) conforme seção 6.7 doc técnico.
"""
import uuid
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


# ── Parâmetros de período ─────────────────────────────────────────────────────

class ParamsperiodoDashboard(BaseModel):
    """Parâmetros de filtro de período para o dashboard."""
    periodo: Literal["hoje", "7d", "30d", "custom"] = "7d"
    data_inicio: Optional[date] = None
    data_fim: Optional[date] = None


# ── KPIs ──────────────────────────────────────────────────────────────────────

class KPIComparativo(BaseModel):
    """Indicador com comparativo percentual em relação ao período anterior."""
    valor_atual: float
    valor_anterior: float
    variacao_percentual: float

    @classmethod
    def calcular(cls, atual: float, anterior: float) -> "KPIComparativo":
        if anterior == 0:
            variacao = 0.0
        else:
            variacao = ((atual - anterior) / anterior) * 100
        return cls(
            valor_atual=atual,
            valor_anterior=anterior,
            variacao_percentual=round(variacao, 2),
        )


class KPIsConsolidados(BaseModel):
    """Bloco de KPIs consolidados — exibido no topo do dashboard."""
    receita_estimada: KPIComparativo
    cliques: KPIComparativo
    conversoes: KPIComparativo
    publicacoes_enviadas: KPIComparativo


# ── Gráfico de evolução ───────────────────────────────────────────────────────

class PontoGrafico(BaseModel):
    """Ponto de dados para gráfico de linha."""
    data: date
    cliques: int
    conversoes: int
    receita: float  # Apenas plano Completo


class DadosGrafico(BaseModel):
    """Série de dados para gráfico de evolução."""
    pontos: list[PontoGrafico]


# ── Performance por persona ───────────────────────────────────────────────────

class PerformancePersona(BaseModel):
    """Card de performance de uma persona no dashboard."""
    persona_id: uuid.UUID
    persona_nome: str
    cliques: int
    conversoes: int
    receita_estimada: float
    publicacoes: int
    percentual_receita: float  # % da receita total


# ── Top ofertas ───────────────────────────────────────────────────────────────

class TopOferta(BaseModel):
    """Item da tabela de top ofertas."""
    posicao: int
    oferta_id: uuid.UUID
    titulo: str
    marketplace: str
    persona_nome: str
    percentual_desconto: Optional[float]
    cliques: int
    conversoes: int


# ── Status do sistema ─────────────────────────────────────────────────────────

class StatusScraper(BaseModel):
    """Status de um scraper de marketplace."""
    marketplace: str
    status: Literal["ativo", "lento", "falhou", "inativo"]
    ultimo_ciclo: Optional[datetime]
    ofertas_capturadas: int
    erros_recentes: int


class StatusSistema(BaseModel):
    """Painel de status em tempo real — apenas plano Completo."""
    whatsapp_status: str  # pendente | conectado | desconectado
    whatsapp_numero: Optional[str]
    scrapers: list[StatusScraper]
    classificador_status: str
    classificacoes_hoje: int
    plano_nome: str
    publicacoes_hoje: int
    publicacoes_limite: int
    renovacao_ou_expiracao: Optional[datetime]


# ── Respostas dos endpoints ───────────────────────────────────────────────────

class ResumoDashboard(BaseModel):
    """Resposta do GET /dashboard/resumo — KPIs consolidados."""
    kpis: KPIsConsolidados
    periodo: str
    plano_basico: bool  # True = Free/Starter, False = Pro/Business


class GraficoDashboard(BaseModel):
    """Resposta do GET /dashboard/grafico."""
    dados: DadosGrafico
    plano_basico: bool


class PersonasDashboard(BaseModel):
    """Resposta do GET /dashboard/personas."""
    personas: list[PerformancePersona]
    plano_basico: bool


class TopOfertasDashboard(BaseModel):
    """Resposta do GET /dashboard/top-ofertas."""
    ofertas: list[TopOferta]
    limite: int  # 3 para básico, 10 para completo


# ── Pipeline de produtos ──────────────────────────────────────────────────────

class ProdutosPipeline(BaseModel):
    """Funil de produtos Shopee visíveis ao usuário via suas personas."""
    total: int
    pendente: int
    aprovado: int
    rejeitado: int
    enviado: int
    novos_hoje: int


class AnaliseIAPipeline(BaseModel):
    """Estatísticas das análises de IA para as personas do usuário."""
    total: int
    aprovadas: int
    rejeitadas: int
    taxa_aprovacao: float  # 0.0 – 100.0


class GruposPipeline(BaseModel):
    """Alcance dos grupos WhatsApp de campanha do usuário."""
    total_grupos: int
    total_membros: int


class MonitoramentoPipeline(BaseModel):
    """Atividade de monitoramento de grupos."""
    grupos_monitorados: int
    capturas_hoje: int


class PipelineDashboard(BaseModel):
    """Resposta do GET /dashboard/pipeline."""
    produtos: ProdutosPipeline
    analise_ia: AnaliseIAPipeline
    grupos: GruposPipeline
    monitoramento: MonitoramentoPipeline
    links_gerados: int  # links no cache de afiliados

