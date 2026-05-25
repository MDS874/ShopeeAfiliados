/**
 * Página de Monitoramento — Selecione os grupos que deseja monitorar
 * e veja um feed mesclado das mensagens com produtos/links.
 * Permite copiar o texto de cada produto para compartilhar em outros grupos.
 */
import { useEffect, useState, useCallback } from 'react'
import {
  Radio,
  MessageSquare,
  RefreshCw,
  Copy,
  Check,
  ExternalLink,
  Loader2,
  AlertCircle,
  Search,
  Users,
  Clock,
  Eye,
  CheckSquare,
  Square,
  Tag,
  Activity,
  Database,
  ShoppingBag,
  Store,
  Package,
  X,
} from 'lucide-react'
import toast from 'react-hot-toast'
import {
  monitoramentoServico,
  type GrupoMonitoramento,
  type MensagemMonitoramento,
  type MensagemCapturada,
  type MarketplaceCaptura,
  type GrupoMonitoradoStats,
  type VisibilidadeCaptura,
} from '../servicos/monitoramento'
import { useAuthStore } from '../contextos/authStore'

// ── Helpers ────────────────────────────────────────────────────────────────

function formatarTimestamp(ts: number): string {
  if (!ts) return ''
  const d = new Date(ts * 1000)
  const agora = Date.now()
  const diff = agora - d.getTime()
  const min = Math.floor(diff / 60000)
  if (min < 1) return 'agora'
  if (min < 60) return `${min}min atrás`
  const h = Math.floor(min / 60)
  if (h < 24) return `${h}h atrás`
  return d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
}

function formatarUltimaAtividade(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  const agora = Date.now()
  const diff = agora - d.getTime()
  const h = Math.floor(diff / 3600000)
  if (h < 1) return 'há menos de 1h'
  if (h < 24) return `há ${h}h`
  const dias = Math.floor(h / 24)
  return `há ${dias}d`
}

// ── Subcomponentes ─────────────────────────────────────────────────────────

