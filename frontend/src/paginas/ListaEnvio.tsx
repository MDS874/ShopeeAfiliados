/**
 * Página de Lista de Envio — Operações
 * Exibe todos os envios (SendQueue) do usuário, com filtros por status, campanha,
 * busca por produto e período. Permite visualizar a mensagem completa enviada.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  CalendarDays,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Copy,
  ExternalLink,
  ListChecks,
  Loader2,
  MessageSquare,
  Package,
  Percent,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  Tag,
  Users,
  X,
  Zap,
} from 'lucide-react'
import toast from 'react-hot-toast'
import { publicacoesServico, type Envio, type FiltrosCampanha } from '../servicos/publicacoes'

// ── Helpers ────────────────────────────────────────────────────────────────────

type StatusEnvio = Envio['status']

const STATUS_LABEL: Record<StatusEnvio, string> = {
  pending: 'Aguardando',
  generating: 'Gerando',
  ready: 'Pronto',
  sending: 'Enviando',
  sent: 'Enviado',
  failed: 'Falhou',
}

const STATUS_COR: Record<StatusEnvio, string> = {
  pending: 'bg-yellow-100 text-yellow-800',
  generating: 'bg-blue-100 text-blue-800',
  ready: 'bg-indigo-100 text-indigo-800',
  sending: 'bg-purple-100 text-purple-800',
  sent: 'bg-green-100 text-green-800',
  failed: 'bg-red-100 text-red-800',
}

const STATUS_ICONE: Record<StatusEnvio, React.ElementType> = {
  pending: Clock,
  generating: Zap,
  ready: CheckCircle2,
  sending: Send,
  sent: CheckCircle2,
  failed: AlertCircle,
}

function formatarData(iso: string | null): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function formatarPreco(valor: number): string {
  return valor.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })
}

// ── Abas de status ─────────────────────────────────────────────────────────────

type AbaStatus = 'todos' | 'enviados' | 'aguardando' | 'falhou'

const ABAS: { id: AbaStatus; label: string; statuses: StatusEnvio[] | null }[] = [
  { id: 'todos', label: 'Todos', statuses: null },
  { id: 'enviados', label: 'Enviados', statuses: ['sent'] },
  { id: 'aguardando', label: 'Aguardando', statuses: ['pending', 'generating', 'ready', 'sending'] },
  { id: 'falhou', label: 'Falhou', statuses: ['failed'] },
]

// ── Modal Ver Oferta ──────────────────────────────────────────────────────────

function ModalOferta({
  envio,
  onFechar,
}: {
  envio: Envio
  onFechar: () => void
}) {
  const [copiado, setCopiado] = useState(false)
  const [aba, setAba] = useState<'produto' | 'mensagem'>(
    envio.tipo === 'produto' ? 'produto' : 'mensagem'
  )

  async function copiar() {
    if (!envio.generated_message) return
    try {
      await navigator.clipboard.writeText(envio.generated_message)
      setCopiado(true)
      toast.success('Mensagem copiada!')
      setTimeout(() => setCopiado(false), 2000)
    } catch {
      toast.error('Não foi possível copiar')
    }
  }

  const p = envio.produto
  const comissaoRS = p?.valor_comissao
    ? p.valor_comissao
    : p?.percentual_comissao && p.preco_com_desconto
      ? (p.preco_com_desconto * p.percentual_comissao) / 100
      : null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      onClick={onFechar}
    >
      <div
        className="bg-white rounded-xl shadow-xl w-full max-w-xl flex flex-col max-h-[90vh]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Cabeçalho */}
        <div className="flex items-start justify-between gap-3 px-5 pt-5 pb-3">
          <div className="flex gap-3 items-start">
            {/* Miniatura */}
            {p?.url_imagem ? (
              <img
                src={p.url_imagem}
                alt={p.nome}
                className="w-14 h-14 rounded-lg object-cover border border-gray-200 shrink-0"
              />
            ) : (
              <div className="w-14 h-14 rounded-lg bg-gray-100 flex items-center justify-center border border-gray-200 shrink-0">
                <Package className="w-6 h-6 text-gray-300" />
              </div>
            )}
            <div className="min-w-0">
              <h2 className="text-sm font-semibold text-gray-900 leading-snug line-clamp-2">
                {p?.nome ?? (envio.cupom?.texto_original?.slice(0, 80) ?? 'Cupom Shopee')}
              </h2>
              {envio.campanha && (
                <p className="text-xs text-gray-400 mt-0.5 flex items-center gap-1">
                  <Send className="w-3 h-3" />
                  {envio.campanha.nome}
                </p>
              )}
            </div>
          </div>
          <button
            onClick={onFechar}
            className="text-gray-400 hover:text-gray-600 transition-colors shrink-0"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Abas */}
        {envio.tipo === 'produto' && (
          <div className="flex border-b border-gray-200 px-5">
            <button
              onClick={() => setAba('produto')}
              className={`px-3 py-2 text-xs font-medium border-b-2 transition-colors ${
                aba === 'produto'
                  ? 'border-brand-600 text-brand-700'
                  : 'border-transparent text-gray-500 hover:text-gray-700'
              }`}
            >
              Detalhes do produto
            </button>
            <button
              onClick={() => setAba('mensagem')}
              className={`px-3 py-2 text-xs font-medium border-b-2 transition-colors ${
                aba === 'mensagem'
                  ? 'border-brand-600 text-brand-700'
                  : 'border-transparent text-gray-500 hover:text-gray-700'
              }`}
            >
              Mensagem
            </button>
          </div>
        )}

        {/* Conteúdo scrollável */}
        <div className="overflow-y-auto flex-1 px-5 py-4 flex flex-col gap-4">

          {/* ── Aba Produto ── */}
          {aba === 'produto' && p && (
            <>
              {/* Preços */}
              <div>
                <p className="text-[11px] font-semibold text-gray-400 uppercase tracking-wide mb-2">Preço</p>
                <div className="grid grid-cols-2 gap-2">
                  <div className="bg-brand-50 rounded-lg p-3">
                    <p className="text-[10px] text-brand-500 font-medium">Com desconto</p>
                    <p className="text-lg font-bold text-brand-700">
                      {formatarPreco(p.preco_com_desconto)}
                    </p>
                  </div>
                  {p.preco_original != null && p.preco_original > p.preco_com_desconto && (
                    <div className="bg-gray-50 rounded-lg p-3">
                      <p className="text-[10px] text-gray-400 font-medium">Original</p>
                      <p className="text-lg font-bold text-gray-500 line-through">
                        {formatarPreco(p.preco_original)}
                      </p>
                    </div>
                  )}
                  {p.percentual_desconto != null && p.percentual_desconto > 0 && (
                    <div className="bg-red-50 rounded-lg p-3">
                      <p className="text-[10px] text-red-400 font-medium">Desconto</p>
                      <p className="text-lg font-bold text-red-600">-{p.percentual_desconto.toFixed(0)}%</p>
                    </div>
                  )}
                </div>
              </div>

              {/* Comissão */}
              {(p.percentual_comissao != null || comissaoRS != null) && (
                <div>
                  <p className="text-[11px] font-semibold text-gray-400 uppercase tracking-wide mb-2">Comissão</p>
                  <div className="grid grid-cols-2 gap-2">
                    {p.percentual_comissao != null && (
                      <div className="bg-green-50 rounded-lg p-3 flex items-center gap-2">
                        <Percent className="w-4 h-4 text-green-500 shrink-0" />
                        <div>
                          <p className="text-[10px] text-green-500 font-medium">Percentual</p>
                          <p className="text-base font-bold text-green-700">{p.percentual_comissao.toFixed(2)}%</p>
                        </div>
                      </div>
                    )}
                    {comissaoRS != null && (
                      <div className="bg-green-50 rounded-lg p-3 flex items-center gap-2">
                        <span className="text-green-500 font-bold text-sm shrink-0">R$</span>
                        <div>
                          <p className="text-[10px] text-green-500 font-medium">Valor estimado</p>
                          <p className="text-base font-bold text-green-700">{formatarPreco(comissaoRS)}</p>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* Datas */}
              <div>
                <p className="text-[11px] font-semibold text-gray-400 uppercase tracking-wide mb-2">Datas</p>
                <div className="flex flex-col gap-2 text-sm">
                  {p.buscado_em && (
                    <div className="flex items-center justify-between">
                      <span className="text-gray-500 flex items-center gap-1.5">
                        <CalendarDays className="w-3.5 h-3.5" />
                        Coletado em
                      </span>
                      <span className="text-gray-700 font-medium">{formatarData(p.buscado_em)}</span>
                    </div>
                  )}
                  {envio.criado_em && (
                    <div className="flex items-center justify-between">
                      <span className="text-gray-500 flex items-center gap-1.5">
                        <Clock className="w-3.5 h-3.5" />
                        Enfileirado em
                      </span>
                      <span className="text-gray-700 font-medium">{formatarData(envio.criado_em)}</span>
                    </div>
                  )}
                  {envio.scheduled_after && (
                    <div className="flex items-center justify-between">
                      <span className="text-gray-500 flex items-center gap-1.5">
                        <Clock className="w-3.5 h-3.5 text-yellow-500" />
                        Agendado para
                      </span>
                      <span className="text-yellow-700 font-medium">{formatarData(envio.scheduled_after)}</span>
                    </div>
                  )}
                  {envio.sent_at && (
                    <div className="flex items-center justify-between">
                      <span className="text-gray-500 flex items-center gap-1.5">
                        <CheckCircle2 className="w-3.5 h-3.5 text-green-500" />
                        Enviado em
                      </span>
                      <span className="text-green-700 font-medium">{formatarData(envio.sent_at)}</span>
                    </div>
                  )}
                </div>
              </div>

              {/* Alcance */}
              {envio.grupos_receberam > 0 && (
                <div>
                  <p className="text-[11px] font-semibold text-gray-400 uppercase tracking-wide mb-2">Alcance</p>
                  <div className="grid grid-cols-2 gap-2">
                    <div className="bg-gray-50 rounded-lg p-3 flex items-center gap-2">
                      <Send className="w-4 h-4 text-gray-400 shrink-0" />
                      <div>
                        <p className="text-[10px] text-gray-400 font-medium">Grupos</p>
                        <p className="text-base font-bold text-gray-700">{envio.grupos_receberam}</p>
                      </div>
                    </div>
                    {envio.membros_alcancados > 0 && (
                      <div className="bg-gray-50 rounded-lg p-3 flex items-center gap-2">
                        <Users className="w-4 h-4 text-gray-400 shrink-0" />
                        <div>
                          <p className="text-[10px] text-gray-400 font-medium">Membros</p>
                          <p className="text-base font-bold text-gray-700">~{envio.membros_alcancados}</p>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* Origem */}
              <div className="flex items-center justify-between text-xs text-gray-400">
                <span>Origem do envio</span>
                <span className={`px-2 py-0.5 rounded-full font-medium ${
                  envio.origin === 'manual'
                    ? 'bg-orange-100 text-orange-700'
                    : 'bg-blue-100 text-blue-600'
                }`}>
                  {envio.origin === 'manual' ? 'Manual' : 'Automático (IA)'}
                </span>
              </div>

              {/* Ações */}
              <div className="flex items-center gap-2 pt-1 border-t border-gray-100">
                {envio.affiliate_url && (
                  <a
                    href={envio.affiliate_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium rounded-lg bg-brand-600 text-white hover:bg-brand-700 transition-colors"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    Abrir oferta
                  </a>
                )}
                {envio.generated_message && (
                  <button
                    onClick={() => setAba('mensagem')}
                    className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium rounded-lg border border-gray-200 text-gray-600 hover:bg-gray-50 transition-colors"
                  >
                    <MessageSquare className="w-3.5 h-3.5" />
                    Ver mensagem
                  </button>
                )}
              </div>
            </>
          )}

          {/* ── Aba Mensagem ── */}
          {(aba === 'mensagem' || envio.tipo === 'cupom') && (
            <>
              {/* Para cupom, mostrar datas aqui */}
              {envio.tipo === 'cupom' && (
                <div className="flex flex-col gap-2 text-sm">
                  <div className="flex items-center justify-between">
                    <span className="text-gray-500 flex items-center gap-1.5">
                      <CalendarDays className="w-3.5 h-3.5" />
                      Enviado em
                    </span>
                    <span className="text-gray-700 font-medium">
                      {formatarData(envio.sent_at ?? envio.criado_em)}
                    </span>
                  </div>
                  {envio.grupos_receberam > 0 && (
                    <div className="flex items-center justify-between">
                      <span className="text-gray-500 flex items-center gap-1.5">
                        <Users className="w-3.5 h-3.5" />
                        Grupos
                      </span>
                      <span className="text-gray-700 font-medium">{envio.grupos_receberam}</span>
                    </div>
                  )}
                </div>
              )}

              {envio.generated_message ? (
                <>
                  <pre className="text-sm text-gray-800 whitespace-pre-wrap font-sans bg-gray-50 rounded-lg p-4 max-h-72 overflow-y-auto border border-gray-200">
                    {envio.generated_message}
                  </pre>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={copiar}
                      className="flex items-center gap-2 px-3 py-1.5 text-sm font-medium rounded-lg bg-brand-50 text-brand-700 hover:bg-brand-100 transition-colors"
                    >
                      <Copy className="w-4 h-4" />
                      {copiado ? 'Copiado!' : 'Copiar mensagem'}
                    </button>
                    {envio.affiliate_url && (
                      <a
                        href={envio.affiliate_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium rounded-lg border border-gray-200 text-gray-600 hover:bg-gray-50 transition-colors"
                      >
                        <ExternalLink className="w-3.5 h-3.5" />
                        Ver link
                      </a>
                    )}
                  </div>
                </>
              ) : (
                <p className="text-sm text-gray-400 italic">Mensagem não disponível</p>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}

// ── Helper de prioridade ──────────────────────────────────────────────────────

function getPrioridadeLabel(envio: Envio): { label: string; cor: string } | null {
  if (envio.origin === 'manual') {
    return { label: 'Manual', cor: 'bg-orange-100 text-orange-700' }
  }
  if (envio.prioridade_envio >= 8) {
    return { label: 'Alta IA', cor: 'bg-green-100 text-green-700' }
  }
  if (envio.prioridade_envio >= 4) {
    return { label: 'Média IA', cor: 'bg-blue-100 text-blue-700' }
  }
  return { label: 'Baixa IA', cor: 'bg-gray-100 text-gray-500' }
}

// ── Card de envio ─────────────────────────────────────────────────────────────

function CardEnvio({
  envio,
  onVerMensagem,
  onRetentar,
  retentando,
  posicao,
}: {
  envio: Envio
  onVerMensagem: (envio: Envio) => void
  onRetentar?: (envio: Envio) => void
  retentando?: boolean
  posicao?: number
}) {
  const StatusIcone = STATUS_ICONE[envio.status]
  const estaEnviado = envio.status === 'sent'
  const falhou = envio.status === 'failed'
  const eCupom = envio.tipo === 'cupom'
  const prioridade = posicao !== undefined ? getPrioridadeLabel(envio) : null

  return (
    <div className="bg-white border border-gray-200 rounded-xl p-4 hover:shadow-sm transition-shadow">
      <div className="flex gap-3">
        {/* Imagem do produto / ícone de cupom */}
        <div className="relative shrink-0">
          <div className={`w-16 h-16 rounded-lg overflow-hidden border border-gray-200 ${
            eCupom ? 'bg-orange-50 flex items-center justify-center' : 'bg-gray-100'
          }`}>
            {eCupom ? (
              <Tag className="w-7 h-7 text-orange-400" />
            ) : envio.produto?.url_imagem ? (
              <img
                src={envio.produto.url_imagem}
                alt={envio.produto.nome ?? ''}
                className="w-full h-full object-cover"
                onError={(e) => {
                  ;(e.target as HTMLImageElement).style.display = 'none'
                }}
              />
            ) : (
              <div className="w-full h-full flex items-center justify-center">
                <MessageSquare className="w-6 h-6 text-gray-300" />
              </div>
            )}
          </div>
          {/* Badge de posição na fila */}
          {posicao !== undefined && (
            <span className="absolute -top-2 -left-2 flex items-center justify-center w-6 h-6 rounded-full bg-brand-600 text-white text-[10px] font-bold shadow-sm ring-2 ring-white">
              {posicao}
            </span>
          )}
        </div>

        {/* Corpo */}
        <div className="flex-1 min-w-0">
          {/* Nome + status */}
          <div className="flex items-start gap-2 justify-between">
            <p className="text-sm font-medium text-gray-900 line-clamp-2 leading-snug">
              {eCupom
                ? (envio.cupom?.texto_original?.slice(0, 80) ?? 'Cupom Shopee')
                : (envio.produto?.nome ?? '—')
              }
            </p>
            <span
              className={`shrink-0 inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium ${STATUS_COR[envio.status]}`}
            >
              <StatusIcone className="w-3 h-3" />
              {STATUS_LABEL[envio.status]}
            </span>
          </div>

          {/* Preço (só para produtos) */}
          {!eCupom && envio.produto && (
            <div className="flex items-center gap-2 mt-1">
              <span className="text-sm font-semibold text-brand-700">
                {formatarPreco(envio.produto.preco_com_desconto)}
              </span>
              {envio.produto.preco_original != null && envio.produto.preco_original > envio.produto.preco_com_desconto && (
                <span className="text-xs text-gray-400 line-through">
                  {formatarPreco(envio.produto.preco_original)}
                </span>
              )}
              {envio.produto.percentual_desconto != null && envio.produto.percentual_desconto > 0 && (
                <span className="text-xs bg-red-100 text-red-700 px-1.5 py-0.5 rounded font-medium">
                  -{envio.produto.percentual_desconto.toFixed(0)}%
                </span>
              )}
            </div>
          )}
          {/* Badge cupom */}
          {eCupom && (
            <div className="mt-1">
              <span className="text-xs bg-orange-100 text-orange-700 px-2 py-0.5 rounded-full font-medium">
                Cupom / Desconto
              </span>
            </div>
          )}

          {/* Meta info */}
          <div className="flex items-center flex-wrap gap-x-3 gap-y-1 mt-2 text-xs text-gray-500">
            {/* Label de prioridade (só na aba aguardando) */}
            {prioridade && (
              <span className={`inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-semibold ${prioridade.cor}`}>
                {prioridade.label}
              </span>
            )}
            {envio.campanha && (
              <span className="flex items-center gap-1">
                <Send className="w-3 h-3" />
                {envio.campanha.nome}
              </span>
            )}
            {eCupom && !envio.campanha && (
              <span className="flex items-center gap-1">
                <Send className="w-3 h-3" />
                Todos os grupos
              </span>
            )}
            {estaEnviado && envio.sent_at && (
              <span className="flex items-center gap-1">
                <CalendarDays className="w-3 h-3" />
                {formatarData(envio.sent_at)}
              </span>
            )}
            {!estaEnviado && !falhou && envio.scheduled_after && (
              <span className="flex items-center gap-1 text-yellow-600">
                <Clock className="w-3 h-3" />
                Agend. {formatarData(envio.scheduled_after)}
              </span>
            )}
            {estaEnviado && envio.grupos_receberam > 0 && (
              <span className="flex items-center gap-1 text-green-600">
                <Users className="w-3 h-3" />
                {envio.grupos_receberam} grupo{envio.grupos_receberam !== 1 ? 's' : ''}
                {envio.membros_alcancados > 0 && ` · ~${envio.membros_alcancados} membros`}
              </span>
            )}
          </div>

          {/* Erro */}
          {falhou && envio.error_message && (
            <p className="mt-1.5 text-xs text-red-600 bg-red-50 rounded px-2 py-1 line-clamp-2">
              {envio.error_message}
            </p>
          )}
        </div>
      </div>

      {/* Rodapé */}
      <div className="mt-3 pt-3 border-t border-gray-100 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <button
            onClick={() => onVerMensagem(envio)}
            className="flex items-center gap-1.5 text-xs text-brand-600 hover:text-brand-800 font-medium transition-colors"
          >
            <MessageSquare className="w-3.5 h-3.5" />
            Ver oferta
          </button>
          {falhou && onRetentar && (
            <button
              onClick={() => onRetentar(envio)}
              disabled={retentando}
              className="flex items-center gap-1.5 text-xs text-red-600 hover:text-red-800 font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <RotateCcw className={`w-3.5 h-3.5 ${retentando ? 'animate-spin' : ''}`} />
              {retentando ? 'Retentando…' : 'Retentar'}
            </button>
          )}
        </div>
        {envio.affiliate_url && (
          <a
            href={envio.affiliate_url}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 text-xs text-gray-400 hover:text-gray-600 transition-colors"
          >
            <ExternalLink className="w-3 h-3" />
            Link afiliado
          </a>
        )}
      </div>
    </div>
  )
}

// ── Página principal ──────────────────────────────────────────────────────────

export default function PaginaListaEnvio() {
  const [aba, setAba] = useState<AbaStatus>('todos')
  const [envios, setEnvios] = useState<Envio[]>([])
  const [total, setTotal] = useState(0)
  const [pagina, setPagina] = useState(1)
  const totalPaginas = Math.max(1, Math.ceil(total / 20))

  const [campanhas, setCampanhas] = useState<FiltrosCampanha[]>([])
  const [campanhaFiltro, setCampanhaFiltro] = useState('')
  const [busca, setBusca] = useState('')
  const [dataInicio, setDataInicio] = useState('')
  const [dataFim, setDataFim] = useState('')

  const [carregando, setCarregando] = useState(true)
  const [carregandoCampanhas, setCarregandoCampanhas] = useState(true)
  const [envioSelecionado, setEnvioSelecionado] = useState<Envio | null>(null)
  const [retentando, setRetentando] = useState<Set<number>>(new Set())

  const buscaRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const carregar = useCallback(async () => {
    setCarregando(true)
    try {
      // Recarrega campanhas e envios em paralelo para manter os contadores atualizados
      const abaAtual = ABAS.find((a) => a.id === aba)
      const [resultado, campanhasAtualizadas] = await Promise.all([
        publicacoesServico.listar({
          status: abaAtual?.statuses ?? undefined,
          campanha_id: campanhaFiltro || undefined,
          busca: busca || undefined,
          data_de: dataInicio || undefined,
          data_ate: dataFim || undefined,
          pagina,
          por_pagina: 20,
        }),
        publicacoesServico.listarCampanhasFiltro(),
      ])
      setEnvios(resultado.itens)
      setTotal(resultado.total)
      setCampanhas(campanhasAtualizadas)
    } catch {
      toast.error('Erro ao carregar envios')
    } finally {
      setCarregando(false)
      setCarregandoCampanhas(false)
    }
  }, [aba, campanhaFiltro, busca, dataInicio, dataFim, pagina])

  useEffect(() => {
    carregar()
  }, [carregar])

  // Resetar página ao mudar filtros
  function aplicarFiltro(fn: () => void) {
    setPagina(1)
    fn()
  }

  function handleBusca(valor: string) {
    setBusca(valor)
    if (buscaRef.current) clearTimeout(buscaRef.current)
    buscaRef.current = setTimeout(() => setPagina(1), 400)
  }

  async function handleRetentar(envio: Envio) {
    setRetentando((prev) => new Set(prev).add(envio.id))
    try {
      await publicacoesServico.retentar(envio.id, envio.tipo)
      toast.success('Reenvio agendado com sucesso')
      await carregar()
    } catch {
      toast.error('Não foi possível agendar o reenvio')
    } finally {
      setRetentando((prev) => {
        const next = new Set(prev)
        next.delete(envio.id)
        return next
      })
    }
  }

  // Totais por aba (usando campanhas)
  const totalEnviados = campanhas.reduce((s, c) => s + c.total_enviados, 0)
  const totalPendentes = campanhas.reduce((s, c) => s + c.total_pendentes, 0)

  return (
    <div className="flex flex-col h-full bg-gray-50">
      {/* Cabeçalho */}
      <div className="bg-white border-b border-gray-200 px-6 py-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <ListChecks className="w-5 h-5 text-brand-600" />
            <div>
              <h1 className="text-lg font-bold text-gray-900">Lista de Envio</h1>
              <p className="text-sm text-gray-500 mt-0.5">
                Mensagens enviadas e agendadas para grupos WhatsApp
              </p>
            </div>
          </div>
          <button
            onClick={carregar}
            disabled={carregando}
            className="flex items-center gap-2 px-3 py-1.5 text-sm font-medium text-gray-600 border border-gray-200 rounded-lg hover:bg-gray-50 transition-colors disabled:opacity-50"
          >
            <RefreshCw className={`w-4 h-4 ${carregando ? 'animate-spin' : ''}`} />
            Atualizar
          </button>
        </div>
      </div>

      {/* Filtros */}
      <div className="bg-white border-b border-gray-200 px-6 py-3">
        <div className="flex flex-wrap items-center gap-3">
          {/* Busca */}
          <div className="relative flex-1 min-w-48">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
            <input
              type="text"
              placeholder="Buscar produto..."
              value={busca}
              onChange={(e) => handleBusca(e.target.value)}
              className="w-full pl-9 pr-3 py-2 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500 focus:border-transparent"
            />
          </div>

          {/* Filtro campanha / grupo */}
          <div className="min-w-48">
            <select
              value={campanhaFiltro}
              onChange={(e) => aplicarFiltro(() => setCampanhaFiltro(e.target.value))}
              className="w-full px-3 py-2 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500 bg-white"
              disabled={carregandoCampanhas}
            >
              <option value="">Todos os grupos</option>
              {campanhas.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.nome} ({c.total_enviados} env · {c.total_pendentes} pend)
                </option>
              ))}
            </select>
          </div>

          {/* Data início */}
          <div className="flex items-center gap-2">
            <CalendarDays className="w-4 h-4 text-gray-400 shrink-0" />
            <input
              type="date"
              value={dataInicio}
              onChange={(e) => aplicarFiltro(() => setDataInicio(e.target.value))}
              className="px-2 py-2 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
            />
            <span className="text-gray-400 text-xs">até</span>
            <input
              type="date"
              value={dataFim}
              onChange={(e) => aplicarFiltro(() => setDataFim(e.target.value))}
              className="px-2 py-2 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
            />
          </div>

          {/* Limpar filtros */}
          {(busca || campanhaFiltro || dataInicio || dataFim) && (
            <button
              onClick={() => {
                setBusca('')
                setCampanhaFiltro('')
                setDataInicio('')
                setDataFim('')
                setPagina(1)
              }}
              className="flex items-center gap-1 text-xs text-gray-500 hover:text-gray-700 border border-gray-200 px-2 py-2 rounded-lg transition-colors"
            >
              <X className="w-3.5 h-3.5" />
              Limpar
            </button>
          )}
        </div>
      </div>

      {/* Abas */}
      <div className="bg-white border-b border-gray-200 px-6">
        <div className="flex gap-0">
          {ABAS.map((a) => {
            const count =
              a.id === 'enviados'
                ? totalEnviados
                : a.id === 'aguardando'
                ? totalPendentes
                : null
            return (
              <button
                key={a.id}
                onClick={() => {
                  setAba(a.id)
                  setPagina(1)
                }}
                className={`flex items-center gap-2 px-4 py-3 text-sm font-medium border-b-2 transition-colors ${
                  aba === a.id
                    ? 'border-brand-600 text-brand-700'
                    : 'border-transparent text-gray-500 hover:text-gray-700'
                }`}
              >
                {a.label}
                {count !== null && count > 0 && (
                  <span
                    className={`text-[10px] px-1.5 py-0.5 rounded-full font-semibold ${
                      a.id === 'aguardando'
                        ? 'bg-yellow-100 text-yellow-700'
                        : 'bg-green-100 text-green-700'
                    }`}
                  >
                    {count}
                  </span>
                )}
              </button>
            )
          })}
        </div>
      </div>

      {/* Conteúdo */}
      <div className="flex-1 overflow-y-auto">
        <div className="px-4 py-4">
          {carregando ? (
            <div className="flex flex-col items-center justify-center py-20 gap-3">
              <Loader2 className="w-8 h-8 animate-spin text-brand-600" />
              <span className="text-sm text-gray-500">Carregando envios...</span>
            </div>
          ) : envios.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-20 gap-3">
              <Send className="w-12 h-12 text-gray-200" />
              <p className="text-base font-medium text-gray-500">
                {aba === 'todos' ? 'Nenhum envio encontrado' : `Nenhum envio ${aba === 'enviados' ? 'realizado' : aba === 'aguardando' ? 'aguardando' : 'com falha'}`}
              </p>
              <p className="text-sm text-gray-400">
                {busca || campanhaFiltro || dataInicio || dataFim
                  ? 'Tente remover os filtros aplicados'
                  : 'Quando produtos forem enviados, eles aparecerão aqui'}
              </p>
            </div>
          ) : (
            <>
              <div className="flex items-center justify-between mb-4">
                <p className="text-sm text-gray-500">
                  {total} envio{total !== 1 ? 's' : ''} encontrado{total !== 1 ? 's' : ''}
                </p>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {envios.map((envio, index) => (
                  <CardEnvio
                    key={envio.id}
                    envio={envio}
                    onVerMensagem={setEnvioSelecionado}
                    onRetentar={handleRetentar}
                    retentando={retentando.has(envio.id)}
                    posicao={aba === 'aguardando' ? (pagina - 1) * 20 + index + 1 : undefined}
                  />
                ))}
              </div>

              {/* Paginação */}
              {totalPaginas > 1 && (
                <div className="flex items-center justify-center gap-3 mt-8">
                  <button
                    onClick={() => setPagina((p) => Math.max(1, p - 1))}
                    disabled={pagina === 1}
                    className="p-2 rounded-lg border border-gray-200 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                  >
                    <ChevronLeft className="w-4 h-4" />
                  </button>
                  <span className="text-sm text-gray-600">
                    Página <strong>{pagina}</strong> de <strong>{totalPaginas}</strong>
                  </span>
                  <button
                    onClick={() => setPagina((p) => Math.min(totalPaginas, p + 1))}
                    disabled={pagina === totalPaginas}
                    className="p-2 rounded-lg border border-gray-200 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                  >
                    <ChevronRight className="w-4 h-4" />
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      {/* Modal Ver Oferta */}
      {envioSelecionado && (
        <ModalOferta
          envio={envioSelecionado}
          onFechar={() => setEnvioSelecionado(null)}
        />
      )}
    </div>
  )
}
