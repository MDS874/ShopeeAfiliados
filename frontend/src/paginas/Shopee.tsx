import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Activity,
  BookmarkCheck,
  BookmarkPlus,
  ChevronDown,
  Clock,
  ExternalLink,
  Filter,
  Loader2,
  RefreshCw,
  Search,
  Send,
  ShoppingCart,
  Sparkles,
  Star,
  TrendingUp,
  X,
} from 'lucide-react'
import toast from 'react-hot-toast'

import { shopeeServico } from '../servicos/shopee'
import type {
  CampanhaShopeeResposta,
  ProdutoCapturadoResposta,
  ProdutoComAnalisesResposta,
  StatusProdutoShopee,
} from '../tipos'

// ─────────────────────────────── Tipos ────────────────────────────────

type AbaShopee = 'produtos' | 'captados'

const ABAS: Array<{ id: AbaShopee; titulo: string; descricao: string }> = [
  { id: 'produtos', titulo: 'Produtos', descricao: 'Ofertas capturadas e fila de análise' },
  { id: 'captados', titulo: 'Captados', descricao: 'Produtos detectados automaticamente nos grupos' },
]

interface FiltrosState {
  status: string
  categorias: string[]
  comissao_min_pct: string
  comissao_min_brl: string
}

const FILTROS_VAZIO: FiltrosState = {
  status: '',
  categorias: [],
  comissao_min_pct: '',
  comissao_min_brl: '',
}

// ─────────────────────────────── Helpers ─────────────────────────────

function formatarMoeda(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return '-'
  return v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })
}

// ─────────────────────────── Seletor de categorias ─────────────────

function SeletorCategorias({
  opcoes,
  selecionados,
  onChange,
}: {
  opcoes: string[]
  selecionados: string[]
  onChange: (v: string[]) => void
}) {
  const [aberto, setAberto] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!aberto) return
    function handle(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setAberto(false)
    }
    document.addEventListener('mousedown', handle)
    return () => document.removeEventListener('mousedown', handle)
  }, [aberto])

  function toggle(cat: string) {
    onChange(
      selecionados.includes(cat)
        ? selecionados.filter((c) => c !== cat)
        : [...selecionados, cat]
    )
  }

  const label =
    selecionados.length === 0
      ? 'Categoria'
      : selecionados.length === 1
      ? selecionados[0]
      : `${selecionados.length} categorias`

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setAberto((v) => !v)}
        className="input w-44 text-left flex items-center justify-between gap-1"
      >
        <span className="truncate text-sm text-gray-700">{label}</span>
        <ChevronDown className="w-3.5 h-3.5 shrink-0 text-gray-400" />
      </button>
      {aberto && (
        <div className="absolute z-50 mt-1 bg-white border border-gray-200 rounded-lg shadow-lg max-h-60 overflow-y-auto w-56">
          {opcoes.length === 0 ? (
            <p className="text-xs text-gray-400 px-3 py-2">Nenhuma categoria disponível</p>
          ) : (
            opcoes.map((cat) => (
              <label
                key={cat}
                className="flex items-center gap-2 px-3 py-1.5 hover:bg-gray-50 cursor-pointer"
              >
                <input
                  type="checkbox"
                  checked={selecionados.includes(cat)}
                  onChange={() => toggle(cat)}
                  className="rounded border-gray-300 text-brand-600"
                />
                <span className="text-xs truncate">{cat}</span>
              </label>
            ))
          )}
        </div>
      )}
    </div>
  )
}

// ─────────────────────────── Filtros compartilhados ──────────────────

interface OpcaoStatus {
  valor: string
  label: string
}

