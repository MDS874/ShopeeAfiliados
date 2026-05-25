import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ArrowUpDown,
  BookmarkCheck,
  BookmarkPlus,
  CalendarDays,
  ChevronDown,
  ClipboardList,
  Clock,
  Copy,
  ExternalLink,
  Filter,
  Loader2,
  RefreshCw,
  Search,
  Send,
  ShoppingCart,
  Star,
  Tag,
  TrendingUp,
  X,
} from 'lucide-react'
import toast from 'react-hot-toast'

import { shopeeServico } from '../servicos/shopee'
import { afiliadosServico } from '../servicos/afiliados'
import type {
  CampanhaShopeeResposta,
  ProdutoComAnalisesResposta,
  StatusProdutoShopee,
} from '../tipos'

function formatarMoeda(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return '-'
  return v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })
}

const LABEL_ORIGEM: Record<string, string> = {
  api: 'API automática',
  monitoramento: 'Monitoramento',
  manual: 'Manual',
}

const COR_ORIGEM: Record<string, string> = {
  api: 'bg-blue-100 text-blue-700',
  monitoramento: 'bg-purple-100 text-purple-700',
  manual: 'bg-amber-100 text-amber-700',
}

const COR_STATUS: Record<string, string> = {
  pendente: 'bg-yellow-100 text-yellow-700',
  aprovado: 'bg-green-100 text-green-700',
  rejeitado: 'bg-red-100 text-red-700',
  enviado: 'bg-blue-100 text-blue-700',
}

interface FiltrosState {
  origem: string
  loja: string
  status: string
  categorias: string[]
  comissao_min_pct: string
  comissao_min_brl: string
  data_de: string
  data_ate: string
  ordenar_por: string
  ordem: string
}

const FILTROS_VAZIO: FiltrosState = {
  origem: '',
  loja: '',
  status: '',
  categorias: [],
  comissao_min_pct: '',
  comissao_min_brl: '',
  data_de: '',
  data_ate: '',
  ordenar_por: 'buscado_em',
  ordem: 'desc',
}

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
        : [...selecionados, cat],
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
            <p className="text-xs text-gray-400 px-3 py-2">Nenhuma categoria disponivel</p>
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

