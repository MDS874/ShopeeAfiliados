/**
 * Página de Personas — CRUD completo integrado com API /personas.
 * Lista, cria, edita e desativa personas.
 */
import { useEffect, useState, useCallback } from 'react'
import {
  Plus,
  Bot,
  Loader2,
  AlertCircle,
  Pencil,
  Trash2,
  X,
  MessageSquare,
  ChevronRight,
  HelpCircle,
  Sparkles,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { personasServico } from '../servicos/personas'
import { listarCategoriasPrincipais, listarSubcategorias, listarNiveis3, listarCategorias, type CategoriaShopee, type CategoriaPrincipal, type SubcategoriaItem, type Nivel3Item } from '../servicos/categoriasShopee'
import type { PersonaResposta, PersonaCriar } from '../tipos'
import toast from 'react-hot-toast'

interface FormPersona {
  nome: string
  descricao_perfil: string
  categorias_interesse: string
  tom_de_voz: string
  pontuacao_minima: number
  min_comissao: number
  fetch_category_ids: number[]
  fetch_keywords: string
  fetch_min_commission: string
}

const formVazio: FormPersona = {
  nome: '',
  descricao_perfil: '',
  categorias_interesse: '',
  tom_de_voz: '',
  pontuacao_minima: 6.0,
  min_comissao: 5.0,
  fetch_category_ids: [],
  fetch_keywords: '',
  fetch_min_commission: '',
}

/** Label com ícone "?" e tooltip nativo ao passar o mouse */
function LabelComDica({ label, dica, obrigatorio }: { label: string; dica: string; obrigatorio?: boolean }) {
  return (
    <div className="flex items-center gap-1.5 mb-1">
      <label className="block text-sm font-medium text-gray-700">
        {label}{obrigatorio && ' *'}
      </label>
      <span title={dica} className="cursor-help text-gray-400 hover:text-brand-600 transition-colors">
        <HelpCircle className="w-3.5 h-3.5" />
      </span>
    </div>
  )
}

interface SeletorCategoriasShopeeProps {
  categoriasIds: number[]
  onChange: (ids: number[]) => void
  /** Dados do formulário da persona — necessário para o botão "Identificar com IA" */
  personaData?: {
    nome: string
    descricao_perfil: string
    categorias_interesse: string
    tom_de_voz: string
  }
}

/** Seletor de categorias Shopee com cascata categoria -> subcategoria -> nivel3 */
function SeletorCategoriasShopee({
  categoriasIds,
  onChange,
  personaData,
}: SeletorCategoriasShopeeProps) {
  const [categoriasPrincipais, setCategoriasPrincipais] = useState<CategoriaPrincipal[]>([])
  const [subcategorias, setSubcategorias] = useState<SubcategoriaItem[]>([])
  const [niveis3, setNiveis3] = useState<Nivel3Item[]>([])
  const [todasCategorias, setTodasCategorias] = useState<CategoriaShopee[]>([])

  const [categoriaSelecionada, setCategoriaSelecionada] = useState('')
  const [subcategoriasSelecionadas, setSubcategoriasSelecionadas] = useState<string[]>([])
  const [niveis3Selecionados, setNiveis3Selecionados] = useState<string[]>([])

  const [carregando, setCarregando] = useState(false)
  const [identificandoIA, setIdentificandoIA] = useState(false)
  const [resultadoIA, setResultadoIA] = useState<{
    categorias_l1: string[]
    subcategorias_l2: string[]
    niveis3_l3: string[]
    total: number
  } | null>(null)

  async function identificarComIA() {
    if (!personaData) return
    if (!personaData.nome.trim() || !personaData.descricao_perfil.trim()) {
      toast.error('Preencha o Nome e a Descrição do perfil antes de identificar categorias')
      return
    }
    setIdentificandoIA(true)
    setResultadoIA(null)
    try {
      const resp = await personasServico.identificarCategorias({
        nome: personaData.nome.trim(),
        descricao_perfil: personaData.descricao_perfil.trim(),
        categorias_interesse: personaData.categorias_interesse
          .split(',')
          .map((c) => c.trim())
          .filter(Boolean),
        tom_de_voz: personaData.tom_de_voz.trim(),
      })
      const resultado = resp.dados!
      onChange(resultado.category_ids)
      setResultadoIA({
        categorias_l1: resultado.categorias_l1,
        subcategorias_l2: resultado.subcategorias_l2,
        niveis3_l3: resultado.niveis3_l3,
        total: resultado.total,
      })
      toast.success(
        resultado.total > 0
          ? `IA identificou ${resultado.total} categoria(s) Shopee para esta persona`
          : 'IA não encontrou categorias relevantes para esta persona',
      )
    } catch (e: any) {
      const msg = e?.response?.data?.detail
        || (e?.code === 'ECONNABORTED' ? 'A análise demorou mais que o esperado. Tente novamente.' : null)
        || 'Erro ao identificar categorias com IA'
      toast.error(msg)
    } finally {
      setIdentificandoIA(false)
    }
  }

  // Carrega categorias principais ao montar
  useEffect(() => {
    async function carregar() {
      setCarregando(true)
      try {
        const [respCategorias, respTodas] = await Promise.all([
          listarCategoriasPrincipais(),
          listarCategorias(),
        ])
        setCategoriasPrincipais(respCategorias.dados ?? [])
        setTodasCategorias(respTodas.dados ?? [])
      } catch (e) {
        toast.error('Erro ao carregar categorias')
      } finally {
        setCarregando(false)
      }
    }
    carregar()
  }, [])

  // Quando categoria muda, carrega subcategorias
  useEffect(() => {
    if (!categoriaSelecionada) {
      setSubcategorias([])
      setSubcategoriasSelecionadas([])
      setNiveis3([])
      setNiveis3Selecionados([])
      return
    }
    const catObj = categoriasPrincipais.find((c) => c.categoria === categoriaSelecionada)
    if (!catObj) return
    async function carregar() {
      try {
        const resp = await listarSubcategorias(catObj!.id)
        setSubcategorias(resp.dados ?? [])
        setSubcategoriasSelecionadas([])
        setNiveis3([])
        setNiveis3Selecionados([])
      } catch (e) {
        toast.error('Erro ao carregar subcategorias')
      }
    }
    carregar()
  }, [categoriaSelecionada, categoriasPrincipais])

  // Quando subcategorias selecionadas mudam, carrega níveis 3
  useEffect(() => {
    if (subcategoriasSelecionadas.length === 0 || !categoriaSelecionada) {
      setNiveis3([])
      setNiveis3Selecionados([])
      return
    }
    let cancelado = false
    async function carregar() {
      try {
        // Carrega níveis 3 de todas as subcategorias selecionadas em paralelo
        const niveisPromises = subcategoriasSelecionadas.map((sub) => {
          const subObj = subcategorias.find((s) => s.subcategoria === sub)
          if (!subObj) return Promise.resolve({ dados: [] as Nivel3Item[], erro: null })
          return listarNiveis3(subObj.id)
        })
        const respostas = await Promise.all(niveisPromises)
        // Se o efeito foi re-executado (seleção mudou), descarta resultado stale
        if (cancelado) return
        const todosNiveis = respostas.flatMap((r) => r.dados ?? [])
        // Remove duplicatas por ID
        const niveisUnicos = Array.from(new Map(todosNiveis.map((n) => [n.id, n])).values())
        setNiveis3(niveisUnicos)
        setNiveis3Selecionados([])
      } catch (e) {
        if (!cancelado) toast.error('Erro ao carregar níveis 3')
      }
    }
    carregar()
    return () => { cancelado = true }
  }, [subcategoriasSelecionadas, subcategorias])

  function toggleSubcategoria(sub: string) {
    setSubcategoriasSelecionadas((prev) =>
      prev.includes(sub) ? prev.filter((s) => s !== sub) : [...prev, sub]
    )
  }

  function toggleNivel3(n3: string) {
    setNiveis3Selecionados((prev) =>
      prev.includes(n3) ? prev.filter((n) => n !== n3) : [...prev, n3]
    )
  }

  function selecionarTodasSubcategorias() {
    setSubcategoriasSelecionadas(subcategorias.map((s) => s.subcategoria))
  }

  function desmarcarTodasSubcategorias() {
    setSubcategoriasSelecionadas([])
  }

  function selecionarTodosNiveis3() {
    setNiveis3Selecionados(niveis3.map((n) => n.nivel3))
  }

  function desmarcarTodosNiveis3() {
    setNiveis3Selecionados([])
  }

  function adicionarCategoria() {
    if (!categoriaSelecionada || subcategoriasSelecionadas.length === 0) {
      toast.error('Selecione categoria e ao menos uma subcategoria')
      return
    }

    const novasIds: number[] = []

    // Para cada subcategoria selecionada
    for (const sub of subcategoriasSelecionadas) {
      // Se não há níveis 3 selecionados, adiciona a subcategoria sem nível 3
      if (niveis3Selecionados.length === 0) {
        const cat = todasCategorias.find(
          (c) =>
            c.categoria === categoriaSelecionada &&
            c.subcategoria === sub &&
            (!c.nivel3 || c.nivel3 === '-')
        )
        if (cat && !categoriasIds.includes(cat.id) && !novasIds.includes(cat.id)) {
          novasIds.push(cat.id)
        }
      } else {
        // Adiciona cada combinação subcategoria + nível 3
        for (const n3 of niveis3Selecionados) {
          const cat = todasCategorias.find(
            (c) =>
              c.categoria === categoriaSelecionada &&
              c.subcategoria === sub &&
              c.nivel3 === n3
          )
          if (cat && !categoriasIds.includes(cat.id) && !novasIds.includes(cat.id)) {
            novasIds.push(cat.id)
          }
        }
      }
    }

    if (novasIds.length === 0) {
      toast.error('Nenhuma categoria nova para adicionar')
      return
    }

    onChange([...categoriasIds, ...novasIds])
    
    // Limpar seleções
    setCategoriaSelecionada('')
    setSubcategoriasSelecionadas([])
    setNiveis3Selecionados([])
  }

  function removerCategoria(id: number) {
    onChange(categoriasIds.filter((cid) => cid !== id))
  }

  // Buscar label das categorias selecionadas
  const categoriasDetalhadas = categoriasIds.map((id) => {
    const cat = todasCategorias.find((c) => c.id === id)
    return cat
      ? {
          id,
          label: `${cat.categoria} > ${cat.subcategoria}${cat.nivel3 && cat.nivel3 !== '-' ? ` > ${cat.nivel3}` : ''}`,
        }
      : { id, label: `ID ${id}` }
  })

  return (
    <div>
      {/* ── Botão Identificar com IA ── */}
      {personaData && (
        <div className="mb-4">
          <button
            type="button"
            onClick={identificarComIA}
            disabled={identificandoIA}
            className="btn-primario w-full justify-center"
          >
            {identificandoIA ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Analisando perfil em 3 etapas...
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" />
                Identificar Categorias com IA
              </>
            )}
          </button>
          {identificandoIA && (
            <p className="text-xs text-gray-500 mt-1 text-center">
              A IA faz 3 chamadas progressivas: Nível 1 → Subcategorias → Nível 3. Aguarde alguns segundos.
            </p>
          )}
          {resultadoIA && resultadoIA.total > 0 && (
            <div className="mt-2 p-3 bg-green-50 border border-green-200 rounded-lg text-xs space-y-1">
              <p className="font-semibold text-green-800">
                ✓ {resultadoIA.total} IDs de categorias identificados
              </p>
              {resultadoIA.categorias_l1.length > 0 && (
                <p className="text-green-700">
                  <span className="font-medium">Categorias:</span>{' '}
                  {resultadoIA.categorias_l1.join(', ')}
                </p>
              )}
              {resultadoIA.subcategorias_l2.length > 0 && (
                <p className="text-green-700">
                  <span className="font-medium">Subcategorias:</span>{' '}
                  {resultadoIA.subcategorias_l2.slice(0, 8).join(', ')}
                  {resultadoIA.subcategorias_l2.length > 8 && ` +${resultadoIA.subcategorias_l2.length - 8} mais`}
                </p>
              )}
              {resultadoIA.niveis3_l3.length > 0 && (
                <p className="text-green-700">
                  <span className="font-medium">Nível 3:</span>{' '}
                  {resultadoIA.niveis3_l3.slice(0, 6).join(', ')}
                  {resultadoIA.niveis3_l3.length > 6 && ` +${resultadoIA.niveis3_l3.length - 6} mais`}
                </p>
              )}
            </div>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 gap-3">
        {/* Categoria principal */}
        <div>
          <label className="block text-xs font-medium text-gray-700 mb-1">Categoria</label>
          <select
            value={categoriaSelecionada}
            onChange={(e) => setCategoriaSelecionada(e.target.value)}
            className="input text-xs w-full"
            disabled={carregando}
          >
            <option value="">Selecione uma categoria</option>
            {categoriasPrincipais.map((cat) => (
              <option key={cat.id} value={cat.categoria}>
                {cat.categoria}
              </option>
            ))}
          </select>
        </div>

        {/* Subcategorias com checkboxes */}
        {categoriaSelecionada && subcategorias.length > 0 && (
          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="text-xs font-medium text-gray-700">
                Subcategorias ({subcategoriasSelecionadas.length} selecionada{subcategoriasSelecionadas.length !== 1 ? 's' : ''})
              </label>
              <div className="flex gap-1">
                <button
                  type="button"
                  onClick={selecionarTodasSubcategorias}
                  className="text-xs text-brand-600 hover:text-brand-700 underline"
                >
                  Selecionar todas
                </button>
                {subcategoriasSelecionadas.length > 0 && (
                  <>
                    <span className="text-xs text-gray-400">|</span>
                    <button
                      type="button"
                      onClick={desmarcarTodasSubcategorias}
                      className="text-xs text-gray-600 hover:text-gray-700 underline"
                    >
                      Desmarcar todas
                    </button>
                  </>
                )}
              </div>
            </div>
            <div className="border border-gray-200 rounded-md p-2 max-h-40 overflow-y-auto bg-white">
              {subcategorias.map((sub) => (
                <label key={sub.id} className="flex items-center gap-2 py-1 hover:bg-gray-50 cursor-pointer px-1 rounded">
                  <input
                    type="checkbox"
                    checked={subcategoriasSelecionadas.includes(sub.subcategoria)}
                    onChange={() => toggleSubcategoria(sub.subcategoria)}
                    className="w-4 h-4 text-brand-600 border-gray-300 rounded focus:ring-brand-500"
                  />
                  <span className="text-xs text-gray-700">{sub.subcategoria}</span>
                </label>
              ))}
            </div>
          </div>
        )}

        {/* Níveis 3 com checkboxes */}
        {subcategoriasSelecionadas.length > 0 && niveis3.length > 0 && (
          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="text-xs font-medium text-gray-700">
                Nível 3 - Opcional ({niveis3Selecionados.length} selecionado{niveis3Selecionados.length !== 1 ? 's' : ''})
              </label>
              <div className="flex gap-1">
                <button
                  type="button"
                  onClick={selecionarTodosNiveis3}
                  className="text-xs text-brand-600 hover:text-brand-700 underline"
                >
                  Selecionar todos
                </button>
                {niveis3Selecionados.length > 0 && (
                  <>
                    <span className="text-xs text-gray-400">|</span>
                    <button
                      type="button"
                      onClick={desmarcarTodosNiveis3}
                      className="text-xs text-gray-600 hover:text-gray-700 underline"
                    >
                      Desmarcar todos
                    </button>
                  </>
                )}
              </div>
            </div>
            <div className="border border-gray-200 rounded-md p-2 max-h-40 overflow-y-auto bg-white">
              {niveis3.map((n3) => (
                <label key={n3.id} className="flex items-center gap-2 py-1 hover:bg-gray-50 cursor-pointer px-1 rounded">
                  <input
                    type="checkbox"
                    checked={niveis3Selecionados.includes(n3.nivel3)}
                    onChange={() => toggleNivel3(n3.nivel3)}
                    className="w-4 h-4 text-brand-600 border-gray-300 rounded focus:ring-brand-500"
                  />
                  <span className="text-xs text-gray-700">{n3.nivel3}</span>
                </label>
              ))}
            </div>
          </div>
        )}

        {/* Botão adicionar */}
        {subcategoriasSelecionadas.length > 0 && (
          <button
            type="button"
            onClick={adicionarCategoria}
            className="btn btn-secondary text-xs"
          >
            <Plus className="w-4 h-4" />
            Adicionar {subcategoriasSelecionadas.length} subcategoria{subcategoriasSelecionadas.length !== 1 ? 's' : ''}
            {niveis3Selecionados.length > 0 && ` com ${niveis3Selecionados.length} nível${niveis3Selecionados.length !== 1 ? 'is' : ''} 3`}
          </button>
        )}
      </div>

      {/* Lista de categorias selecionadas */}
      {categoriasDetalhadas.length > 0 && (
        <div className="flex flex-wrap gap-1 mt-3">
          {categoriasDetalhadas.map((cat) => (
            <span
              key={cat.id}
              className="inline-flex items-center gap-1 px-2 py-0.5 bg-brand-50 text-brand-700 text-xs rounded-md border border-brand-200"
            >
              {cat.label}
              <button
                type="button"
                onClick={() => removerCategoria(cat.id)}
                className="hover:text-brand-900"
              >
                <X className="w-3 h-3" />
              </button>
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

export default function PaginaPersonas() {
  const navigate = useNavigate()
  const [personas, setPersonas] = useState<PersonaResposta[]>([])
  const [total, setTotal] = useState(0)
  const [pagina, setPagina] = useState(1)
  const [carregando, setCarregando] = useState(true)
  const [erro, setErro] = useState<string | null>(null)

  // Modal state
  const [modalAberto, setModalAberto] = useState(false)
  const [editando, setEditando] = useState<PersonaResposta | null>(null)
  const [form, setForm] = useState<FormPersona>(formVazio)
  const [salvando, setSalvando] = useState(false)

  const carregar = useCallback(async () => {
    setCarregando(true)
    setErro(null)
    try {
      const resp = await personasServico.listar(pagina, 20)
      const dados = resp.dados
      if (dados) {
        setPersonas(dados.itens)
        setTotal(dados.total)
      }
    } catch (e: unknown) {
      setErro(e instanceof Error ? e.message : 'Erro ao carregar personas')
    } finally {
      setCarregando(false)
    }
  }, [pagina])

  useEffect(() => {
    carregar()
  }, [carregar])

  function abrirCriar() {
    setEditando(null)
    setForm(formVazio)
    setModalAberto(true)
  }

  function abrirEditar(persona: PersonaResposta) {
    setEditando(persona)
    setForm({
      nome: persona.nome,
      descricao_perfil: persona.descricao_perfil,
      categorias_interesse: persona.categorias_interesse.join(', '),
      tom_de_voz: persona.tom_de_voz,
      pontuacao_minima: persona.pontuacao_minima,
      min_comissao: Number(persona.min_comissao ?? 5),
      fetch_category_ids: persona.fetch_profile?.category_ids ?? [],
      fetch_keywords: (persona.fetch_profile?.keywords ?? []).join(', '),
      fetch_min_commission:
        persona.fetch_profile?.min_commission != null
          ? String(persona.fetch_profile.min_commission)
          : '',
    })
    setModalAberto(true)
  }

  async function salvar() {
    if (!form.nome.trim() || !form.descricao_perfil.trim() || !form.tom_de_voz.trim()) {
      toast.error('Preencha todos os campos obrigatórios')
      return
    }

    const categorias = form.categorias_interesse
      .split(',')
      .map((c) => c.trim())
      .filter(Boolean)

    if (categorias.length === 0) {
      toast.error('Informe ao menos uma categoria de interesse')
      return
    }

    const keywords = form.fetch_keywords
      .split(',')
      .map((v) => v.trim())
      .filter(Boolean)

    const fetchMinCommission = form.fetch_min_commission.trim()
    const fetchProfile = {
      category_ids: form.fetch_category_ids,
      keywords,
      ...(fetchMinCommission
        ? { min_commission: Number(fetchMinCommission) }
        : {}),
    }

    setSalvando(true)
    try {
      const dados: PersonaCriar = {
        nome: form.nome.trim(),
        descricao_perfil: form.descricao_perfil.trim(),
        categorias_interesse: categorias,
        tom_de_voz: form.tom_de_voz.trim(),
        pontuacao_minima: form.pontuacao_minima,
        min_comissao: form.min_comissao,
        fetch_profile: fetchProfile,
      }

      if (editando) {
        await personasServico.atualizar(editando.id, dados)
        toast.success('Persona atualizada')
      } else {
        await personasServico.criar(dados)
        toast.success('Persona criada')
      }

      setModalAberto(false)
      carregar()
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : 'Erro ao salvar persona'
      // Check for 402 (plan limit)
      if (typeof e === 'object' && e !== null && 'response' in e) {
        const axiosErr = e as { response?: { status?: number; data?: { detail?: string } } }
        if (axiosErr.response?.status === 402) {
          toast.error(axiosErr.response.data?.detail ?? 'Limite do plano atingido')
          setSalvando(false)
          return
        }
      }
      toast.error(msg)
    } finally {
      setSalvando(false)
    }
  }

  async function desativar(persona: PersonaResposta) {
    if (!confirm(`Desativar persona "${persona.nome}"?`)) return
    try {
      await personasServico.excluir(persona.id)
      toast.success('Persona desativada')
      carregar()
    } catch {
      toast.error('Erro ao desativar persona')
    }
  }

  const totalPaginas = Math.ceil(total / 20)

  if (carregando && personas.length === 0) {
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

  return (
    <div className="p-8">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Personas</h1>
          <p className="text-sm text-gray-500 mt-1">
            Cada persona representa um perfil de audiência com interesses específicos
          </p>
        </div>
        <button onClick={abrirCriar} className="btn-primario">
          <Plus className="w-4 h-4" />
          Nova Persona
        </button>
      </div>

      {personas.length === 0 ? (
        <div className="card">
          <div className="card-body flex flex-col items-center justify-center py-16 text-center">
            <div className="w-12 h-12 bg-brand-50 rounded-full flex items-center justify-center mb-4">
              <Bot className="w-6 h-6 text-brand-600" />
            </div>
            <h3 className="text-sm font-semibold text-gray-900 mb-1">Nenhuma persona criada</h3>
            <p className="text-sm text-gray-500 max-w-xs">
              Crie personas para segmentar suas mensagens para diferentes grupos de WhatsApp.
            </p>
            <button onClick={abrirCriar} className="btn-primario mt-4 text-sm">
              <Plus className="w-4 h-4" />
              Criar primeira persona
            </button>
          </div>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {personas.map((persona) => (
              <div
                key={persona.id}
                className={`card p-5 transition-shadow hover:shadow-md ${
                  !persona.ativa ? 'opacity-50' : ''
                }`}
              >
                <div className="flex items-start justify-between mb-3">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-full bg-brand-100 flex items-center justify-center">
                      <Bot className="w-5 h-5 text-brand-600" />
                    </div>
                    <div>
                      <h3 className="text-sm font-semibold text-gray-900">{persona.nome}</h3>
                      <span
                        className={`text-xs px-1.5 py-0.5 rounded-full ${
                          persona.ativa
                            ? 'bg-green-50 text-green-700'
                            : 'bg-gray-100 text-gray-500'
                        }`}
                      >
                        {persona.ativa ? 'Ativa' : 'Inativa'}
                      </span>
                    </div>
                  </div>
                  <div className="flex gap-1">
                    <button
                      onClick={() => abrirEditar(persona)}
                      className="p-1.5 rounded-md hover:bg-gray-100 text-gray-400 hover:text-gray-600"
                    >
                      <Pencil className="w-3.5 h-3.5" />
                    </button>
                    {persona.ativa && (
                      <button
                        onClick={() => desativar(persona)}
                        className="p-1.5 rounded-md hover:bg-red-50 text-gray-400 hover:text-red-600"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>

                <p className="text-xs text-gray-500 line-clamp-2 mb-3">{persona.descricao_perfil}</p>

                <div className="flex flex-wrap gap-1 mb-3">
                  {persona.categorias_interesse.slice(0, 4).map((cat) => (
                    <span key={cat} className="text-[10px] px-2 py-0.5 bg-gray-100 text-gray-600 rounded-full">
                      {cat}
                    </span>
                  ))}
                  {persona.categorias_interesse.length > 4 && (
                    <span className="text-[10px] px-2 py-0.5 bg-gray-100 text-gray-400 rounded-full">
                      +{persona.categorias_interesse.length - 4}
                    </span>
                  )}
                </div>

                <div className="text-[11px] text-gray-500 mb-3 space-y-1">
                  <p>Comissão mín.: <span className="font-medium text-gray-700">{Number(persona.min_comissao).toFixed(1)}%</span></p>
                  {persona.fetch_profile?.min_commission != null && (
                    <p>Override fetch: <span className="font-medium text-gray-700">{Number(persona.fetch_profile.min_commission).toFixed(1)}%</span></p>
                  )}
                </div>

                <div className="flex items-center justify-between pt-3 border-t border-gray-100">
                  <div className="flex items-center gap-1 text-xs text-gray-500">
                    <MessageSquare className="w-3 h-3" />
                    <span>{(persona as unknown as { total_grupos?: number }).total_grupos ?? 0} grupos</span>
                  </div>
                  <button
                    onClick={() => navigate(`/grupos?persona=${persona.id}`)}
                    className="text-xs text-brand-600 hover:text-brand-700 flex items-center gap-0.5"
                  >
                    Ver grupos <ChevronRight className="w-3 h-3" />
                  </button>
                </div>
              </div>
            ))}
          </div>

          {/* Pagination */}
          {totalPaginas > 1 && (
            <div className="flex justify-center gap-2 mt-6">
              <button
                onClick={() => setPagina((p) => Math.max(1, p - 1))}
                disabled={pagina === 1}
                className="btn-secundario text-xs disabled:opacity-50"
              >
                Anterior
              </button>
              <span className="text-sm text-gray-500 flex items-center">
                {pagina} / {totalPaginas}
              </span>
              <button
                onClick={() => setPagina((p) => Math.min(totalPaginas, p + 1))}
                disabled={pagina === totalPaginas}
                className="btn-secundario text-xs disabled:opacity-50"
              >
                Próxima
              </button>
            </div>
          )}
        </>
      )}

      {/* Modal Criar/Editar */}
      {modalAberto && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-2xl mx-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between p-5 border-b border-gray-200">
              <h2 className="text-lg font-semibold text-gray-900">
                {editando ? 'Editar Persona' : 'Nova Persona'}
              </h2>
              <button
                onClick={() => setModalAberto(false)}
                className="p-1 rounded-md hover:bg-gray-100 text-gray-400"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-6 space-y-5">
              <div>
                <LabelComDica label="Nome" obrigatorio dica="Identifique esta persona. Ex: &quot;Tech Lovers&quot;, &quot;Mamães Econômicas&quot;." />
                <input
                  type="text"
                  value={form.nome}
                  onChange={(e) => setForm({ ...form, nome: e.target.value })}
                  className="input"
                  placeholder="Ex: Tech Lovers"
                  maxLength={100}
                />
              </div>
              <div>
                <LabelComDica label="Descrição do perfil" obrigatorio dica="Descreva quem é essa persona: faixa etária, hábitos de compra, interesses, nível de renda, etc. Quanto mais detalhada, melhores as mensagens geradas pela IA." />
                <textarea
                  value={form.descricao_perfil}
                  onChange={(e) => setForm({ ...form, descricao_perfil: e.target.value })}
                  className="input min-h-[100px] resize-y"
                  placeholder="Descreva com detalhes quem é esta persona, seus interesses e comportamento de compra..."
                  maxLength={2000}
                />
                <p className="text-[10px] text-gray-400 mt-0.5">Mín. 20 caracteres</p>
              </div>
              <div>
                <LabelComDica label="Categorias de interesse" obrigatorio dica="Liste os nichos de produtos que interessam a esta persona, separados por vírgula. A IA usará isso para filtrar as ofertas mais relevantes." />
                <input
                  type="text"
                  value={form.categorias_interesse}
                  onChange={(e) => setForm({ ...form, categorias_interesse: e.target.value })}
                  className="input"
                  placeholder="Tecnologia, Games, Eletrônicos (separadas por vírgula)"
                />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <LabelComDica label="Comissão mínima (%)" obrigatorio dica="Comissão mínima da persona para o pré-filtro antes da IA." />
                  <input
                    type="number"
                    min={0}
                    max={100}
                    step={0.1}
                    value={form.min_comissao}
                    onChange={(e) => setForm({ ...form, min_comissao: Number(e.target.value) })}
                    className="input"
                  />
                </div>
                <div>
                  <LabelComDica label="Fetch min comissão (override)" dica="Se informado, a comissão efetiva será max(persona.min_comissao, fetch_profile.min_commission)." />
                  <input
                    type="number"
                    min={0}
                    max={100}
                    step={0.1}
                    value={form.fetch_min_commission}
                    onChange={(e) => setForm({ ...form, fetch_min_commission: e.target.value })}
                    className="input"
                    placeholder="Opcional"
                  />
                </div>
              </div>

              <div>
                <LabelComDica label="Categorias Shopee" dica="Selecione as categorias Shopee que deseja buscar produtos (matching por categoria externa). Use o botão 'Identificar com IA' para deixar a IA escolher automaticamente." />
                <SeletorCategoriasShopee
                  categoriasIds={form.fetch_category_ids}
                  onChange={(ids) => setForm({ ...form, fetch_category_ids: ids })}
                  personaData={{
                    nome: form.nome,
                    descricao_perfil: form.descricao_perfil,
                    categorias_interesse: form.categorias_interesse,
                    tom_de_voz: form.tom_de_voz,
                  }}
                />
              </div>

              <div>
                <LabelComDica label="Fetch keywords" dica="Palavras obrigatórias no nome do produto no pré-filtro (separadas por vírgula)." />
                <input
                  type="text"
                  value={form.fetch_keywords}
                  onChange={(e) => setForm({ ...form, fetch_keywords: e.target.value })}
                  className="input"
                  placeholder="gamer, rgb, sem fio"
                />
              </div>
              <div>
                <LabelComDica label="Tom de voz" obrigatorio dica="Defina o estilo de comunicação: formal, descontraído, urgente, humorístico, etc. A IA seguirá esse tom ao criar as mensagens para os grupos." />
                <textarea
                  value={form.tom_de_voz}
                  onChange={(e) => setForm({ ...form, tom_de_voz: e.target.value })}
                  className="input min-h-[70px] resize-y"
                  placeholder="Descreva como a IA deve escrever as mensagens para esta persona..."
                  maxLength={500}
                />
                <p className="text-[10px] text-gray-400 mt-0.5">Mín. 10 caracteres</p>
              </div>

              {/* Pontuação mínima — destaque visual */}
              <div className="rounded-lg border border-brand-200 bg-brand-50/40 p-4">
                <LabelComDica label="Pontuação mínima" dica="Nota de corte (0–10) usada pela IA para filtrar ofertas. Somente ofertas com score acima deste valor serão enviadas para os grupos desta persona." />
                <div className="flex items-center gap-4 mt-2">
                  <input
                    type="range"
                    min={0}
                    max={10}
                    step={0.5}
                    value={form.pontuacao_minima}
                    onChange={(e) => setForm({ ...form, pontuacao_minima: parseFloat(e.target.value) })}
                    className="flex-1 h-2 rounded-lg appearance-none cursor-pointer accent-brand-600"
                  />
                  <span className="text-xl font-bold text-brand-700 tabular-nums w-12 text-center">
                    {form.pontuacao_minima.toFixed(1)}
                  </span>
                </div>
                <div className="flex justify-between text-[10px] text-gray-500 mt-1">
                  <span>0 — qualquer oferta</span>
                  <span>10 — só excelentes</span>
                </div>
              </div>
            </div>
            <div className="flex justify-end gap-3 p-5 border-t border-gray-200">
              <button onClick={() => setModalAberto(false)} className="btn-secundario text-sm">
                Cancelar
              </button>
              <button onClick={salvar} disabled={salvando} className="btn-primario text-sm disabled:opacity-50">
                {salvando ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
                {editando ? 'Salvar alterações' : 'Criar persona'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
