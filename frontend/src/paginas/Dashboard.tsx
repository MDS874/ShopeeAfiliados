/**
 * Dashboard principal — integrado com API /dashboard.
 * Exibe KPIs comparativos, gráficos de evolução, performance por persona,
 * top ofertas e status do sistema em tempo real.
 */
import { useEffect, useState, useCallback } from 'react'
import {
  TrendingUp,
  TrendingDown,
  Minus,
  Send,
  ShoppingCart,
  DollarSign,
  MousePointerClick,
  Wifi,
  WifiOff,
  Bot,
  LayoutDashboard,
  Loader2,
  AlertCircle,
  Trophy,
  Activity,
  Package,
  BrainCircuit,
  Users,
  Radio,
  CheckCircle2,
  XCircle,
} from 'lucide-react'
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Title,
  Tooltip,
  Legend,
  Filler,
} from 'chart.js'
import { Line, Bar } from 'react-chartjs-2'
import { dashboardServico } from '../servicos/dashboard'
import type {
  ResumoDashboard,
  GraficoDashboard,
  PersonasDashboard,
  TopOfertasDashboard,
  StatusSistema,
  KPIComparativo,
  PipelineDashboard,
} from '../tipos'

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Title,
  Tooltip,
  Legend,
  Filler,
)

type Periodo = 'hoje' | '7d' | '30d'

const periodosLabel: Record<Periodo, string> = {
  hoje: 'Hoje',
  '7d': '7 dias',
  '30d': '30 dias',
}

function formatarVariacao(kpi: KPIComparativo) {
  const v = kpi.variacao_percentual
  if (v > 0) return { texto: `+${v.toFixed(1)}%`, cor: 'text-green-600', icone: TrendingUp }
  if (v < 0) return { texto: `${v.toFixed(1)}%`, cor: 'text-red-600', icone: TrendingDown }
  return { texto: '0%', cor: 'text-gray-400', icone: Minus }
}

function formatarMoeda(valor: number) {
  return valor.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })
}