function FlyoutFiltros({
  aberto,
  onFechar,
  filtros,
  onChange,
  opcoesCategoria,
}: {
  aberto: boolean
  onFechar: () => void
  filtros: FiltrosState
  onChange: (f: FiltrosState) => void
  opcoesCategoria: string[]
}) {
  const temFiltros = !!(
    filtros.origem ||
    filtros.loja ||
    filtros.status ||
    filtros.categorias.length > 0 ||
    filtros.comissao_min_pct ||
    filtros.comissao_min_brl ||
    filtros.data_de ||
    filtros.data_ate ||
    filtros.ordenar_por !== 'buscado_em' ||
    filtros.ordem !== 'desc'
  )

  if (!aberto) return null

  return (
    <>
      {/* Overlay */}
      <div
        className="fixed inset-0 z-[200] bg-black/30"
        onClick={onFechar}
      />

      {/* Drawer */}
      <div className="fixed right-0 top-0 h-full z-[201] w-80 bg-white shadow-2xl flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200">
          <div className="flex items-center gap-2">
            <Filter className="w-4 h-4 text-brand-600" />
            <span className="font-semibold text-gray-900">Filtros</span>
          </div>
          <button onClick={onFechar} className="p-1.5 hover:bg-gray-100 rounded-lg transition-colors">
            <X className="w-4 h-4 text-gray-500" />
          </button>
        </div>

        {/* Corpo com scroll */}
        <div className="flex-1 overflow-y-auto px-5 py-4 space-y-5">

          <div>
            <label className="label">Origem</label>
            <select
              value={filtros.origem}
              onChange={(e) => onChange({ ...filtros, origem: e.target.value })}
              className="input"
            >
              <option value="">Todas as origens</option>
              <option value="api">API automática</option>
              <option value="monitoramento">Monitoramento</option>
              <option value="manual">Manual</option>
            </select>
          </div>

          <div>
            <label className="label">Loja</label>
            <select
              value={filtros.loja}
              onChange={(e) => onChange({ ...filtros, loja: e.target.value })}
              className="input"
            >
              <option value="">Todas as lojas</option>
              <option value="shopee">Shopee</option>
              <option value="mercado_livre">Mercado Livre</option>
              <option value="amazon">Amazon</option>
            </select>
          </div>

          <div>
            <label className="label">Status</label>
            <select
              value={filtros.status}
              onChange={(e) => onChange({ ...filtros, status: e.target.value })}
              className="input"
            >
              <option value="">Todos</option>
              <option value="pendente">Pendente</option>
              <option value="aprovado">Aprovado</option>
              <option value="rejeitado">Rejeitado</option>
              <option value="enviado">Enviado</option>
            </select>
          </div>

          <div>
            <label className="label">Categorias</label>
            <SeletorCategorias
              opcoes={opcoesCategoria}
              selecionados={filtros.categorias}
              onChange={(cats) => onChange({ ...filtros, categorias: cats })}
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Comissão mín. %</label>
              <input
                type="number"
                placeholder="0"
                value={filtros.comissao_min_pct}
                onChange={(e) => onChange({ ...filtros, comissao_min_pct: e.target.value })}
                className="input"
                min={0}
                max={100}
              />
            </div>
            <div>
              <label className="label">Comissão mín. R$</label>
              <input
                type="number"
                placeholder="0"
                value={filtros.comissao_min_brl}
                onChange={(e) => onChange({ ...filtros, comissao_min_brl: e.target.value })}
                className="input"
                min={0}
              />
            </div>
          </div>

          <div>
            <label className="label flex items-center gap-1.5">
              <CalendarDays className="w-3.5 h-3.5" /> Coleta (de)
            </label>
            <input
              type="date"
              value={filtros.data_de}
              onChange={(e) => onChange({ ...filtros, data_de: e.target.value })}
              className="input"
            />
          </div>
          <div>
            <label className="label flex items-center gap-1.5">
              <CalendarDays className="w-3.5 h-3.5" /> Coleta (até)
            </label>
            <input
              type="date"
              value={filtros.data_ate}
              onChange={(e) => onChange({ ...filtros, data_ate: e.target.value })}
              className="input"
            />
          </div>

          <div>
            <label className="label flex items-center gap-1.5">
              <ArrowUpDown className="w-3.5 h-3.5" /> Ordenar por
            </label>
            <select
              value={filtros.ordenar_por}
              onChange={(e) => onChange({ ...filtros, ordenar_por: e.target.value })}
              className="input"
            >
              <option value="buscado_em">Data de coleta</option>
              <option value="comissao">Comissão %</option>
              <option value="preco">Preço</option>
              <option value="avaliacao">Avaliação</option>
            </select>
          </div>

          <div>
            <label className="label">Ordem</label>
            <select
              value={filtros.ordem}
              onChange={(e) => onChange({ ...filtros, ordem: e.target.value })}
              className="input"
            >
              <option value="desc">Maior primeiro</option>
              <option value="asc">Menor primeiro</option>
            </select>
          </div>
        </div>

        {/* Rodapé */}
        <div className="px-5 py-4 border-t border-gray-200 flex gap-3">
          <button
            onClick={() => onChange(FILTROS_VAZIO)}
            disabled={!temFiltros}
            className="flex-1 btn-secundario disabled:opacity-40"
          >
            Restaurar
          </button>
          <button onClick={onFechar} className="flex-1 btn-primario">
            Aplicar
          </button>
        </div>
      </div>
    </>
  )
}

