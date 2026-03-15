/**
 * Página de Ofertas — visualização das ofertas coletadas pelo scraper.
 * Permite filtrar, ordenar, ver estatísticas e disparar scraping manual.
 */
import { useEffect, useState, useCallback } from 'react'
import {
  Search,
  Loader2,
  AlertCircle,
  ExternalLink,
  Star,
  TrendingDown,
  Package,
  Play,
  RefreshCw,
  ShoppingCart,
  BarChart3,
  Clock,
  Filter,
  ChevronLeft,
  ChevronRight,
  Image as ImageIcon,
} from 'lucide-react'
import { ofertasServico } from '../servicos/ofertas'
import type { OfertaResposta, OfertasStats } from '../tipos'
import toast from 'react-hot-toast'

const MARKETPLACES = [
  { value: '', label: 'Todos' },
  { value: 'ml', label: 'Mercado Livre' },
  { value: 'amazon', label: 'Amazon' },
  { value: 'shopee', label: 'Shopee' },
]

const ORDENACOES = [
  { value: 'recente', label: 'Mais recentes' },
  { value: 'desconto', label: 'Maior desconto' },
  { value: 'preco_asc', label: 'Menor preço' },
  { value: 'preco_desc', label: 'Maior preço' },
  { value: 'avaliacao', label: 'Melhor avaliação' },
]

function formatarPreco(valor: number): string {
  return valor.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })
}