function PainelFiltros({
  filtros,
  onChange,
  opcoesStatus,
  opcoesCategoria,
  busca,
  onBusca,
}: {
  filtros: FiltrosState
  onChange: (f: FiltrosState) => void
  opcoesStatus: OpcaoStatus[]
  opcoesCategoria?: string[]
  busca?: string
  onBusca?: (v: string) => void
}) {
  const temFiltros = !!(
    filtros.status ||
    filtros.categorias.length > 0 ||
    filtros.comissao_min_pct ||
    filtros.comissao_min_brl
  )

  return (
    <div className="card p-4">
      <div className="flex flex-wrap gap-3 items-center">
        <div className="flex items-center gap-1.5">
          <Filter className="w-4 h-4 text-gray-500" />
          <span className="text-sm font-medium text-gray-700">Filtros</span>
        </div>

        {onBusca !== undefined && (
          <div className="relative">
            <Search className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={busca ?? ''}
              onChange={(e) => onBusca(e.target.value)}
              placeholder="Buscar por nome..."
              className="input pl-9 w-52"
            />
          </div>
        )}

        <select
          value={filtros.status}
          onChange={(e) => onChange({ ...filtros, status: e.target.value })}
          className="input min-w-[170px]"
        >
          <option value="">Todos os status</option>
          {opcoesStatus.map((o) => (
            <option key={o.valor} value={o.valor}>
              {o.label}
            </option>
          ))}
        </select>

        <SeletorCategorias
          opcoes={opcoesCategoria ?? []}
          selecionados={filtros.categorias}
          onChange={(cats) => onChange({ ...filtros, categorias: cats })}
        />

        <input
          type="number"
          placeholder="Comissão mín. %"
          value={filtros.comissao_min_pct}
          onChange={(e) => onChange({ ...filtros, comissao_min_pct: e.target.value })}
          className="input w-36"
          min={0}
          max={100}
        />

        <input
          type="number"
          placeholder="Comissão mín. R$"
          value={filtros.comissao_min_brl}
          onChange={(e) => onChange({ ...filtros, comissao_min_brl: e.target.value })}
          className="input w-36"
          min={0}
        />

        {temFiltros && (
          <button
            onClick={() => onChange(FILTROS_VAZIO)}
            className="text-xs text-gray-500 hover:text-gray-900 flex items-center gap-1"
          >
            <X className="w-3.5 h-3.5" /> Limpar filtros
          </button>
        )}
      </div>
    </div>
  )
}

// ─────────────────────────── Card unificado ──────────────────────────

type CardShopeeProps =
  | {
      modo: 'produto'
      produto: ProdutoComAnalisesResposta
      onAtualizarStatus: (id: string, status: StatusProdutoShopee) => Promise<void>
      atualizando: boolean
    }
  | {
      modo: 'captado'
      produto: ProdutoCapturadoResposta
      onEnviar: (id: number) => void
      enviando: boolean
    }