function CardMensagem({ msg }: { msg: MensagemMonitoramento }) {
  const [copiado, setCopiado] = useState(false)

  async function copiar() {
    try {
      await navigator.clipboard.writeText(msg.texto)
      setCopiado(true)
      toast.success('Texto copiado!')
      setTimeout(() => setCopiado(false), 2000)
    } catch {
      toast.error('Não foi possível copiar')
    }
  }

  return (
    <div className="bg-white border border-gray-200 rounded-lg p-3 space-y-2 hover:border-brand-300 transition-colors">
      {/* Badge do grupo + remetente + tempo */}
      <div className="flex items-start justify-between gap-2">
        <div className="flex flex-col gap-0.5 min-w-0">
          <span className="text-[10px] font-semibold text-brand-600 bg-brand-50 px-1.5 py-0.5 rounded truncate max-w-full">
            {msg.group_nome}
          </span>
          <span className="text-xs font-medium text-gray-700 truncate">
            {msg.remetente}
            {msg.de_mim && (
              <span className="ml-1 text-[10px] font-normal text-gray-400">(você)</span>
            )}
          </span>
        </div>
        <span className="text-[10px] text-gray-400 flex items-center gap-1 shrink-0 mt-0.5">
          <Clock className="w-3 h-3" />
          {formatarTimestamp(msg.timestamp)}
        </span>
      </div>

      {/* Imagem thumbnail */}
      {msg.thumbnail && (
        <img
          src={`data:image/jpeg;base64,${msg.thumbnail}`}
          alt="Produto"
          className="w-full max-h-48 object-contain rounded border border-gray-100"
        />
      )}

      {/* Texto da mensagem */}
      <p className="text-xs text-gray-700 whitespace-pre-wrap line-clamp-6 leading-relaxed">
        {msg.texto}
      </p>

      {/* Ações */}
      <div className="flex items-center gap-2 pt-1">
        <button
          onClick={copiar}
          className="flex items-center gap-1.5 px-2.5 py-1.5 text-xs bg-brand-50 text-brand-700 hover:bg-brand-100 rounded-md transition-colors font-medium"
        >
          {copiado ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
          {copiado ? 'Copiado!' : 'Copiar texto'}
        </button>
        <a
          href={msg.link}
          target="_blank"
          rel="noopener noreferrer"
          className="flex items-center gap-1.5 px-2.5 py-1.5 text-xs bg-gray-50 text-gray-600 hover:bg-gray-100 rounded-md transition-colors"
        >
          <ExternalLink className="w-3.5 h-3.5" />
          Ver produto
        </a>
      </div>
    </div>
  )
}

// ── Helpers de marketplace ─────────────────────────────────────────────────

const MARKETPLACE_LABEL: Record<MarketplaceCaptura, string> = {
  shopee: 'Shopee',
  ml: 'Mercado Livre',
  amazon: 'Amazon',
  outro: 'Outro',
}

const MARKETPLACE_COLORS: Record<MarketplaceCaptura, string> = {
  shopee: 'bg-orange-100 text-orange-700 border-orange-200',
  ml: 'bg-yellow-100 text-yellow-700 border-yellow-200',
  amazon: 'bg-blue-100 text-blue-700 border-blue-200',
  outro: 'bg-gray-100 text-gray-600 border-gray-200',
}

const MARKETPLACE_ICONS: Record<MarketplaceCaptura, React.ReactNode> = {
  shopee: <ShoppingBag className="w-3 h-3" />,
  ml: <Store className="w-3 h-3" />,
  amazon: <Package className="w-3 h-3" />,
  outro: <Tag className="w-3 h-3" />,
}

const VISIBILIDADE_LABEL: Record<VisibilidadeCaptura, string> = {
  global: 'Global',
  ruby: 'Ruby',
  diamante: 'Diamante',
}

const VISIBILIDADE_COLORS: Record<VisibilidadeCaptura, string> = {
  global: 'bg-green-100 text-green-700',
  ruby: 'bg-red-100 text-red-700',
  diamante: 'bg-purple-100 text-purple-700',
}

// ── CardCaptura ────────────────────────────────────────────────────────────

function CardCaptura({ cap }: { cap: MensagemCapturada }) {
  const [copiado, setCopiado] = useState(false)

  async function copiar() {
    try {
      await navigator.clipboard.writeText(cap.texto)
      setCopiado(true)
      toast.success('Texto copiado!')
      setTimeout(() => setCopiado(false), 2000)
    } catch {
      toast.error('Não foi possível copiar')
    }
  }

  return (
    <div className="bg-white border border-gray-200 rounded-lg p-3 space-y-2 hover:border-brand-300 transition-colors">
      {/* Cabeçalho: marketplace + grupo + timestamp */}
      <div className="flex items-start justify-between gap-2">
        <div className="flex flex-col gap-1 min-w-0">
          <div className="flex items-center gap-1.5 flex-wrap">
            <span
              className={`flex items-center gap-1 text-[10px] font-semibold px-1.5 py-0.5 rounded border ${MARKETPLACE_COLORS[cap.marketplace]}`}
            >
              {MARKETPLACE_ICONS[cap.marketplace]}
              {MARKETPLACE_LABEL[cap.marketplace]}
            </span>
            <span className="text-[10px] font-semibold text-brand-600 bg-brand-50 px-1.5 py-0.5 rounded truncate max-w-[160px]">
              {cap.grupo_nome}
            </span>
            {cap.visibilidade && (
              <span className={`text-[9px] font-semibold px-1.5 py-0.5 rounded ${VISIBILIDADE_COLORS[cap.visibilidade]}`}>
                {VISIBILIDADE_LABEL[cap.visibilidade]}
              </span>
            )}
          </div>
          {cap.produto_id && (
            <span className="text-[10px] text-gray-400 font-mono truncate">
              ID: {cap.produto_id}
            </span>
          )}
        </div>
        <span className="text-[10px] text-gray-400 flex items-center gap-1 shrink-0 mt-0.5">
          <Clock className="w-3 h-3" />
          {formatarTimestamp(cap.timestamp_msg)}
        </span>
      </div>

      {/* Thumbnail */}
      {cap.thumbnail && (
        <img
          src={`data:image/jpeg;base64,${cap.thumbnail}`}
          alt="Produto"
          className="w-full max-h-48 object-contain rounded border border-gray-100"
        />
      )}

      {/* Texto */}
      <p className="text-xs text-gray-700 whitespace-pre-wrap line-clamp-5 leading-relaxed">
        {cap.texto}
      </p>

      {/* Ações */}
      <div className="flex items-center gap-2 pt-1">
        <button
          onClick={copiar}
          className="flex items-center gap-1.5 px-2.5 py-1.5 text-xs bg-brand-50 text-brand-700 hover:bg-brand-100 rounded-md transition-colors font-medium"
        >
          {copiado ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
          {copiado ? 'Copiado!' : 'Copiar texto'}
        </button>
        <a
          href={cap.link}
          target="_blank"
          rel="noopener noreferrer"
          className="flex items-center gap-1.5 px-2.5 py-1.5 text-xs bg-gray-50 text-gray-600 hover:bg-gray-100 rounded-md transition-colors"
        >
          <ExternalLink className="w-3.5 h-3.5" />
          Ver produto
        </a>
      </div>
    </div>
  )
}

// ── Página principal ───────────────────────────────────────────────────────

type Etapa = 'selecao' | 'feed'
type Aba = 'selecao' | 'capturas'

export default function PaginaMonitoramento() {
  const usuario = useAuthStore((s) => s.usuario)
  const nivelMonitoramento = usuario?.perfil_admin ? 3 : (usuario?.plano?.nivel_monitoramento ?? 1)
  const podeAdicionarGrupos = usuario?.perfil_admin || nivelMonitoramento >= 2

  const [aba, setAba] = useState<Aba>('selecao')
  const [etapa, setEtapa] = useState<Etapa>('selecao')
  const [grupos, setGrupos] = useState<GrupoMonitoramento[]>([])
  const [filtro, setFiltro] = useState('')
  const [selecionados, setSelecionados] = useState<Set<string>>(new Set())
  const [mensagens, setMensagens] = useState<MensagemMonitoramento[]>([])
  const [carregandoGrupos, setCarregandoGrupos] = useState(false)
  const [carregandoFeed, setCarregandoFeed] = useState(false)
  const [erroGrupos, setErroGrupos] = useState<string | null>(null)
  const [erroFeed, setErroFeed] = useState<string | null>(null)

  // ── Captura automática ────────────────────────────────────────────────
  const [gruposMonitorados, setGruposMonitorados] = useState<Set<string>>(new Set())
  const [gruposStats, setGruposStats] = useState<GrupoMonitoradoStats[]>([])
  const [capturas, setCapturas] = useState<MensagemCapturada[]>([])
  const [filtroMarket, setFiltroMarket] = useState<MarketplaceCaptura | 'todos'>('todos')
  const [carregandoCapturas, setCarregandoCapturas] = useState(false)
  const [salvandoGrupos, setSalvandoGrupos] = useState(false)
  const [desvinculando, setDesvinculando] = useState<string | null>(null)

  // ── Carrega lista de grupos ───────────────────────────────────────────

  const carregarGrupos = useCallback(async () => {
    setCarregandoGrupos(true)
    setErroGrupos(null)
    try {
      const resp = await monitoramentoServico.listarGrupos()
      setGrupos(resp.dados ?? [])
    } catch (e: any) {
      const msg = e?.response?.data?.detail ?? 'Erro ao carregar grupos'
      setErroGrupos(msg)
      toast.error(msg)
    } finally {
      setCarregandoGrupos(false)
    }
  }, [])

  useEffect(() => { carregarGrupos() }, [carregarGrupos])

  // ── Carrega grupos monitorados do banco ───────────────────────────────

  const carregarGruposMonitorados = useCallback(async () => {
    try {
      const resp = await monitoramentoServico.statsGruposMonitorados()
      const statsData = resp.dados ?? []
      setGruposStats(statsData)
      const jids = new Set(statsData.map((g) => g.jid))
      setGruposMonitorados(jids)
      // Pré-seleciona os grupos já monitorados para que o usuário veja o estado atual
      // e não desfaça monitoramentos existentes ao adicionar um novo grupo
      setSelecionados(jids)
    } catch {
      // silencia — não é crítico
    }
  }, [])

  useEffect(() => { carregarGruposMonitorados() }, [carregarGruposMonitorados])

  // ── Desvincula um grupo individual ────────────────────────────────────

  async function desvincularGrupo(jid: string) {
    setDesvinculando(jid)
    try {
      await monitoramentoServico.desativarMonitoramento([jid])
      toast.success('Grupo desvinculado')
      carregarGruposMonitorados()
    } catch (e: any) {
      toast.error(e?.response?.data?.detail ?? 'Erro ao desvincular grupo')
    } finally {
      setDesvinculando(null)
    }
  }

  // ── Ativa monitoramento automático ────────────────────────────────────

  async function ativarMonitoramento() {
    if (selecionados.size === 0) {
      toast.error('Selecione ao menos um grupo')
      return
    }
    setSalvandoGrupos(true)
    try {
      const payload = Array.from(selecionados).map((jid) => ({
        jid,
        nome: grupos.find((g) => g.id === jid)?.nome ?? jid,
      }))
      await monitoramentoServico.salvarGruposMonitorados(payload)
      toast.success(`Monitoramento automático ativado para ${payload.length} grupo${payload.length !== 1 ? 's' : ''}`)
      carregarGruposMonitorados()
    } catch (e: any) {
      const msg = e?.response?.data?.detail ?? 'Erro ao salvar grupos'
      toast.error(msg)
    } finally {
      setSalvandoGrupos(false)
    }
  }

  // ── Carrega capturas ──────────────────────────────────────────────────

  const carregarCapturas = useCallback(async (marketplace?: MarketplaceCaptura | 'todos') => {
    setCarregandoCapturas(true)
    try {
      const market = marketplace && marketplace !== 'todos' ? marketplace : undefined
      const resp = await monitoramentoServico.listarCapturas({ marketplace: market, limite: 100 })
      setCapturas(resp.dados ?? [])
    } catch (e: any) {
      const msg = e?.response?.data?.detail ?? 'Erro ao carregar capturas'
      toast.error(msg)
    } finally {
      setCarregandoCapturas(false)
    }
  }, [])

  // ── Seleção de grupos ─────────────────────────────────────────────────

  function toggleGrupo(id: string) {
    setSelecionados((prev) => {
      const next = new Set(prev)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })
  }

  function selecionarTodos() {
    setSelecionados(new Set(gruposFiltrados.map((g) => g.id)))
  }

  function desmarcarTodos() {
    setSelecionados(new Set())
  }

  // ── Carrega feed dos grupos selecionados ──────────────────────────────

  const carregarFeed = useCallback(async () => {
    if (selecionados.size === 0) {
      toast.error('Selecione ao menos um grupo')
      return
    }
    setCarregandoFeed(true)
    setErroFeed(null)
    setMensagens([])
    setEtapa('feed')
    try {
      const resp = await monitoramentoServico.listarMensagensSelecionados(
        Array.from(selecionados), 20
      )
      setMensagens(resp.dados ?? [])
    } catch (e: any) {
      const msg = e?.response?.data?.detail ?? 'Erro ao carregar mensagens'
      setErroFeed(msg)
      toast.error(msg)
    } finally {
      setCarregandoFeed(false)
    }
  }, [selecionados])

  // ── Filtragem ─────────────────────────────────────────────────────────

  const gruposFiltrados = grupos.filter((g) =>
    g.nome.toLowerCase().includes(filtro.toLowerCase())
  )

  // ── Render: etapa de seleção / capturas (nova navegação por abas) ─────

  if (etapa === 'selecao') {
    return (
      <div className="flex flex-col h-full">
        {/* Cabeçalho */}
        <div className="px-6 py-4 bg-white border-b border-gray-200 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Radio className="w-5 h-5 text-brand-600" />
            <div>
              <h1 className="text-lg font-bold text-gray-900">Monitoramento</h1>
              <p className="text-xs text-gray-500">
                Selecione grupos para ver mensagens ao vivo ou ativar monitoramento automático
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={carregarGrupos}
              disabled={carregandoGrupos}
              className="p-1.5 text-gray-500 hover:text-brand-600 hover:bg-gray-100 rounded-md transition-colors"
              title="Atualizar grupos"
            >
              <RefreshCw className={`w-4 h-4 ${carregandoGrupos ? 'animate-spin' : ''}`} />
            </button>
            <button
              onClick={ativarMonitoramento}
              disabled={selecionados.size === 0 || salvandoGrupos || !podeAdicionarGrupos}
              className="flex items-center gap-2 px-4 py-2 text-sm bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors font-medium"
              title={
                !podeAdicionarGrupos
                  ? 'Plano Ouro: somente monitoramento global disponível. Faça upgrade para Ruby ou Diamante.'
                  : 'Ativa monitoramento automático a cada 2min. Os grupos marcados serão monitorados; os desmarcados serão desativados.'
              }
            >
              {salvandoGrupos ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Activity className="w-4 h-4" />
              )}
              Salvar monitoramento
              {selecionados.size > 0 && (
                <span className="bg-white/20 px-1.5 py-0.5 rounded text-xs">
                  {selecionados.size}
                </span>
              )}
            </button>
            <button
              onClick={carregarFeed}
              disabled={selecionados.size === 0 || carregandoGrupos}
              className="flex items-center gap-2 px-4 py-2 text-sm bg-brand-600 text-white rounded-lg hover:bg-brand-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors font-medium"
            >
              <Eye className="w-4 h-4" />
              Ver mensagens
              {selecionados.size > 0 && (
                <span className="bg-white/20 px-1.5 py-0.5 rounded text-xs">
                  {selecionados.size}
                </span>
              )}
            </button>
          </div>
        </div>

        {/* Abas: Seleção | Capturas */}
        <div className="flex border-b border-gray-200 bg-white px-6">
          <button
            onClick={() => setAba('selecao')}
            className={`flex items-center gap-1.5 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
              aba === 'selecao'
                ? 'border-brand-600 text-brand-600'
                : 'border-transparent text-gray-500 hover:text-gray-700'
            }`}
          >
            <Users className="w-4 h-4" />
            Selecionar grupos
            {gruposMonitorados.size > 0 && (
              <span className="ml-1 text-[10px] bg-green-100 text-green-700 px-1.5 py-0.5 rounded-full font-semibold">
                {gruposMonitorados.size} ativos
              </span>
            )}
          </button>
          <button
            onClick={() => { setAba('capturas'); carregarCapturas(filtroMarket) }}
            className={`flex items-center gap-1.5 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
              aba === 'capturas'
                ? 'border-brand-600 text-brand-600'
                : 'border-transparent text-gray-500 hover:text-gray-700'
            }`}
          >
            <Database className="w-4 h-4" />
            Capturas automáticas
            {capturas.length > 0 && (
              <span className="ml-1 text-[10px] bg-brand-100 text-brand-700 px-1.5 py-0.5 rounded-full font-semibold">
                {capturas.length}
              </span>
            )}
          </button>
        </div>

        {/* Conteúdo da aba */}
        {aba === 'selecao' ? (
          <>
            {/* Banner para usuários de nível 1 (Ouro) */}
            {!podeAdicionarGrupos && (
              <div className="flex items-center gap-2 bg-yellow-50 border-b border-yellow-200 px-6 py-2">
                <Tag className="w-4 h-4 text-yellow-600 shrink-0" />
                <p className="text-xs text-yellow-800">
                  <strong>Plano Ouro:</strong> Você visualiza capturas globais da plataforma.
                  Para adicionar seus próprios grupos, faça upgrade para o plano <strong>Ruby</strong> ou <strong>Diamante</strong>.
                </p>
              </div>
            )}
            {/* Toolbar de seleção + busca */}
            <div className="px-6 py-3 bg-gray-50 border-b border-gray-200 flex items-center gap-3">
              <div className="relative flex-1 max-w-xs">
                <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-gray-400" />
                <input
                  type="text"
                  placeholder="Filtrar grupos..."
                  value={filtro}
                  onChange={(e) => setFiltro(e.target.value)}
                  className="w-full pl-8 pr-3 py-1.5 text-xs border border-gray-200 rounded-md focus:outline-none focus:ring-1 focus:ring-brand-400 bg-white"
                />
              </div>
              <button
                onClick={selecionarTodos}
                disabled={gruposFiltrados.length === 0}
                className="flex items-center gap-1.5 text-xs text-brand-600 hover:underline disabled:opacity-40"
              >
                <CheckSquare className="w-3.5 h-3.5" />
                Selecionar todos
              </button>
              {selecionados.size > 0 && (
                <button
                  onClick={desmarcarTodos}
                  className="flex items-center gap-1.5 text-xs text-gray-500 hover:underline"
                >
                  <Square className="w-3.5 h-3.5" />
                  Desmarcar todos
                </button>
              )}
              <span className="ml-auto text-xs text-gray-400">
                {selecionados.size} selecionado{selecionados.size !== 1 ? 's' : ''} de {grupos.length}
              </span>
            </div>

            {/* ── Grupos ativos ── */}
            {gruposStats.length > 0 && (
              <div className="px-6 pt-4 pb-2">
                <h2 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3 flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-green-500 inline-block" />
                  Grupos ativos ({gruposStats.length})
                </h2>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-2 mb-2">
                  {gruposStats.map((g) => (
                    <div
                      key={g.jid}
                      className="bg-white border border-green-200 rounded-lg p-3 flex flex-col gap-2"
                    >
                      <div className="flex items-start justify-between gap-1 min-w-0">
                        <p className="text-xs font-medium text-gray-800 leading-snug line-clamp-2 flex-1">
                          {g.nome}
                        </p>
                        <button
                          onClick={() => desvincularGrupo(g.jid)}
                          disabled={desvinculando === g.jid}
                          className="flex-shrink-0 p-1 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded transition-colors"
                          title="Desvincular grupo"
                        >
                          {desvinculando === g.jid
                            ? <Loader2 className="w-3.5 h-3.5 animate-spin" />
                            : <X className="w-3.5 h-3.5" />
                          }
                        </button>
                      </div>
                      <div className="grid grid-cols-3 gap-1 text-center">
                        <div className="bg-gray-50 rounded px-1 py-1">
                          <p className="text-[11px] font-bold text-gray-700">{g.capturas.toLocaleString('pt-BR')}</p>
                          <p className="text-[9px] text-gray-400 leading-tight">capturas</p>
                        </div>
                        <div className="bg-blue-50 rounded px-1 py-1">
                          <p className="text-[11px] font-bold text-blue-700">{g.processados.toLocaleString('pt-BR')}</p>
                          <p className="text-[9px] text-blue-400 leading-tight">analisadas</p>
                        </div>
                        <div className="bg-green-50 rounded px-1 py-1">
                          <p className="text-[11px] font-bold text-green-700">{g.enviados.toLocaleString('pt-BR')}</p>
                          <p className="text-[9px] text-green-500 leading-tight">enviadas</p>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
                <div className="border-b border-gray-200 mb-1" />
              </div>
            )}

            {/* Grade de grupos */}
            <div className="flex-1 overflow-y-auto p-6 pt-3">
              {carregandoGrupos && (
                <div className="flex items-center justify-center py-20">
                  <Loader2 className="w-6 h-6 animate-spin text-brand-500" />
                </div>
              )}

              {erroGrupos && !carregandoGrupos && (
                <div className="flex flex-col items-center gap-2 py-16 text-center">
                  <AlertCircle className="w-6 h-6 text-red-400" />
                  <p className="text-sm text-red-600">{erroGrupos}</p>
                  <button onClick={carregarGrupos} className="text-xs text-brand-600 underline">
                    Tentar novamente
                  </button>
                </div>
              )}

              {!carregandoGrupos && !erroGrupos && gruposFiltrados.length === 0 && (
                <div className="flex flex-col items-center gap-2 py-16 text-center">
                  <Users className="w-8 h-8 text-gray-300" />
                  <p className="text-sm text-gray-500">
                    {grupos.length === 0
                      ? 'Nenhum grupo encontrado no Evolution DB'
                      : 'Nenhum grupo corresponde ao filtro'}
                  </p>
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
                {gruposFiltrados.map((grupo) => {
                  const marcado = selecionados.has(grupo.id)
                  const monitorandoDB = gruposMonitorados.has(grupo.id)
                  return (
                    <button
                      key={grupo.id}
                      onClick={() => toggleGrupo(grupo.id)}
                      className={`text-left p-3 rounded-lg border-2 transition-all ${
                        marcado
                          ? 'border-brand-500 bg-brand-50'
                          : 'border-gray-200 bg-white hover:border-gray-300 hover:bg-gray-50'
                      }`}
                    >
                      <div className="flex items-start gap-2">
                        <div
                          className={`mt-0.5 flex-shrink-0 w-4 h-4 rounded border-2 flex items-center justify-center transition-colors ${
                            marcado
                              ? 'border-brand-500 bg-brand-500'
                              : 'border-gray-300 bg-white'
                          }`}
                        >
                          {marcado && <Check className="w-2.5 h-2.5 text-white" />}
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="flex items-start justify-between gap-1">
                            <p
                              className={`text-xs font-medium leading-snug ${
                                marcado ? 'text-brand-700' : 'text-gray-800'
                              } line-clamp-2`}
                            >
                              {grupo.nome}
                            </p>
                            {monitorandoDB && (
                              <span className="flex-shrink-0 flex items-center gap-0.5 text-[9px] font-semibold text-green-600 bg-green-50 px-1 py-0.5 rounded">
                                <span className="w-1.5 h-1.5 rounded-full bg-green-500 inline-block" />
                                Auto
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-2 mt-1">
                            {grupo.mensagens_nao_lidas > 0 && (
                              <span className="flex items-center gap-1 text-[10px] text-brand-600">
                                <Tag className="w-2.5 h-2.5" />
                                {grupo.mensagens_nao_lidas} nao lidas
                              </span>
                            )}
                            {grupo.ultima_atividade && (
                              <span className="text-[10px] text-gray-400">
                                {formatarUltimaAtividade(grupo.ultima_atividade)}
                              </span>
                            )}
                          </div>
                        </div>
                      </div>
                    </button>
                  )
                })}
              </div>
            </div>
          </>
        ) : (
          /* ── Aba Capturas ── */
          <>
            {/* Filtro por marketplace */}
            <div className="px-6 py-3 bg-gray-50 border-b border-gray-200 flex items-center gap-2 flex-wrap">
              {(['todos', 'shopee', 'ml', 'amazon', 'outro'] as const).map((m) => (
                <button
                  key={m}
                  onClick={() => {
                    setFiltroMarket(m)
                    carregarCapturas(m)
                  }}
                  className={`px-3 py-1 text-xs rounded-full border font-medium transition-colors ${
                    filtroMarket === m
                      ? 'bg-brand-600 text-white border-brand-600'
                      : 'bg-white text-gray-600 border-gray-200 hover:border-brand-300'
                  }`}
                >
                  {m === 'todos' ? 'Todos' : MARKETPLACE_LABEL[m]}
                </button>
              ))}
              <button
                onClick={() => carregarCapturas(filtroMarket)}
                disabled={carregandoCapturas}
                className="ml-auto flex items-center gap-1.5 text-xs text-brand-600 hover:underline disabled:opacity-40"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${carregandoCapturas ? 'animate-spin' : ''}`} />
                Atualizar
              </button>
            </div>

            {/* Lista de capturas */}
            <div className="flex-1 overflow-y-auto p-4">
              {carregandoCapturas && (
                <div className="flex flex-col items-center justify-center py-20 gap-3">
                  <Loader2 className="w-8 h-8 animate-spin text-brand-500" />
                  <p className="text-sm text-gray-500">Carregando capturas…</p>
                </div>
              )}

              {!carregandoCapturas && capturas.length === 0 && (
                <div className="flex flex-col items-center gap-2 py-20 text-center">
                  <Database className="w-10 h-10 text-gray-300" />
                  <p className="text-sm font-medium text-gray-500">Nenhuma captura encontrada</p>
                  <p className="text-xs text-gray-400">
                    Ative o monitoramento automático na aba "Selecionar grupos" e aguarde alguns minutos
                  </p>
                </div>
              )}

              {!carregandoCapturas && capturas.length > 0 && (
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
                  {capturas.map((cap) => (
                    <CardCaptura key={cap.id} cap={cap} />
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    )
  }

  // ── Render: etapa de feed ─────────────────────────────────────────────

  const gruposSelecionados = grupos.filter((g) => selecionados.has(g.id))

  return (
    <div className="flex flex-col h-full">
      {/* Cabeçalho do feed */}
      <div className="px-6 py-3 bg-white border-b border-gray-200 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <button
            onClick={() => setEtapa('selecao')}
            className="text-xs text-brand-600 hover:underline flex items-center gap-1"
          >
            ← Alterar seleção
          </button>
          <span className="text-gray-300">|</span>
          <div className="flex flex-wrap gap-1">
            {gruposSelecionados.slice(0, 5).map((g) => (
              <span
                key={g.id}
                className="text-[10px] px-1.5 py-0.5 bg-brand-50 text-brand-700 rounded font-medium"
              >
                {g.nome}
              </span>
            ))}
            {gruposSelecionados.length > 5 && (
              <span className="text-[10px] px-1.5 py-0.5 bg-gray-100 text-gray-500 rounded">
                +{gruposSelecionados.length - 5} grupos
              </span>
            )}
          </div>
        </div>
        <button
          onClick={carregarFeed}
          disabled={carregandoFeed}
          className="flex items-center gap-1.5 px-3 py-1.5 text-xs text-brand-600 hover:bg-brand-50 rounded-md transition-colors"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${carregandoFeed ? 'animate-spin' : ''}`} />
          Atualizar
        </button>
      </div>

      {/* Feed de mensagens */}
      <div className="flex-1 overflow-y-auto p-4">
        {carregandoFeed && (
          <div className="flex flex-col items-center justify-center py-20 gap-3">
            <Loader2 className="w-8 h-8 animate-spin text-brand-500" />
            <p className="text-sm text-gray-500">Carregando mensagens de {selecionados.size} grupo{selecionados.size !== 1 ? 's' : ''}…</p>
          </div>
        )}

        {erroFeed && !carregandoFeed && (
          <div className="flex flex-col items-center gap-2 py-16 text-center">
            <AlertCircle className="w-6 h-6 text-red-400" />
            <p className="text-sm text-red-600">{erroFeed}</p>
          </div>
        )}

        {!carregandoFeed && !erroFeed && mensagens.length === 0 && (
          <div className="flex flex-col items-center gap-2 py-20 text-center">
            <MessageSquare className="w-10 h-10 text-gray-300" />
            <p className="text-sm font-medium text-gray-500">Nenhuma mensagem com produto</p>
            <p className="text-xs text-gray-400">
              Aparecem aqui mensagens com links (meli.la, shopee, amazon, etc.)
            </p>
          </div>
        )}

        {!carregandoFeed && mensagens.length > 0 && (
          <div className="max-w-3xl mx-auto space-y-3">
            {mensagens.map((msg) => (
              <CardMensagem key={msg.id} msg={msg} />
            ))}
            <p className="text-center text-[10px] text-gray-400 py-2">
              {mensagens.length} mensagem{mensagens.length !== 1 ? 's' : ''} com produto • 20 mais recentes por grupo
            </p>
          </div>
        )}
      </div>
    </div>
  )
}