export default function PaginaDashboard() {
  const [periodo, setPeriodo] = useState<Periodo>('7d')
  const [carregando, setCarregando] = useState(true)
  const [erro, setErro] = useState<string | null>(null)

  const [resumo, setResumo] = useState<ResumoDashboard | null>(null)
  const [grafico, setGrafico] = useState<GraficoDashboard | null>(null)
  const [personas, setPersonas] = useState<PersonasDashboard | null>(null)
  const [topOfertas, setTopOfertas] = useState<TopOfertasDashboard | null>(null)
  const [status, setStatus] = useState<StatusSistema | null>(null)
  const [pipeline, setPipeline] = useState<PipelineDashboard | null>(null)

  const carregar = useCallback(async () => {
    setCarregando(true)
    setErro(null)
    try {
      const params = { periodo }
      const [rResumo, rGrafico, rPersonas, rTop, rStatus, rPipeline] = await Promise.all([
        dashboardServico.resumo(params),
        dashboardServico.grafico(params),
        dashboardServico.personas(params),
        dashboardServico.topOfertas(params),
        dashboardServico.statusSistema(),
        dashboardServico.pipeline(),
      ])
      setResumo(rResumo.dados)
      setGrafico(rGrafico.dados)
      setPersonas(rPersonas.dados)
      setTopOfertas(rTop.dados)
      setStatus(rStatus.dados)
      setPipeline(rPipeline.dados)
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : 'Erro ao carregar dashboard'
      setErro(msg)
    } finally {
      setCarregando(false)
    }
  }, [periodo])

  useEffect(() => {
    carregar()
  }, [carregar])

  if (carregando) {
    return (
      <div className="flex items-center justify-center h-full min-h-[400px]">
        <Loader2 className="w-8 h-8 animate-spin text-brand-600" />
      </div>
    )
  }

  if (erro) {
    return (
      <div className="flex flex-col items-center justify-center h-full min-h-[400px] gap-3">
        <AlertCircle className="w-10 h-10 text-red-400" />
        <p className="text-sm text-red-600">{erro}</p>
        <button onClick={carregar} className="btn-primario text-sm">
          Tentar novamente
        </button>
      </div>
    )
  }

  const kpis = resumo?.kpis
  const kpiCards = kpis
    ? [
        {
          label: 'Publicações',
          valor: kpis.publicacoes_enviadas.valor_atual.toLocaleString('pt-BR'),
          kpi: kpis.publicacoes_enviadas,
          icone: Send,
          cor: 'text-blue-600',
          bg: 'bg-blue-50',
        },
        {
          label: 'Cliques',
          valor: kpis.cliques.valor_atual.toLocaleString('pt-BR'),
          kpi: kpis.cliques,
          icone: MousePointerClick,
          cor: 'text-green-600',
          bg: 'bg-green-50',
        },
        {
          label: 'Conversões',
          valor: kpis.conversoes.valor_atual.toLocaleString('pt-BR'),
          kpi: kpis.conversoes,
          icone: ShoppingCart,
          cor: 'text-purple-600',
          bg: 'bg-purple-50',
        },
        {
          label: 'Receita estimada',
          valor: formatarMoeda(kpis.receita_estimada.valor_atual),
          kpi: kpis.receita_estimada,
          icone: DollarSign,
          cor: 'text-orange-600',
          bg: 'bg-orange-50',
        },
      ]
    : []

  // ── Chart data ──────────────────────────────────────────────────────────
  const pontos = grafico?.dados?.pontos ?? []
  const labels = pontos.map((p) => {
    const d = new Date(p.data + 'T00:00:00')
    return d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })
  })

  const chartLineData = {
    labels,
    datasets: [
      {
        label: 'Cliques',
        data: pontos.map((p) => p.cliques),
        borderColor: 'rgb(59,130,246)',
        backgroundColor: 'rgba(59,130,246,0.1)',
        fill: true,
        tension: 0.3,
      },
      ...(grafico?.plano_basico
        ? []
        : [
            {
              label: 'Conversões',
              data: pontos.map((p) => p.conversoes),
              borderColor: 'rgb(168,85,247)',
              backgroundColor: 'rgba(168,85,247,0.1)',
              fill: true,
              tension: 0.3,
            },
          ]),
    ],
  }

  const chartReceitaData = {
    labels,
    datasets: [
      {
        label: 'Receita (R$)',
        data: pontos.map((p) => p.receita),
        backgroundColor: 'rgba(249,115,22,0.7)',
        borderRadius: 4,
      },
    ],
  }

  const chartOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: { legend: { position: 'top' as const, labels: { boxWidth: 12, font: { size: 11 } } } },
    scales: { y: { beginAtZero: true } },
  }

  return (
    <div>
      <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <LayoutDashboard className="w-5 h-5 text-brand-600" />
          <div>
            <h1 className="text-lg font-bold text-gray-900">Dashboard</h1>
            <p className="text-sm text-gray-500">Visão geral do seu desempenho</p>
          </div>
        </div>
        <div className="flex gap-1 bg-gray-100 rounded-lg p-1">
          {(Object.keys(periodosLabel) as Periodo[]).map((p) => (
            <button
              key={p}
              onClick={() => setPeriodo(p)}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors ${
                periodo === p
                  ? 'bg-white text-gray-900 shadow-sm'
                  : 'text-gray-500 hover:text-gray-700'
              }`}
            >
              {periodosLabel[p]}
            </button>
          ))}
        </div>
      </div>
      <div className="p-8 space-y-6">
      {/* KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {kpiCards.map(({ label, valor, kpi, icone: Icone, cor, bg }) => {
          const v = formatarVariacao(kpi)
          const IconeVar = v.icone
          return (
            <div key={label} className="card p-5">
              <div className="flex items-center justify-between mb-3">
                <span className="text-sm font-medium text-gray-600">{label}</span>
                <div className={`p-2 rounded-lg ${bg}`}>
                  <Icone className={`w-4 h-4 ${cor}`} />
                </div>
              </div>
              <p className="text-2xl font-bold text-gray-900">{valor}</p>
              <div className="flex items-center gap-1 mt-1">
                <IconeVar className={`w-3 h-3 ${v.cor}`} />
                <span className={`text-xs font-medium ${v.cor}`}>{v.texto}</span>
                <span className="text-xs text-gray-400">vs período anterior</span>
              </div>
            </div>
          )
        })}
      </div>

      {/* Pipeline Operacional */}
      {pipeline && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Funil de Produtos */}
          <div className="card">
            <div className="card-header flex items-center gap-2">
              <Package className="w-4 h-4 text-brand-600" />
              <h2 className="text-sm font-semibold text-gray-700">Pipeline de Produtos</h2>
              {pipeline.produtos.novos_hoje > 0 && (
                <span className="ml-auto text-xs bg-green-100 text-green-700 font-medium px-2 py-0.5 rounded-full">
                  +{pipeline.produtos.novos_hoje} hoje
                </span>
              )}
            </div>
            <div className="card-body space-y-2">
              {(
                [
                  { label: 'Total no catálogo', valor: pipeline.produtos.total, cor: 'bg-gray-100 text-gray-700' },
                  { label: 'Pendentes de análise', valor: pipeline.produtos.pendente, cor: 'bg-yellow-100 text-yellow-700' },
                  { label: 'Aprovados', valor: pipeline.produtos.aprovado, cor: 'bg-green-100 text-green-700' },
                  { label: 'Rejeitados', valor: pipeline.produtos.rejeitado, cor: 'bg-red-100 text-red-700' },
                  { label: 'Enviados', valor: pipeline.produtos.enviado, cor: 'bg-blue-100 text-blue-700' },
                ] as { label: string; valor: number; cor: string }[]
              ).map(({ label, valor, cor }) => (
                <div key={label} className="flex items-center justify-between py-1.5 border-b border-gray-50 last:border-0">
                  <span className="text-sm text-gray-600">{label}</span>
                  <span className={`text-xs font-semibold px-2.5 py-1 rounded-full ${cor}`}>{valor.toLocaleString('pt-BR')}</span>
                </div>
              ))}
            </div>
          </div>

          {/* IA + Grupos + Monitoramento */}
          <div className="space-y-4">
            {/* Análise IA */}
            <div className="card p-4">
              <div className="flex items-center gap-2 mb-3">
                <BrainCircuit className="w-4 h-4 text-purple-600" />
                <h3 className="text-sm font-semibold text-gray-700">Análise de IA</h3>
                <span className="ml-auto text-xs text-gray-400">{pipeline.analise_ia.total.toLocaleString('pt-BR')} análises</span>
              </div>
              <div className="flex items-center gap-3 mb-2">
                <div className="flex-1 bg-gray-100 rounded-full h-2 overflow-hidden">
                  <div
                    className="h-2 rounded-full bg-green-500 transition-all"
                    style={{ width: `${pipeline.analise_ia.taxa_aprovacao}%` }}
                  />
                </div>
                <span className="text-sm font-bold text-green-700 w-12 text-right">{pipeline.analise_ia.taxa_aprovacao.toFixed(1)}%</span>
              </div>
              <div className="flex gap-4 text-xs text-gray-500">
                <span className="flex items-center gap-1"><CheckCircle2 className="w-3.5 h-3.5 text-green-500" />{pipeline.analise_ia.aprovadas} aprovadas</span>
                <span className="flex items-center gap-1"><XCircle className="w-3.5 h-3.5 text-red-400" />{pipeline.analise_ia.rejeitadas} rejeitadas</span>
              </div>
            </div>

            {/* Grupos e Alcance */}
            <div className="card p-4">
              <div className="flex items-center gap-2 mb-3">
                <Users className="w-4 h-4 text-indigo-600" />
                <h3 className="text-sm font-semibold text-gray-700">Alcance dos Grupos</h3>
              </div>
              <div className="flex gap-6">
                <div>
                  <p className="text-2xl font-bold text-gray-900">{pipeline.grupos.total_membros.toLocaleString('pt-BR')}</p>
                  <p className="text-xs text-gray-500 mt-0.5">membros no total</p>
                </div>
                <div>
                  <p className="text-2xl font-bold text-gray-900">{pipeline.grupos.total_grupos}</p>
                  <p className="text-xs text-gray-500 mt-0.5">grupos ativos</p>
                </div>
                <div>
                  <p className="text-2xl font-bold text-gray-900">{pipeline.links_gerados}</p>
                  <p className="text-xs text-gray-500 mt-0.5">links gerados</p>
                </div>
              </div>
            </div>

            {/* Monitoramento */}
            <div className="card p-4">
              <div className="flex items-center gap-2 mb-3">
                <Radio className="w-4 h-4 text-orange-500" />
                <h3 className="text-sm font-semibold text-gray-700">Monitoramento</h3>
              </div>
              <div className="flex gap-6">
                <div>
                  <p className="text-2xl font-bold text-gray-900">{pipeline.monitoramento.grupos_monitorados}</p>
                  <p className="text-xs text-gray-500 mt-0.5">grupos monitorados</p>
                </div>
                <div>
                  <p className="text-2xl font-bold text-gray-900">{pipeline.monitoramento.capturas_hoje}</p>
                  <p className="text-xs text-gray-500 mt-0.5">capturas hoje</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <div className="card-header">
            <h2 className="text-sm font-semibold text-gray-700">Evolução de cliques{!grafico?.plano_basico && ' e conversões'}</h2>
          </div>
          <div className="card-body" style={{ height: 260 }}>
            {pontos.length > 0 ? (
              <Line data={chartLineData} options={chartOptions} />
            ) : (
              <div className="flex items-center justify-center h-full text-sm text-gray-400">
                Nenhum dado no período selecionado
              </div>
            )}
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h2 className="text-sm font-semibold text-gray-700">Receita por dia</h2>
          </div>
          <div className="card-body" style={{ height: 260 }}>
            {pontos.length > 0 && !grafico?.plano_basico ? (
              <Bar data={chartReceitaData} options={chartOptions} />
            ) : (
              <div className="flex items-center justify-center h-full text-sm text-gray-400">
                {grafico?.plano_basico
                  ? 'Disponível nos planos Pro e Business'
                  : 'Nenhum dado no período selecionado'}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Performance por persona + Top ofertas */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Personas */}
        <div className="card">
          <div className="card-header">
            <h2 className="text-sm font-semibold text-gray-700">Performance por persona</h2>
          </div>
          <div className="card-body">
            {(personas?.personas?.length ?? 0) > 0 ? (
              <div className="space-y-3">
                {personas!.personas.map((p) => (
                  <div key={p.persona_id} className="flex items-center gap-3 p-3 bg-gray-50 rounded-lg">
                    <div className="w-8 h-8 rounded-full bg-brand-100 flex items-center justify-center">
                      <Bot className="w-4 h-4 text-brand-600" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium text-gray-900 truncate">{p.persona_nome}</p>
                      <p className="text-xs text-gray-500">
                        {p.cliques} cliques · {p.conversoes} conv · {p.publicacoes} pub
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-sm font-semibold text-gray-900">{formatarMoeda(p.receita_estimada)}</p>
                      <p className="text-xs text-gray-400">{p.percentual_receita}%</p>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="flex items-center justify-center py-8 text-sm text-gray-400">
                Nenhuma persona com dados no período
              </div>
            )}
          </div>
        </div>

        {/* Top ofertas */}
        <div className="card">
          <div className="card-header flex items-center gap-2">
            <Trophy className="w-4 h-4 text-amber-500" />
            <h2 className="text-sm font-semibold text-gray-700">
              Top {topOfertas?.limite ?? 3} ofertas
            </h2>
          </div>
          <div className="card-body">
            {(topOfertas?.ofertas?.length ?? 0) > 0 ? (
              <div className="space-y-2">
                {topOfertas!.ofertas.map((o) => (
                  <div key={o.oferta_id} className="flex items-center gap-3 p-3 bg-gray-50 rounded-lg">
                    <span className="w-6 h-6 flex items-center justify-center rounded-full bg-amber-100 text-amber-700 text-xs font-bold">
                      {o.posicao}
                    </span>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium text-gray-900 truncate">{o.titulo}</p>
                      <p className="text-xs text-gray-500">
                        {o.marketplace} · {o.persona_nome}
                        {o.percentual_desconto != null && ` · ${o.percentual_desconto.toFixed(0)}% off`}
                      </p>
                    </div>
                    <div className="text-right text-xs text-gray-500">
                      <p>{o.cliques} cliques</p>
                      <p>{o.conversoes} conv</p>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="flex items-center justify-center py-8 text-sm text-gray-400">
                Nenhuma oferta no período
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Status do sistema */}
      {status && (
        <div className="card">
          <div className="card-header flex items-center gap-2">
            <Activity className="w-4 h-4 text-brand-600" />
            <h2 className="text-sm font-semibold text-gray-700">Status do sistema</h2>
          </div>
          <div className="card-body">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              {/* WhatsApp */}
              <div className="flex items-center gap-2">
                {status.whatsapp_status === 'conectado' ? (
                  <Wifi className="w-4 h-4 text-green-500" />
                ) : (
                  <WifiOff className="w-4 h-4 text-red-400" />
                )}
                <div>
                  <p className="text-xs text-gray-500">WhatsApp</p>
                  <p className="text-sm font-medium capitalize">{status.whatsapp_status}</p>
                </div>
              </div>

              {/* Classificador */}
              <div className="flex items-center gap-2">
                <div
                  className={`w-2 h-2 rounded-full ${
                    status.classificador_status === 'ativo' ? 'bg-green-500' : 'bg-red-400'
                  }`}
                />
                <div>
                  <p className="text-xs text-gray-500">Classificador IA</p>
                  <p className="text-sm font-medium">{status.classificacoes_hoje} hoje</p>
                </div>
              </div>

              {/* Publicações */}
              <div>
                <p className="text-xs text-gray-500">Publicações hoje</p>
                <p className="text-sm font-medium">
                  {status.publicacoes_hoje} / {status.publicacoes_limite}
                </p>
              </div>

              {/* Plano */}
              <div>
                <p className="text-xs text-gray-500">Plano</p>
                <p className="text-sm font-medium">{status.plano_nome}</p>
              </div>
            </div>

            {/* Scrapers */}
            {status.scrapers.length > 0 && (
              <div className="mt-4 pt-4 border-t border-gray-100">
                <p className="text-xs font-medium text-gray-500 mb-2">Scrapers</p>
                <div className="flex gap-3">
                  {status.scrapers.map((s) => (
                    <span
                      key={s.marketplace}
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium ${
                        s.status === 'ativo'
                          ? 'bg-green-50 text-green-700'
                          : s.status === 'lento'
                            ? 'bg-yellow-50 text-yellow-700'
                            : 'bg-red-50 text-red-700'
                      }`}
                    >
                      <span
                        className={`w-1.5 h-1.5 rounded-full ${
                          s.status === 'ativo' ? 'bg-green-500' : s.status === 'lento' ? 'bg-yellow-500' : 'bg-red-500'
                        }`}
                      />
                      {s.marketplace.toUpperCase()} — {s.ofertas_capturadas} ofertas
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
    </div>
  )
}