function CardShopee(props: CardShopeeProps) {
  const [imagemCarregada, setImagemCarregada] = useState(false)
  const [enviandoGrupo, setEnviandoGrupo] = useState(false)
  const [coletandoNovamente, setColetandoNovamente] = useState(false)
  const [mostrarAnalises, setMostrarAnalises] = useState(false)
  const [modalEnvioAberto, setModalEnvioAberto] = useState(false)
  const [campanhas, setCampanhas] = useState<CampanhaShopeeResposta[]>([])
  const [carregandoCampanhas, setCarregandoCampanhas] = useState(false)
  const [campanhaSelecionada, setCampanhaSelecionada] = useState<string>('')

  const { modo } = props

  // ── Normalização de campos ──
  const nome =
    modo === 'produto'
      ? props.produto.nome
      : (props.produto.produto_nome ?? props.produto.nome_produto ?? 'Aguardando dados...')
  const imagem = modo === 'produto' ? props.produto.url_imagem : props.produto.produto_imagem
  const preco = modo === 'produto' ? props.produto.preco_com_desconto : props.produto.produto_preco
  const precoOriginal =
    modo === 'produto' ? props.produto.preco_original : props.produto.produto_preco_original
  const desconto =
    modo === 'produto'
      ? (props.produto.percentual_desconto ?? 0)
      : (props.produto.produto_percentual_desconto ?? 0)
  const comissaoPct =
    modo === 'produto' ? props.produto.percentual_comissao : (props.produto.produto_comissao ?? 0)
  const comissaoValor =
    modo === 'produto'
      ? (props.produto.valor_comissao ??
          (props.produto.preco_com_desconto * props.produto.percentual_comissao) / 100)
      : props.produto.produto_valor_comissao
  const linkAfiliado =
    modo === 'produto' ? props.produto.link_afiliado : props.produto.produto_link_afiliado
  const categoria =
    modo === 'produto' ? props.produto.categoria : props.produto.produto_categoria
  const tags = modo === 'produto' ? props.produto.tags : props.produto.produto_tags
  const avaliacao =
    modo === 'produto' ? props.produto.avaliacao : props.produto.produto_avaliacao
  const vendidos =
    modo === 'produto' ? props.produto.quantidade_vendida : props.produto.produto_quantidade_vendida
  const expiraEm =
    modo === 'produto' ? props.produto.expira_em : props.produto.produto_expira_em

  const diasParaExpirar = expiraEm
    ? Math.ceil((new Date(expiraEm).getTime() - Date.now()) / 86_400_000)
    : null
  const expirado = diasParaExpirar !== null && diasParaExpirar < 0
  const statusExpirado = modo === 'produto' && props.produto.status === 'expirado'
  const noCatalogo = modo === 'produto' && props.produto.status === 'aprovado'

  async function toggleCatalogo() {
    if (modo !== 'produto' || statusExpirado || expirado || props.atualizando) return
    const novoStatus: StatusProdutoShopee = noCatalogo ? 'rejeitado' : 'aprovado'
    await props.onAtualizarStatus(props.produto.id, novoStatus)
  }

  async function coletarNovamenteProduto() {
    if (modo !== 'produto') return
    setColetandoNovamente(true)
    try {
      await shopeeServico.coletarNovamente(props.produto.id)
      toast.success('Dados atualizados! Produto voltou para análise.')
      // Atualizar o status localmente para pendente
      await props.onAtualizarStatus(props.produto.id, 'pendente')
    } catch (e: any) {
      toast.error(e.response?.data?.detail || 'Falha ao coletar novamente')
    } finally {
      setColetandoNovamente(false)
    }
  }

  async function abrirModalEnvio() {
    if (props.modo !== 'produto') return
    setCarregandoCampanhas(true)
    try {
      const lista = await shopeeServico.listarCampanhas()
      const ativas = lista.filter((c) => c.ativo)
      if (ativas.length === 0) {
        toast.error('Nenhuma campanha ativa encontrada. Crie uma campanha primeiro.')
        return
      }
      setCampanhas(ativas)
      setCampanhaSelecionada(ativas[0].id)
      setModalEnvioAberto(true)
    } catch {
      toast.error('Falha ao carregar campanhas')
    } finally {
      setCarregandoCampanhas(false)
    }
  }

  async function confirmarEnvioManual() {
    if (props.modo !== 'produto' || !campanhaSelecionada) return
    setEnviandoGrupo(true)
    try {
      const resultado = await shopeeServico.enviarManual(props.produto.id, campanhaSelecionada)
      if (resultado.ja_enfileirado) {
        toast.success('Produto já está na fila de envio para esta campanha!')
      } else {
        toast.success(resultado.mensagem || 'Produto adicionado à fila de envio!')
      }
      setModalEnvioAberto(false)
    } catch (e: any) {
      toast.error(e.response?.data?.detail || 'Falha ao enfileirar produto')
    } finally {
      setEnviandoGrupo(false)
    }
  }

  return (
    <div className="group bg-white rounded-lg border border-gray-200 overflow-hidden hover:shadow-lg transition-shadow">
      {/* ── Imagem ── */}
      <div className="relative h-44 bg-gray-100">
        {imagem ? (
          <img
            src={imagem}
            alt={nome}
            className={`w-full h-full object-cover transition-opacity ${imagemCarregada ? 'opacity-100' : 'opacity-0'}`}
            onLoad={() => setImagemCarregada(true)}
            onError={() => setImagemCarregada(false)}
          />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-gray-400 text-xs">
            Sem imagem
          </div>
        )}

        <div className="absolute top-2 left-2 flex flex-col gap-1">
          {desconto > 0 && (
            <span className="px-2 py-0.5 bg-orange-500 text-white text-xs font-bold rounded">
              −{desconto.toFixed(0)}%
            </span>
          )}
          {noCatalogo && (
            <span className="px-2 py-0.5 bg-green-500/90 text-white text-xs font-semibold rounded">
              No catálogo
            </span>
          )}
          {statusExpirado && (
            <span className="px-2 py-0.5 bg-red-600 text-white text-xs font-bold rounded flex items-center gap-1">
              <Clock className="w-3 h-3" /> Expirado
            </span>
          )}
          {modo === 'captado' && (
            <span
              className={`px-2 py-0.5 text-white text-xs font-semibold rounded ${
                props.produto.status_conversao === 'pendente'
                  ? 'bg-yellow-500'
                  : props.produto.status_conversao === 'sucesso'
                    ? 'bg-green-600'
                    : 'bg-red-500'
              }`}
            >
              {props.produto.status_conversao === 'pendente'
                ? 'Processando'
                : props.produto.status_conversao === 'sucesso'
                  ? 'Convertido'
                  : 'Erro'}
            </span>
          )}
          {diasParaExpirar !== null && diasParaExpirar >= 0 && diasParaExpirar <= 30 && (
            <span
              className={`px-2 py-0.5 text-white text-xs font-semibold rounded flex items-center gap-1 ${
                diasParaExpirar <= 3 ? 'bg-red-500' : 'bg-yellow-500'
              }`}
            >
              <Clock className="w-3 h-3" />
              {diasParaExpirar === 0 ? 'Expira hoje' : `${diasParaExpirar}d`}
            </span>
          )}
        </div>
      </div>

      {/* ── Corpo ── */}
      <div className="p-3 space-y-2">
        <h3 className="text-sm font-medium text-gray-900 line-clamp-2 leading-tight">{nome}</h3>

        {tags && tags.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {tags.slice(0, 3).map((tag, i) => (
              <span key={i} className="px-1.5 py-0.5 bg-brand-50 text-brand-700 text-xs rounded">
                {tag}
              </span>
            ))}
          </div>
        )}

        <div className="flex items-start justify-between gap-2">
          <div className="space-y-0.5">
            <div className="flex items-center gap-1 text-green-600">
              <TrendingUp className="w-3.5 h-3.5" />
              <span className="text-xs font-semibold">{comissaoPct.toFixed(1)}% comissão</span>
            </div>
            {comissaoValor != null && (
              <p className="text-xs text-green-600">+{formatarMoeda(comissaoValor)} por venda</p>
            )}
          </div>
          <div className="text-right">
            <p className="text-lg font-bold text-brand-600">{formatarMoeda(preco)}</p>
            {precoOriginal != null && precoOriginal > (preco ?? 0) && (
              <p className="text-xs text-gray-500 line-through">{formatarMoeda(precoOriginal)}</p>
            )}
          </div>
        </div>

        <div className="flex items-center gap-3 text-xs text-gray-600">
          {avaliacao != null && (
            <div className="flex items-center gap-1">
              <Star className="w-3.5 h-3.5 fill-yellow-400 text-yellow-400" />
              <span>{avaliacao.toFixed(1)}</span>
            </div>
          )}
          {vendidos != null && (
            <div className="flex items-center gap-1">
              <ShoppingCart className="w-3.5 h-3.5" />
              <span>{vendidos.toLocaleString('pt-BR')} vendidos</span>
            </div>
          )}
          {categoria && (
            <div className="ml-auto max-w-24 truncate text-right">{categoria}</div>
          )}
        </div>

        {/* Análises de IA — somente modo produto */}
        {modo === 'produto' && props.produto.total_analises > 0 && (
          <div className="mt-2 pt-2 border-t border-gray-100">
            <button
              onClick={() => setMostrarAnalises(!mostrarAnalises)}
              className="flex items-center justify-between w-full text-xs text-gray-700 hover:text-brand-600 transition-colors"
            >
              <span className="font-medium">
                {props.produto.analises_relevantes > 0 ? (
                  <span className="text-green-600">
                    ✓ {props.produto.analises_relevantes} análise
                    {props.produto.analises_relevantes > 1 ? 's' : ''} relevante
                    {props.produto.analises_relevantes > 1 ? 's' : ''}
                  </span>
                ) : (
                  <span className="text-gray-500">
                    {props.produto.total_analises} análise
                    {props.produto.total_analises > 1 ? 's' : ''} (não relevante
                    {props.produto.total_analises > 1 ? 's' : ''})
                  </span>
                )}
              </span>
              <span>{mostrarAnalises ? '▲' : '▼'}</span>
            </button>

            {mostrarAnalises && (
              <div className="mt-2 space-y-2 max-h-60 overflow-y-auto">
                {props.produto.analises.map((analise) => (
                  <div
                    key={analise.id}
                    className={`p-2 rounded text-xs ${
                      analise.relevante
                        ? 'bg-green-50 border border-green-200'
                        : 'bg-gray-50 border border-gray-200'
                    }`}
                  >
                    <div className="flex items-center justify-between mb-1">
                      <span className="font-medium text-gray-900">{analise.persona_nome}</span>
                      <span
                        className={`font-bold ${analise.relevante ? 'text-green-600' : 'text-gray-500'}`}
                      >
                        {(analise.pontuacao_relevancia * 100).toFixed(0)}%
                      </span>
                    </div>
                    {analise.justificativa && (
                      <p className="text-gray-600 text-xs leading-relaxed">{analise.justificativa}</p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Erro de conversão — somente captados */}
        {modo === 'captado' && props.produto.erro_conversao && (
          <p className="text-xs text-red-600 mt-1">{props.produto.erro_conversao}</p>
        )}
      </div>

      {/* ── Ações ── */}
      <div className="border-t border-gray-200 p-2 flex items-center gap-2">
        {modo === 'produto' ? (
          statusExpirado ? (
            <>
              <span className="flex items-center gap-1 text-xs text-red-600 font-medium px-1">
                <Clock className="w-3.5 h-3.5" /> Expirado (48h)
              </span>
              <button
                onClick={coletarNovamenteProduto}
                disabled={coletandoNovamente}
                className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-amber-50 text-amber-700 hover:bg-amber-100 text-xs font-medium rounded transition-colors disabled:opacity-50"
              >
                {coletandoNovamente ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <RefreshCw className="w-4 h-4" />
                )}
                Coletar novamente
              </button>
            </>
          ) : expirado ? (
            <button
              disabled
              className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-red-500/15 text-red-700 text-xs font-medium rounded cursor-not-allowed opacity-60"
            >
              <Clock className="w-4 h-4" /> Oferta expirada
            </button>
          ) : noCatalogo ? (
            <>
              <button
                onClick={toggleCatalogo}
                disabled={props.atualizando}
                className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-green-500/15 text-green-700 hover:bg-red-500/15 hover:text-red-700 text-xs font-medium rounded transition-colors disabled:opacity-50"
              >
                <BookmarkCheck className="w-4 h-4" /> No catálogo
              </button>
              <button
                onClick={abrirModalEnvio}
                disabled={enviandoGrupo || carregandoCampanhas}
                className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-blue-500/15 text-blue-700 hover:bg-blue-500/30 text-xs font-medium rounded transition-colors disabled:opacity-50"
              >
                {(enviandoGrupo || carregandoCampanhas) ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <Send className="w-4 h-4" />
                )}
                Enviar para grupo
              </button>
            </>
          ) : (
            <button
              onClick={toggleCatalogo}
              disabled={props.atualizando}
              className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-brand-50 text-brand-700 hover:bg-brand-100 text-xs font-medium rounded transition-colors disabled:opacity-50"
            >
              <BookmarkPlus className="w-4 h-4" /> Adicionar ao catálogo
            </button>
          )
        ) : props.produto.status_conversao === 'sucesso' && !props.produto.enviado_para_grupos ? (
          <button
            onClick={() => props.onEnviar(props.produto.id)}
            disabled={props.enviando}
            className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-brand-50 text-brand-700 hover:bg-brand-100 text-xs font-medium rounded transition-colors disabled:opacity-50"
          >
            {props.enviando ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Send className="w-4 h-4" />
            )}
            Enviar para grupo
          </button>
        ) : props.produto.enviado_para_grupos ? (
          <span className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-green-50 text-green-700 text-xs font-medium rounded">
            <Send className="w-4 h-4" /> Enviado
          </span>
        ) : null}

        {linkAfiliado && (
          <a
            href={linkAfiliado}
            target="_blank"
            rel="noreferrer"
            className="p-2 hover:bg-gray-100 rounded transition-colors"
            title="Ver na Shopee"
          >
            <ExternalLink className="w-4 h-4 text-gray-600" />
          </a>
        )}
      </div>

      {/* Modal: Seleção de campanha para envio manual */}
      {modalEnvioAberto && props.modo === 'produto' && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50"
          onClick={() => setModalEnvioAberto(false)}
        >
          <div
            className="bg-white rounded-xl shadow-2xl w-full max-w-sm flex flex-col"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200">
              <div>
                <h2 className="font-semibold text-gray-900 text-sm">Enviar produto</h2>
                <p className="text-xs text-gray-500 mt-0.5 line-clamp-1">{nome}</p>
              </div>
              <button onClick={() => setModalEnvioAberto(false)} className="p-1.5 hover:bg-gray-100 rounded-lg">
                <X className="w-4 h-4 text-gray-500" />
              </button>
            </div>

            <div className="px-5 py-4 space-y-4">
              <div>
                <label className="label">Selecione a campanha</label>
                <select
                  value={campanhaSelecionada}
                  onChange={(e) => setCampanhaSelecionada(e.target.value)}
                  className="input"
                >
                  {campanhas.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.nome} ({c.total_grupos} grupo{c.total_grupos !== 1 ? 's' : ''})
                    </option>
                  ))}
                </select>
              </div>
              <p className="text-xs text-gray-400">
                O produto será enviado imediatamente, sem análise de IA.
              </p>
            </div>

            <div className="flex gap-3 px-5 pb-4">
              <button
                onClick={() => setModalEnvioAberto(false)}
                className="flex-1 btn-secundario"
              >
                Cancelar
              </button>
              <button
                onClick={confirmarEnvioManual}
                disabled={enviandoGrupo || !campanhaSelecionada}
                className="flex-1 btn-primario flex items-center justify-center gap-2 disabled:opacity-50"
              >
                {enviandoGrupo ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                Enviar
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

// ──────────────────────────── Página principal ───────────────────────

export default function PaginaShopee() {
  const [abaAtiva, setAbaAtiva] = useState<AbaShopee>('produtos')

  // ── Estado: Produtos ──
  const [produtos, setProdutos] = useState<ProdutoComAnalisesResposta[]>([])
  const [totalProdutos, setTotalProdutos] = useState(0)
  const [paginaProdutos, setPaginaProdutos] = useState(1)
  const [busca, setBusca] = useState('')
  const [buscaDebounced, setBuscaDebounced] = useState('')
  const [filtrosProdutos, setFiltrosProdutos] = useState<FiltrosState>(FILTROS_VAZIO)
  const [carregandoProdutos, setCarregandoProdutos] = useState(true)
  const [executandoBusca, setExecutandoBusca] = useState(false)
  const [produtoAtualizando, setProdutoAtualizando] = useState<string | null>(null)

  // ── Estado: Captados ──
  const [captados, setCaptados] = useState<ProdutoCapturadoResposta[]>([])
  const [totalCaptados, setTotalCaptados] = useState(0)
  const [paginaCaptados, setPaginaCaptados] = useState(1)
  const [filtrosCaptados, setFiltrosCaptados] = useState<FiltrosState>(FILTROS_VAZIO)
  const [carregandoCaptados, setCarregandoCaptados] = useState(false)
  const [enviandoCaptado, setEnviandoCaptado] = useState<number | null>(null)

  // ── Categorias e stats globais ──
  const [categoriasDisponiveis, setCategoriasDisponiveis] = useState<string[]>([])
  const [statsGlobais, setStatsGlobais] = useState({ total: 0, aprovados: 0, pendentes: 0, enviados: 0, rejeitados: 0 })

  // ── Debounce da busca por texto ──
  useEffect(() => {
    const t = setTimeout(() => {
      setBuscaDebounced(busca)
      setPaginaProdutos(1)
    }, 400)
    return () => clearTimeout(t)
  }, [busca])

  // ── Loaders ──
  const carregarProdutos = useCallback(async () => {
    setCarregandoProdutos(true)
    try {
      const resposta = await shopeeServico.listarProdutosComAnalises({
        pagina: paginaProdutos,
        por_pagina: 20,
        status: (filtrosProdutos.status as StatusProdutoShopee) || undefined,
        busca: buscaDebounced || undefined,
        categorias: filtrosProdutos.categorias.length ? filtrosProdutos.categorias : undefined,
        comissao_min_pct: filtrosProdutos.comissao_min_pct ? Number(filtrosProdutos.comissao_min_pct) : undefined,
        comissao_min_brl: filtrosProdutos.comissao_min_brl ? Number(filtrosProdutos.comissao_min_brl) : undefined,
      })
      setProdutos(resposta.itens)
      setTotalProdutos(resposta.total)
    } catch {
      toast.error('Não foi possível carregar os produtos Shopee')
    } finally {
      setCarregandoProdutos(false)
    }
  }, [paginaProdutos, filtrosProdutos, buscaDebounced])

  const carregarCaptados = useCallback(async () => {
    setCarregandoCaptados(true)
    try {
      const resposta = await shopeeServico.listarProdutosCapturados({
        pagina: paginaCaptados,
        por_pagina: 20,
        status: filtrosCaptados.status ? (filtrosCaptados.status as any) : undefined,
        categorias: filtrosCaptados.categorias.length ? filtrosCaptados.categorias : undefined,
        comissao_min_pct: filtrosCaptados.comissao_min_pct ? Number(filtrosCaptados.comissao_min_pct) : undefined,
        comissao_min_brl: filtrosCaptados.comissao_min_brl ? Number(filtrosCaptados.comissao_min_brl) : undefined,
        horas: 72,
      })
      setCaptados(resposta.itens)
      setTotalCaptados(resposta.total)
    } catch {
      toast.error('Não foi possível carregar os produtos captados')
    } finally {
      setCarregandoCaptados(false)
    }
  }, [paginaCaptados, filtrosCaptados])

  // ── Carregar categories e stats globais ao montar ──
  useEffect(() => {
    shopeeServico.listarCategorias().then(setCategoriasDisponiveis).catch(() => {})
    shopeeServico.listarStats().then(setStatsGlobais).catch(() => {})
  }, [])

  // ── Effects ──
  useEffect(() => {
    carregarProdutos()
  }, [carregarProdutos])

  useEffect(() => {
    if (abaAtiva !== 'produtos') return
    const intervalo = setInterval(() => {
      carregarProdutos()
      shopeeServico.listarStats().then(setStatsGlobais).catch(() => {})
    }, 60_000)
    return () => clearInterval(intervalo)
  }, [abaAtiva, carregarProdutos])

  useEffect(() => {
    if (abaAtiva === 'captados') carregarCaptados()
  }, [abaAtiva, carregarCaptados])

  // ── Ações ──
  async function buscarOfertasAgora() {
    setExecutandoBusca(true)
    try {
      const r = await shopeeServico.buscarProdutosAgora()
      toast.success(r.mensagem)
      await carregarProdutos()
    } catch {
      toast.error('Falha ao enfileirar busca de ofertas Shopee')
    } finally {
      setExecutandoBusca(false)
    }
  }

  async function atualizarStatusProduto(id: string, novoStatus: StatusProdutoShopee) {
    setProdutoAtualizando(id)
    try {
      await shopeeServico.atualizarStatusProduto(id, novoStatus)
      setProdutos((prev) => prev.map((p) => (p.id === id ? { ...p, status: novoStatus } : p)))
      toast.success(
        novoStatus === 'aprovado' ? 'Produto adicionado ao catálogo!' : 'Produto removido do catálogo',
      )
    } catch {
      toast.error('Falha ao atualizar status do produto')
    } finally {
      setProdutoAtualizando(null)
    }
  }

  async function analisarTodosProdutos() {
    try {
      await shopeeServico.analisarTodosProdutos()
      toast.success('Análise de todos os produtos iniciada!')
      await carregarProdutos()
    } catch {
      toast.error('Falha ao disparar análise de produtos')
    }
  }

  async function enviarCaptado(id: number) {
    setEnviandoCaptado(id)
    try {
      const r = await shopeeServico.enviarProdutoCapturado(id)
      if (r.analise_disparada) {
        toast.success('Análise iniciada! Aguarde alguns segundos e tente enviar novamente.')
      } else if (r.total === 0) {
        toast.error('Nenhum grupo recebeu a mensagem. O produto pode já ter sido enviado.')
      } else {
        toast.success(r.mensagem || 'Produto enfileirado para envio!')
      }
      await carregarCaptados()
    } catch {
      toast.error('Erro ao enviar produto captado')
    } finally {
      setEnviandoCaptado(null)
    }
  }

  return (
    <div className="p-8 space-y-6">
      {/* ── Cabeçalho ── */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Shopee Hub</h1>
          <p className="text-sm text-gray-500 mt-1">
            Central de produtos Shopee e captados dos grupos
          </p>
        </div>
        <div className="flex gap-2">
          <button onClick={buscarOfertasAgora} disabled={executandoBusca} className="btn-primario">
            {executandoBusca ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <RefreshCw className="w-4 h-4" />
            )}
            Buscar ofertas agora
          </button>
          <button onClick={analisarTodosProdutos} className="btn-secundario">
            <Activity className="w-4 h-4" /> Analisar todos
          </button>
        </div>
      </div>

      {/* ── Abas ── */}
      <div className="card p-2">
        <div className="grid grid-cols-2 gap-2">
          {ABAS.map((aba) => (
            <button
              key={aba.id}
              onClick={() => setAbaAtiva(aba.id)}
              className={`text-left rounded-lg px-4 py-3 transition-colors ${
                abaAtiva === aba.id
                  ? 'bg-brand-50 border border-brand-200'
                  : 'hover:bg-gray-50 border border-transparent'
              }`}
            >
              <p className="text-sm font-semibold text-gray-900">{aba.titulo}</p>
              <p className="text-xs text-gray-500 mt-1">{aba.descricao}</p>
            </button>
          ))}
        </div>
      </div>

      {/* ─────────────────── ABA PRODUTOS ─────────────────── */}
      {abaAtiva === 'produtos' && (
        <div className="space-y-4">
          {/* Stats */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="card p-4">
              <p className="text-xs text-gray-500">Total</p>
              <p className="text-2xl font-bold text-gray-900 mt-1">{statsGlobais.total}</p>
            </div>
            <div className="card p-4">
              <p className="text-xs text-gray-500">Aprovados</p>
              <p className="text-2xl font-bold text-green-700 mt-1">{statsGlobais.aprovados}</p>
            </div>
            <div className="card p-4">
              <p className="text-xs text-gray-500">Pendentes</p>
              <p className="text-2xl font-bold text-amber-700 mt-1">{statsGlobais.pendentes}</p>
            </div>
            <div className="card p-4">
              <p className="text-xs text-gray-500">Enviados</p>
              <p className="text-2xl font-bold text-blue-700 mt-1">{statsGlobais.enviados}</p>
            </div>
          </div>

          {/* Filtros */}
          <PainelFiltros
            filtros={filtrosProdutos}
            onChange={(f) => {
              setFiltrosProdutos(f)
              setPaginaProdutos(1)
            }}
            opcoesStatus={[
              { valor: 'pendente', label: 'Pendente' },
              { valor: 'aprovado', label: 'Aprovado' },
              { valor: 'rejeitado', label: 'Rejeitado' },
              { valor: 'enviado', label: 'Enviado' },
              { valor: 'expirado', label: 'Expirado' },
            ]}
            opcoesCategoria={categoriasDisponiveis}
            busca={busca}
            onBusca={(v) => { setBusca(v); setPaginaProdutos(1) }}
          />

          {/* Grid */}
          <div className="card overflow-hidden">
            {carregandoProdutos ? (
              <div className="p-8 flex items-center justify-center text-gray-500">
                <Loader2 className="w-5 h-5 animate-spin mr-2" /> Carregando produtos...
              </div>
            ) : produtos.length === 0 ? (
              <div className="p-8 text-center text-gray-500">Nenhum produto encontrado</div>
            ) : (
              <div className="p-4 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4 gap-4">
                {produtos.map((produto) => (
                  <CardShopee
                    key={produto.id}
                    modo="produto"
                    produto={produto}
                    onAtualizarStatus={atualizarStatusProduto}
                    atualizando={produtoAtualizando === produto.id}
                  />
                ))}
              </div>
            )}
          </div>

          {/* Paginação */}
          <div className="flex items-center justify-between">
            <p className="text-xs text-gray-500">
              Página {paginaProdutos} · {totalProdutos} produto(s)
            </p>
            <div className="flex gap-2">
              <button
                onClick={() => setPaginaProdutos((p) => Math.max(1, p - 1))}
                className="btn-secundario"
                disabled={paginaProdutos <= 1}
              >
                Anterior
              </button>
              <button
                onClick={() => setPaginaProdutos((p) => p + 1)}
                className="btn-secundario"
                disabled={produtos.length < 20 || paginaProdutos * 20 >= totalProdutos}
              >
                Próxima
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ─────────────────── ABA CAPTADOS ─────────────────── */}
      {abaAtiva === 'captados' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-gray-900 flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-brand-600" /> Produtos Captados dos Grupos
              </h2>
              <p className="text-xs text-gray-500 mt-0.5">
                {totalCaptados} produto(s) detectado(s) automaticamente
              </p>
            </div>
            <button className="btn-secundario" onClick={carregarCaptados}>
              <RefreshCw className="w-4 h-4" /> Atualizar
            </button>
          </div>

          {/* Filtros captados */}
          <PainelFiltros
            filtros={filtrosCaptados}
            onChange={(f) => {
              setFiltrosCaptados(f)
              setPaginaCaptados(1)
            }}
            opcoesStatus={[
              { valor: 'pendente', label: 'Processando' },
              { valor: 'sucesso', label: 'Convertido' },
              { valor: 'erro', label: 'Erro' },
            ]}
            opcoesCategoria={categoriasDisponiveis}
          />

          {/* Grid */}
          {carregandoCaptados ? (
            <div className="py-12 text-center text-gray-500">
              <Loader2 className="w-6 h-6 animate-spin inline mr-2" /> Carregando captados...
            </div>
          ) : captados.length === 0 ? (
            <div className="py-12 text-center text-gray-500 card">
              <Sparkles className="w-8 h-8 mx-auto mb-2 text-gray-300" />
              <p className="font-medium">Nenhum produto captado encontrado</p>
              <p className="text-xs mt-1">
                Ajuste os filtros ou aguarde o monitoramento capturar novos links
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4 gap-4">
              {captados.map((c) => (
                <CardShopee
                  key={c.id}
                  modo="captado"
                  produto={c}
                  onEnviar={enviarCaptado}
                  enviando={enviandoCaptado === c.id}
                />
              ))}
            </div>
          )}

          {/* Paginação captados */}
          <div className="flex items-center justify-between">
            <p className="text-xs text-gray-500">
              Página {paginaCaptados} · {totalCaptados} produto(s)
            </p>
            <div className="flex gap-2">
              <button
                onClick={() => setPaginaCaptados((p) => Math.max(1, p - 1))}
                className="btn-secundario"
                disabled={paginaCaptados <= 1}
              >
                Anterior
              </button>
              <button
                onClick={() => setPaginaCaptados((p) => p + 1)}
                className="btn-secundario"
                disabled={captados.length < 20 || paginaCaptados * 20 >= totalCaptados}
              >
                Próxima
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