function formatarData(iso: string): string {
  return new Date(iso).toLocaleString('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    year: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function BadgeMarketplace({ marketplace }: { marketplace: string }) {
  const cores: Record<string, string> = {
    ml: 'bg-yellow-100 text-yellow-800',
    amazon: 'bg-orange-100 text-orange-800',
    shopee: 'bg-red-100 text-red-800',
  }
  const nomes: Record<string, string> = {
    ml: 'Mercado Livre',
    amazon: 'Amazon',
    shopee: 'Shopee',
  }
  return (
    <span className={`text-[10px] font-medium px-2 py-0.5 rounded-full ${cores[marketplace] ?? 'bg-gray-100 text-gray-600'}`}>
      {nomes[marketplace] ?? marketplace}
    </span>
  )
}

function ImagemOferta({ src, alt }: { src: string | null; alt: string }) {
  const [erro, setErro] = useState(false)
  const [carregando, setCarregando] = useState(!!src)

  if (!src || erro) {
    return (
      <div className="flex flex-col items-center justify-center text-gray-300 w-full h-full">
        <ImageIcon className="w-10 h-10" />
        <span className="text-xs mt-1">Sem imagem</span>
      </div>
    )
  }

  return (
    <>
      {carregando && (
        <div className="absolute inset-0 flex items-center justify-center">
          <Loader2 className="w-6 h-6 text-gray-300 animate-spin" />
        </div>
      )}
      <img
        src={src}
        alt={alt}
        className={`w-full h-full object-contain p-2 transition-opacity ${carregando ? 'opacity-0' : 'opacity-100'}`}
        referrerPolicy="no-referrer"
        loading="lazy"
        onLoad={() => setCarregando(false)}
        onError={() => { setErro(true); setCarregando(false) }}
      />
    </>
  )
}

export default function PaginaOfertas() {
  // ── State ──
  const [ofertas, setOfertas] = useState<OfertaResposta[]>([])
  const [total, setTotal] = useState(0)
  const [totalPaginas, setTotalPaginas] = useState(0)
  const [pagina, setPagina] = useState(1)
  const [carregando, setCarregando] = useState(true)
  const [erro, setErro] = useState<string | null>(null)

  const [stats, setStats] = useState<OfertasStats | null>(null)
  const [carregandoStats, setCarregandoStats] = useState(true)

  // Filtros
  const [marketplace, setMarketplace] = useState('')
  const [busca, setBusca] = useState('')
  const [buscaInput, setBuscaInput] = useState('')
  const [desconto_min, setDescontoMin] = useState<number | undefined>(undefined)
  const [ordenar, setOrdenar] = useState('recente')
  const [filtrosAbertos, setFiltrosAbertos] = useState(false)

  // Scraper
  const [executandoScraper, setExecutandoScraper] = useState(false)

  // ── Carregar ofertas ──
  const carregar = useCallback(async () => {
    setCarregando(true)
    setErro(null)
    try {
      const resp = await ofertasServico.listarTodas({
        pagina,
        por_pagina: 20,
        marketplace: marketplace || undefined,
        busca: busca || undefined,
        desconto_min,
        ordenar,
      })
      setOfertas(resp.itens)
      setTotal(resp.total)
      setTotalPaginas(resp.total_paginas)
    } catch (e: unknown) {
      setErro(e instanceof Error ? e.message : 'Erro ao carregar ofertas')
    } finally {
      setCarregando(false)
    }
  }, [pagina, marketplace, busca, desconto_min, ordenar])

  // ── Carregar stats ──
  const carregarStats = useCallback(async () => {
    setCarregandoStats(true)
    try {
      const s = await ofertasServico.obterStats()
      setStats(s)
    } catch {
      // silent — stats are non-critical
    } finally {
      setCarregandoStats(false)
    }
  }, [])

  useEffect(() => { carregar() }, [carregar])
  useEffect(() => { carregarStats() }, [carregarStats])

  // ── Executar scraper manual ──
  async function executarScraper() {
    setExecutandoScraper(true)
    try {
      const resultado = await ofertasServico.executarScraper({
        marketplace: 'ml',
        limite: 20,
      })
      toast.success(
        `Scraping concluído! ${resultado.ofertas_coletadas} coletadas, ${resultado.ofertas_salvas} salvas.`,
      )
      // Recarregar dados
      carregar()
      carregarStats()
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : 'Erro ao executar scraper'
      if (typeof e === 'object' && e !== null && 'response' in e) {
        const axiosErr = e as { response?: { data?: { detail?: string } } }
        toast.error(axiosErr.response?.data?.detail ?? msg)
      } else {
        toast.error(msg)
      }
    } finally {
      setExecutandoScraper(false)
    }
  }

  // ── Busca com debounce via Enter ──
  function handleBuscaKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'Enter') {
      setBusca(buscaInput)
      setPagina(1)
    }
  }

  function aplicarFiltros() {
    setBusca(buscaInput)
    setPagina(1)
  }

  // ── Render ──
  return (
    <div className="p-8">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Ofertas</h1>
          <p className="text-sm text-gray-500 mt-1">
            Ofertas coletadas pelo scraper de marketplaces
          </p>
        </div>
        <button
          onClick={executarScraper}
          disabled={executandoScraper}
          className="btn-primario"
        >
          {executandoScraper ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin" />
              Coletando...
            </>
          ) : (
            <>
              <Play className="w-4 h-4" />
              Executar Scraper ML
            </>
          )}
        </button>
      </div>

      {/* Stats Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <div className="card p-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-brand-50 flex items-center justify-center">
              <Package className="w-5 h-5 text-brand-600" />
            </div>
            <div>
              <p className="text-xs text-gray-500">Total de Ofertas</p>
              <p className="text-xl font-bold text-gray-900">
                {carregandoStats ? '...' : stats?.total_ofertas ?? 0}
              </p>
            </div>
          </div>
        </div>

        <div className="card p-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-green-50 flex items-center justify-center">
              <TrendingDown className="w-5 h-5 text-green-600" />
            </div>
            <div>
              <p className="text-xs text-gray-500">Desconto Médio</p>
              <p className="text-xl font-bold text-gray-900">
                {carregandoStats ? '...' : `${stats?.desconto_medio ?? 0}%`}
              </p>
            </div>
          </div>
        </div>

        <div className="card p-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-amber-50 flex items-center justify-center">
              <BarChart3 className="w-5 h-5 text-amber-600" />
            </div>
            <div>
              <p className="text-xs text-gray-500">Maior Desconto</p>
              <p className="text-xl font-bold text-gray-900">
                {carregandoStats ? '...' : `${stats?.maior_desconto ?? 0}%`}
              </p>
            </div>
          </div>
        </div>

        <div className="card p-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-purple-50 flex items-center justify-center">
              <Clock className="w-5 h-5 text-purple-600" />
            </div>
            <div>
              <p className="text-xs text-gray-500">Último Scraping</p>
              <p className="text-sm font-semibold text-gray-900">
                {carregandoStats ? '...' : stats?.ultimo_scraping ? formatarData(stats.ultimo_scraping) : 'Nunca'}
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* Filtros */}
      <div className="card p-4 mb-6">
        <div className="flex items-center gap-3 flex-wrap">
          {/* Busca */}
          <div className="relative flex-1 min-w-[200px]">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
            <input
              type="text"
              placeholder="Buscar por título..."
              value={buscaInput}
              onChange={(e) => setBuscaInput(e.target.value)}
              onKeyDown={handleBuscaKeyDown}
              className="w-full pl-9 pr-3 py-2 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500 focus:border-brand-500"
            />
          </div>

          {/* Marketplace */}
          <select
            value={marketplace}
            onChange={(e) => { setMarketplace(e.target.value); setPagina(1) }}
            className="text-sm border border-gray-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-brand-500"
          >
            {MARKETPLACES.map((m) => (
              <option key={m.value} value={m.value}>{m.label}</option>
            ))}
          </select>

          {/* Ordenação */}
          <select
            value={ordenar}
            onChange={(e) => { setOrdenar(e.target.value); setPagina(1) }}
            className="text-sm border border-gray-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-brand-500"
          >
            {ORDENACOES.map((o) => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>

          {/* Toggle filtros avançados */}
          <button
            onClick={() => setFiltrosAbertos(!filtrosAbertos)}
            className={`flex items-center gap-1.5 text-sm px-3 py-2 rounded-lg border transition-colors ${
              filtrosAbertos
                ? 'border-brand-300 bg-brand-50 text-brand-700'
                : 'border-gray-300 text-gray-600 hover:bg-gray-50'
            }`}
          >
            <Filter className="w-4 h-4" />
            Filtros
          </button>

          {/* Botão buscar */}
          <button onClick={aplicarFiltros} className="btn-primario text-sm py-2">
            <Search className="w-4 h-4" />
            Buscar
          </button>

          {/* Reload */}
          <button
            onClick={() => { carregar(); carregarStats() }}
            className="p-2 rounded-lg border border-gray-300 text-gray-600 hover:bg-gray-50 transition-colors"
            title="Recarregar"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>

        {/* Filtros avançados */}
        {filtrosAbertos && (
          <div className="mt-3 pt-3 border-t border-gray-200 flex items-center gap-4">
            <div>
              <label className="block text-xs font-medium text-gray-600 mb-1">Desconto mínimo (%)</label>
              <input
                type="number"
                min={0}
                max={100}
                value={desconto_min ?? ''}
                onChange={(e) => setDescontoMin(e.target.value ? Number(e.target.value) : undefined)}
                placeholder="Ex: 20"
                className="w-28 text-sm border border-gray-300 rounded-lg px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-500"
              />
            </div>
          </div>
        )}
      </div>

      {/* Loading */}
      {carregando && ofertas.length === 0 && (
        <div className="flex items-center justify-center min-h-[300px]">
          <Loader2 className="w-8 h-8 animate-spin text-brand-600" />
        </div>
      )}

      {/* Erro */}
      {erro && (
        <div className="flex flex-col items-center justify-center min-h-[300px] gap-3">
          <AlertCircle className="w-10 h-10 text-red-400" />
          <p className="text-sm text-red-600">{erro}</p>
          <button onClick={carregar} className="btn-primario text-sm">
            Tentar novamente
          </button>
        </div>
      )}

      {/* Empty */}
      {!carregando && !erro && ofertas.length === 0 && (
        <div className="card">
          <div className="card-body flex flex-col items-center justify-center py-16 text-center">
            <div className="w-12 h-12 bg-brand-50 rounded-full flex items-center justify-center mb-4">
              <ShoppingCart className="w-6 h-6 text-brand-600" />
            </div>
            <h3 className="text-sm font-semibold text-gray-900 mb-1">Nenhuma oferta encontrada</h3>
            <p className="text-sm text-gray-500 max-w-xs">
              Execute o scraper para coletar ofertas dos marketplaces.
            </p>
            <button
              onClick={executarScraper}
              disabled={executandoScraper}
              className="btn-primario mt-4 text-sm"
            >
              {executandoScraper ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Coletando...
                </>
              ) : (
                <>
                  <Play className="w-4 h-4" />
                  Executar Scraper
                </>
              )}
            </button>
          </div>
        </div>
      )}

      {/* Grid de Ofertas */}
      {!carregando && !erro && ofertas.length > 0 && (
        <>
          <div className="text-xs text-gray-500 mb-3">
            Mostrando {ofertas.length} de {total} ofertas
            {carregando && <Loader2 className="inline w-3 h-3 animate-spin ml-2" />}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 gap-4">
            {ofertas.map((oferta) => (
              <div
                key={oferta.id}
                className="card overflow-hidden transition-shadow hover:shadow-md"
              >
                {/* Imagem */}
                <div className="relative h-48 bg-gray-100 flex items-center justify-center">
                  <ImagemOferta src={oferta.url_imagem} alt={oferta.titulo} />

                  {/* Badge desconto */}
                  {oferta.percentual_desconto && oferta.percentual_desconto >= 10 && (
                    <span className="absolute top-2 right-2 bg-red-500 text-white text-xs font-bold px-2 py-0.5 rounded-full">
                      -{Math.round(oferta.percentual_desconto)}%
                    </span>
                  )}

                  {/* Badge marketplace */}
                  <div className="absolute top-2 left-2">
                    <BadgeMarketplace marketplace={oferta.marketplace} />
                  </div>
                </div>

                {/* Conteúdo */}
                <div className="p-4">
                  <h3 className="text-sm font-medium text-gray-900 line-clamp-2 mb-2 min-h-[40px]">
                    {oferta.titulo}
                  </h3>

                  {/* Categorias */}
                  {oferta.categorias && oferta.categorias.length > 0 && (
                    <div className="flex flex-wrap gap-1 mb-2">
                      {oferta.categorias.slice(0, 2).map((cat) => (
                        <span
                          key={cat}
                          className="text-[10px] px-1.5 py-0.5 bg-gray-100 text-gray-500 rounded"
                        >
                          {cat}
                        </span>
                      ))}
                      {oferta.categorias.length > 2 && (
                        <span className="text-[10px] text-gray-400">
                          +{oferta.categorias.length - 2}
                        </span>
                      )}
                    </div>
                  )}

                  {/* Preço */}
                  <div className="mb-2">
                    <div className="flex items-baseline gap-2">
                      <span className="text-lg font-bold text-green-600">
                        {formatarPreco(oferta.preco_atual)}
                      </span>
                      {oferta.preco_original && oferta.preco_original > oferta.preco_atual && (
                        <span className="text-xs text-gray-400 line-through">
                          {formatarPreco(oferta.preco_original)}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Avaliação e vendas */}
                  <div className="flex items-center gap-3 text-xs text-gray-500 mb-3">
                    {oferta.nota_media != null && (
                      <span className="flex items-center gap-0.5">
                        <Star className="w-3 h-3 text-yellow-400 fill-yellow-400" />
                        {oferta.nota_media.toFixed(1)}
                        {oferta.quantidade_avaliacoes != null && (
                          <span className="text-gray-400">
                            ({oferta.quantidade_avaliacoes.toLocaleString('pt-BR')})
                          </span>
                        )}
                      </span>
                    )}
                    {oferta.quantidade_vendas != null && oferta.quantidade_vendas > 0 && (
                      <span className="flex items-center gap-0.5">
                        <ShoppingCart className="w-3 h-3" />
                        {oferta.quantidade_vendas.toLocaleString('pt-BR')} vendas
                      </span>
                    )}
                  </div>

                  {/* Rodapé do card */}
                  <div className="flex items-center justify-between pt-3 border-t border-gray-100">
                    <span className="text-[10px] text-gray-400">
                      {formatarData(oferta.capturado_em)}
                    </span>
                    <a
                      href={oferta.url_produto}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-xs text-brand-600 hover:text-brand-700 flex items-center gap-0.5"
                    >
                      Ver oferta <ExternalLink className="w-3 h-3" />
                    </a>
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Paginação */}
          {totalPaginas > 1 && (
            <div className="flex items-center justify-center gap-2 mt-6">
              <button
                onClick={() => setPagina((p) => Math.max(1, p - 1))}
                disabled={pagina <= 1}
                className="p-2 rounded-lg border border-gray-300 text-gray-600 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>

              <div className="flex gap-1">
                {Array.from({ length: Math.min(totalPaginas, 7) }, (_, i) => {
                  let pg: number
                  if (totalPaginas <= 7) {
                    pg = i + 1
                  } else if (pagina <= 4) {
                    pg = i + 1
                  } else if (pagina >= totalPaginas - 3) {
                    pg = totalPaginas - 6 + i
                  } else {
                    pg = pagina - 3 + i
                  }
                  return (
                    <button
                      key={pg}
                      onClick={() => setPagina(pg)}
                      className={`w-8 h-8 rounded-lg text-sm transition-colors ${
                        pg === pagina
                          ? 'bg-brand-600 text-white font-medium'
                          : 'border border-gray-300 text-gray-600 hover:bg-gray-50'
                      }`}
                    >
                      {pg}
                    </button>
                  )
                })}
              </div>

              <button
                onClick={() => setPagina((p) => Math.min(totalPaginas, p + 1))}
                disabled={pagina >= totalPaginas}
                className="p-2 rounded-lg border border-gray-300 text-gray-600 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                <ChevronRight className="w-4 h-4" />
              </button>

              <span className="text-xs text-gray-400 ml-2">
                Página {pagina} de {totalPaginas}
              </span>
            </div>
          )}
        </>
      )}
    </div>
  )
}