function CardOferta({
  produto,
  onAtualizarStatus,
  atualizando,
}: {
  produto: ProdutoComAnalisesResposta
  onAtualizarStatus: (id: string, status: StatusProdutoShopee) => Promise<void>
  atualizando: boolean
}) {
  const [imagemCarregada, setImagemCarregada] = useState(false)
  const [enviandoGrupo, setEnviandoGrupo] = useState(false)
  const [reanalisando, setReanalisando] = useState(false)
  const [mostrandoAnalises, setMostrandoAnalises] = useState(false)
  const [modalEnvioAberto, setModalEnvioAberto] = useState(false)
  const [campanhas, setCampanhas] = useState<CampanhaShopeeResposta[]>([])
  const [carregandoCampanhas, setCarregandoCampanhas] = useState(false)
  const [campanhaSelecionada, setCampanhaSelecionada] = useState<string>('')
  const [copiandoLink, setCopiandoLink] = useState(false)

  const noCatalogo = produto.status === 'aprovado'
  const diasParaExpirar = produto.expira_em
    ? Math.ceil((new Date(produto.expira_em).getTime() - Date.now()) / 86_400_000)
    : null
  const expirado = diasParaExpirar !== null && diasParaExpirar < 0

  async function toggleCatalogo() {
    if (expirado || atualizando) return
    const novoStatus: StatusProdutoShopee = noCatalogo ? 'rejeitado' : 'aprovado'
    await onAtualizarStatus(produto.id, novoStatus)
  }

  async function copiarLink() {
    if (!produto.shopee_product_id) return
    setCopiandoLink(true)
    try {
      const resp = await afiliadosServico.obterLinkAfiliadoShopee(produto.shopee_product_id)
      if (!resp.dados) throw new Error('Resposta vazia')
      await navigator.clipboard.writeText(resp.dados.link)
      toast.success('Link copiado!')
    } catch (e: any) {
      const detail = e.response?.data?.detail
      if (detail?.includes('credenciais')) {
        toast.error('Configure suas credenciais Shopee em Configurações.')
      } else {
        toast.error(detail || 'Falha ao gerar link de afiliado')
      }
    } finally {
      setCopiandoLink(false)
    }
  }

  async function reanalisar() {
    setReanalisando(true)
    try {
      await shopeeServico.reanalisarProduto(produto.id)
      toast.success('Reanálise iniciada! Aguarde alguns instantes.')
    } catch (e: any) {
      toast.error(e.response?.data?.detail || 'Falha ao iniciar reanálise')
    } finally {
      setReanalisando(false)
    }
  }

  async function abrirModalEnvio() {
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
    if (!campanhaSelecionada) return
    setEnviandoGrupo(true)
    try {
      const resultado = await shopeeServico.enviarManual(produto.id, campanhaSelecionada)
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

  const comissaoValor =
    produto.valor_comissao ??
    (produto.preco_com_desconto * produto.percentual_comissao) / 100

  const origemLabel = (LABEL_ORIGEM as any)[produto.origem] ?? produto.origem
  const origemCor = (COR_ORIGEM as any)[produto.origem] ?? 'bg-gray-100 text-gray-600'
  const statusCor = (COR_STATUS as any)[produto.status] ?? 'bg-gray-100 text-gray-600'
  const statusLabel = produto.status.charAt(0).toUpperCase() + produto.status.slice(1)

  return (
    <div className="bg-white rounded-lg border border-gray-200 overflow-hidden hover:shadow-lg transition-shadow flex flex-col">
      <div className="relative h-44 bg-gray-100 shrink-0">
        {produto.url_imagem ? (
          <img
            src={produto.url_imagem}
            alt={produto.nome}
            className={`w-full h-full object-cover transition-opacity ${imagemCarregada ? 'opacity-100' : 'opacity-0'}`}
            onLoad={() => setImagemCarregada(true)}
            onError={() => setImagemCarregada(false)}
          />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-gray-400 text-xs">Sem imagem</div>
        )}

        <div className="absolute top-2 left-2 flex flex-col gap-1">
          {produto.percentual_desconto != null && produto.percentual_desconto > 0 && (
            <span className="px-2 py-0.5 bg-orange-500 text-white text-xs font-bold rounded">
              -{produto.percentual_desconto.toFixed(0)}%
            </span>
          )}
          {noCatalogo && (
            <span className="px-2 py-0.5 bg-green-500/90 text-white text-xs font-semibold rounded">No catalogo</span>
          )}
          {diasParaExpirar !== null && diasParaExpirar >= 0 && diasParaExpirar <= 30 && (
            <span className={`px-2 py-0.5 text-white text-xs font-semibold rounded flex items-center gap-1 ${diasParaExpirar <= 3 ? 'bg-red-500' : 'bg-yellow-500'}`}>
              <Clock className="w-3 h-3" />
              {diasParaExpirar === 0 ? 'Expira hoje' : `${diasParaExpirar}d`}
            </span>
          )}
        </div>

        <div className="absolute top-2 right-2">
          <span className="px-2 py-0.5 bg-white/90 text-gray-700 text-xs font-semibold rounded shadow-sm">Shopee</span>
        </div>
      </div>

      <div className="p-3 space-y-2 flex-1">
        <h3 className="text-sm font-medium text-gray-900 line-clamp-2 leading-tight">{produto.nome}</h3>

        <div className="flex flex-wrap gap-1">
          <span className={`px-2 py-0.5 text-xs font-medium rounded ${origemCor}`}>{origemLabel}</span>
          <span className={`px-2 py-0.5 text-xs font-medium rounded ${statusCor}`}>{statusLabel}</span>
        </div>

        {produto.tags && produto.tags.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {produto.tags.slice(0, 3).map((tag, i) => (
              <span key={i} className="px-1.5 py-0.5 bg-brand-50 text-brand-700 text-xs rounded">{tag}</span>
            ))}
          </div>
        )}

        <div className="flex items-start justify-between gap-2">
          <div className="space-y-0.5">
            <div className="flex items-center gap-1 text-green-600">
              <TrendingUp className="w-3.5 h-3.5" />
              <span className="text-xs font-semibold">{produto.percentual_comissao.toFixed(1)}% comissao</span>
            </div>
            <p className="text-xs text-green-600">+{formatarMoeda(comissaoValor)} por venda</p>
          </div>
          <div className="text-right">
            <p className="text-lg font-bold text-brand-600">{formatarMoeda(produto.preco_com_desconto)}</p>
            {produto.preco_original != null && produto.preco_original > produto.preco_com_desconto && (
              <p className="text-xs text-gray-500 line-through">{formatarMoeda(produto.preco_original)}</p>
            )}
          </div>
        </div>

        <div className="flex items-center gap-3 text-xs text-gray-600">
          {produto.avaliacao != null && (
            <div className="flex items-center gap-1">
              <Star className="w-3.5 h-3.5 fill-yellow-400 text-yellow-400" />
              <span>{produto.avaliacao.toFixed(1)}</span>
            </div>
          )}
          {produto.quantidade_vendida != null && (
            <div className="flex items-center gap-1">
              <ShoppingCart className="w-3.5 h-3.5" />
              <span>{produto.quantidade_vendida.toLocaleString('pt-BR')}</span>
            </div>
          )}
          {produto.categoria && (
            <div className="ml-auto max-w-28 truncate text-right text-gray-500">{produto.categoria}</div>
          )}
        </div>
      </div>

      <div className="border-t border-gray-200 p-2 flex items-center gap-2 shrink-0">
        {expirado ? (
          <button disabled className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-red-500/15 text-red-700 text-xs font-medium rounded cursor-not-allowed opacity-60">
            <Clock className="w-4 h-4" /> Oferta expirada
          </button>
        ) : noCatalogo ? (
          <>
            <button
              onClick={toggleCatalogo}
              disabled={atualizando}
              className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-green-500/15 text-green-700 hover:bg-red-500/15 hover:text-red-700 text-xs font-medium rounded transition-colors disabled:opacity-50"
            >
              <BookmarkCheck className="w-4 h-4" /> No catalogo
            </button>
            <button
              onClick={abrirModalEnvio}
              disabled={enviandoGrupo || carregandoCampanhas}
              className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-blue-500/15 text-blue-700 hover:bg-blue-500/30 text-xs font-medium rounded transition-colors disabled:opacity-50"
            >
              {(enviandoGrupo || carregandoCampanhas) ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              Enviar
            </button>
          </>
        ) : (
          <button
            onClick={toggleCatalogo}
            disabled={atualizando}
            className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-brand-50 text-brand-700 hover:bg-brand-100 text-xs font-medium rounded transition-colors disabled:opacity-50"
          >
            <BookmarkPlus className="w-4 h-4" /> Adicionar ao catalogo
          </button>
        )}

        {produto.shopee_product_id && (
          <button
            onClick={copiarLink}
            disabled={copiandoLink}
            className="p-2 hover:bg-gray-100 rounded transition-colors disabled:opacity-50"
            title="Copiar link de afiliado"
          >
            {copiandoLink
              ? <Loader2 className="w-4 h-4 text-gray-600 animate-spin" />
              : <Copy className="w-4 h-4 text-gray-600" />}
          </button>
        )}

        {produto.link_afiliado && (
          <a href={produto.link_afiliado} target="_blank" rel="noreferrer" className="p-2 hover:bg-gray-100 rounded transition-colors" title="Ver na loja">
            <ExternalLink className="w-4 h-4 text-gray-600" />
          </a>
        )}

        <button
          onClick={reanalisar}
          disabled={reanalisando}
          className="p-2 hover:bg-gray-100 rounded transition-colors disabled:opacity-50"
          title="Reanalisar produto"
        >
          {reanalisando ? <Loader2 className="w-4 h-4 text-gray-600 animate-spin" /> : <RefreshCw className="w-4 h-4 text-gray-600" />}
        </button>

        <button
          onClick={() => setMostrandoAnalises(true)}
          className="p-2 hover:bg-gray-100 rounded transition-colors relative"
          title="Ver análises"
        >
          <ClipboardList className="w-4 h-4 text-gray-600" />
          {produto.total_analises > 0 && (
            <span className="absolute -top-1 -right-1 text-[10px] font-bold leading-none bg-brand-600 text-white rounded-full w-4 h-4 flex items-center justify-center">
              {produto.total_analises}
            </span>
          )}
        </button>
      </div>

      {/* Modal: Seleção de campanha para envio manual */}
      {modalEnvioAberto && (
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
                <p className="text-xs text-gray-500 mt-0.5 line-clamp-1">{produto.nome}</p>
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

      {mostrandoAnalises && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50"
          onClick={() => setMostrandoAnalises(false)}
        >
          <div
            className="bg-white rounded-xl shadow-2xl w-full max-w-lg max-h-[80vh] flex flex-col"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200">
              <div>
                <h2 className="font-semibold text-gray-900 text-sm line-clamp-1">{produto.nome}</h2>
                <p className="text-xs text-gray-500 mt-0.5">
                  {produto.total_analises} análise(s) · {produto.analises_relevantes} relevante(s)
                </p>
              </div>
              <button onClick={() => setMostrandoAnalises(false)} className="p-1.5 hover:bg-gray-100 rounded-lg">
                <X className="w-4 h-4 text-gray-500" />
              </button>
            </div>

            <div className="overflow-y-auto flex-1 divide-y divide-gray-100">
              {produto.analises.length === 0 ? (
                <p className="text-sm text-gray-400 text-center py-10">Nenhuma análise disponível</p>
              ) : (
                produto.analises.map((analise) => (
                  <div key={analise.id} className="px-5 py-3 flex gap-3">
                    <div className="shrink-0 mt-0.5">
                      <span
                        className={`inline-flex items-center justify-center w-7 h-7 rounded-full text-xs font-bold ${
                          analise.relevante
                            ? 'bg-green-100 text-green-700'
                            : 'bg-red-100 text-red-600'
                        }`}
                      >
                        {analise.pontuacao_relevancia.toFixed(0)}
                      </span>
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="text-xs font-semibold text-gray-800">{analise.persona_nome}</p>
                      {analise.justificativa && (
                        <p className="text-xs text-gray-500 mt-0.5 leading-relaxed">{analise.justificativa}</p>
                      )}
                    </div>
                    <span
                      className={`shrink-0 self-start px-2 py-0.5 text-[10px] font-semibold rounded ${
                        analise.relevante ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-600'
                      }`}
                    >
                      {analise.relevante ? 'Aprovado' : 'Rejeitado'}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default function PaginaOfertas() {
  const [produtos, setProdutos] = useState<ProdutoComAnalisesResposta[]>([])
  const [total, setTotal] = useState(0)
  const [pagina, setPagina] = useState(1)
  const [carregando, setCarregando] = useState(true)
  const [produtoAtualizando, setProdutoAtualizando] = useState<string | null>(null)

  const [busca, setBusca] = useState('')
  const [buscaDebounced, setBuscaDebounced] = useState('')
  const [filtros, setFiltros] = useState<FiltrosState>(FILTROS_VAZIO)
  const [categoriasDisponiveis, setCategoriasDisponiveis] = useState<string[]>([])
  const [stats, setStats] = useState({ total: 0, aprovados: 0, pendentes: 0, enviados: 0 })
  const [filtrosAbertos, setFiltrosAbertos] = useState(false)

  useEffect(() => {
    const t = setTimeout(() => { setBuscaDebounced(busca); setPagina(1) }, 400)
    return () => clearTimeout(t)
  }, [busca])

  useEffect(() => {
    shopeeServico.listarCategorias().then(setCategoriasDisponiveis).catch(() => {})
    shopeeServico.listarStats().then((s) => setStats({ total: s.total, aprovados: s.aprovados, pendentes: s.pendentes, enviados: s.enviados })).catch(() => {})
  }, [])

  const carregarProdutos = useCallback(async () => {
    setCarregando(true)
    try {
      const resposta = await shopeeServico.listarProdutosComAnalises({
        pagina,
        por_pagina: 24,
        status: (filtros.status as StatusProdutoShopee) || undefined,
        busca: buscaDebounced || undefined,
        categorias: filtros.categorias.length ? filtros.categorias : undefined,
        comissao_min_pct: filtros.comissao_min_pct ? Number(filtros.comissao_min_pct) : undefined,
        comissao_min_brl: filtros.comissao_min_brl ? Number(filtros.comissao_min_brl) : undefined,
        origem: filtros.origem || undefined,
        data_de: filtros.data_de || undefined,
        data_ate: filtros.data_ate || undefined,
        ordenar_por: filtros.ordenar_por || undefined,
        ordem: filtros.ordem || undefined,
      })
      setProdutos(resposta.itens)
      setTotal(resposta.total)
    } catch {
      toast.error('Nao foi possivel carregar as ofertas')
    } finally {
      setCarregando(false)
    }
  }, [pagina, filtros, buscaDebounced])

  useEffect(() => { carregarProdutos() }, [carregarProdutos])

  async function atualizarStatusProduto(id: string, novoStatus: StatusProdutoShopee) {
    setProdutoAtualizando(id)
    try {
      await shopeeServico.atualizarStatusProduto(id, novoStatus)
      setProdutos((prev) => prev.map((p) => (p.id === id ? { ...p, status: novoStatus } : p)))
      toast.success(novoStatus === 'aprovado' ? 'Adicionado ao catalogo!' : 'Removido do catalogo')
    } catch {
      toast.error('Falha ao atualizar status')
    } finally {
      setProdutoAtualizando(null)
    }
  }

  const POR_PAGINA = 24
  const totalPaginas = Math.ceil(total / POR_PAGINA)

  return (
    <div>
      <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <Tag className="w-5 h-5 text-brand-600" />
          <div>
            <h1 className="text-lg font-bold text-gray-900">Ofertas</h1>
            <p className="text-sm text-gray-500">Todos os produtos armazenados na plataforma</p>
          </div>
        </div>
      </div>
      <div className="p-8 space-y-6">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Total', valor: stats.total, cor: 'text-gray-900' },
          { label: 'Aprovados', valor: stats.aprovados, cor: 'text-green-700' },
          { label: 'Pendentes', valor: stats.pendentes, cor: 'text-amber-700' },
          { label: 'Enviados', valor: stats.enviados, cor: 'text-blue-700' },
        ].map(({ label, valor, cor }) => (
          <div key={label} className="card p-4">
            <p className="text-xs text-gray-500">{label}</p>
            <p className={`text-2xl font-bold mt-1 ${cor}`}>{valor}</p>
          </div>
        ))}
      </div>

      {/* Barra de busca + botão filtros */}
      <div className="flex items-center gap-3">
        <div className="relative flex-1 max-w-sm">
          <Search className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={busca}
            onChange={(e) => { setBusca(e.target.value); setPagina(1) }}
            placeholder="Buscar por nome..."
            className="input pl-9 w-full"
          />
        </div>
        <button
          onClick={() => setFiltrosAbertos(true)}
          className="btn-secundario flex items-center gap-2 relative"
        >
          <Filter className="w-4 h-4" />
          Filtros
          {(filtros.origem || filtros.loja || filtros.status || filtros.categorias.length > 0 ||
            filtros.comissao_min_pct || filtros.comissao_min_brl || filtros.data_de || filtros.data_ate ||
            filtros.ordenar_por !== 'buscado_em' || filtros.ordem !== 'desc') && (
            <span className="w-2 h-2 rounded-full bg-brand-500 absolute -top-1 -right-1" />
          )}
        </button>
      </div>

      <FlyoutFiltros
        aberto={filtrosAbertos}
        onFechar={() => setFiltrosAbertos(false)}
        filtros={filtros}
        onChange={(f) => { setFiltros(f); setPagina(1) }}
        opcoesCategoria={categoriasDisponiveis}
      />

      {carregando ? (
        <div className="py-16 flex items-center justify-center text-gray-500">
          <Loader2 className="w-6 h-6 animate-spin mr-2" /> Carregando ofertas...
        </div>
      ) : produtos.length === 0 ? (
        <div className="card p-16 text-center text-gray-500">
          <p className="text-lg font-medium">Nenhuma oferta encontrada</p>
          <p className="text-sm mt-1">Tente ajustar os filtros ou aguarde a proxima coleta automatica.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4 gap-4">
          {produtos.map((produto) => (
            <CardOferta
              key={produto.id}
              produto={produto}
              onAtualizarStatus={atualizarStatusProduto}
              atualizando={produtoAtualizando === produto.id}
            />
          ))}
        </div>
      )}

      {!carregando && total > 0 && (
        <div className="flex items-center justify-between">
          <p className="text-xs text-gray-500">
            {(pagina - 1) * POR_PAGINA + 1}-{Math.min(pagina * POR_PAGINA, total)} de {total} produto(s)
          </p>
          <div className="flex gap-2">
            <button onClick={() => setPagina((p) => Math.max(1, p - 1))} disabled={pagina <= 1} className="btn-secundario">Anterior</button>
            <span className="flex items-center px-3 text-sm text-gray-600">{pagina} / {totalPaginas || 1}</span>
            <button onClick={() => setPagina((p) => p + 1)} disabled={pagina >= totalPaginas} className="btn-secundario">Proxima</button>
          </div>
        </div>
      )}
      </div>
    </div>
  )
}
