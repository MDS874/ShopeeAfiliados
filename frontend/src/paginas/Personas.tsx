/**
 * PÃ¡gina de Personas â€” CRUD completo integrado com API /personas.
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
import { listarTodasCategorias, agruparPorMacro, type CategoriaCanonica } from '../servicos/categorias'
import type { PersonaResposta, PersonaCriar, EstiloLinguagem } from '../tipos'
import { ESTILO_PADRAO } from '../tipos'
import toast from 'react-hot-toast'

interface FormPersona {
  nome: string
  descricao_perfil: string
  categorias_interesse: string
  estilo_linguagem: EstiloLinguagem
  pontuacao_minima: number
  min_comissao: number
  fetch_category_ids: number[]
  fetch_min_commission: string
}

const formVazio: FormPersona = {
  nome: '',
  descricao_perfil: '',
  categorias_interesse: '',
  estilo_linguagem: { ...ESTILO_PADRAO },
  pontuacao_minima: 6.0,
  min_comissao: 5.0,
  fetch_category_ids: [],
  fetch_min_commission: '',
}

/** Label com Ã­cone "?" e tooltip nativo ao passar o mouse */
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

interface SeletorCategoriasProps {
  categoriasIds: number[]
  onChange: (ids: number[]) => void
  personaData?: {
    nome: string
    descricao_perfil: string
    categorias_interesse: string
  }
}

/** Seletor de categorias canÃ´nicas (store-agnostic): macros expansÃ­veis â†’ checkboxes de folhas */
function SeletorCategorias({
  categoriasIds,
  onChange,
  personaData,
}: SeletorCategoriasProps) {
  const [todasCategorias, setTodasCategorias] = useState<CategoriaCanonica[]>([])
  const [macrosAbertas, setMacrosAbertas] = useState<Set<number>>(new Set())
  const [carregando, setCarregando] = useState(false)
  const [identificandoIA, setIdentificandoIA] = useState(false)
  const [resultadoIA, setResultadoIA] = useState<{ macros: string[]; categorias: string[]; total: number } | null>(null)

  useEffect(() => {
    async function carregar() {
      setCarregando(true)
      try {
        const resp = await listarTodasCategorias()
        setTodasCategorias(resp.dados ?? [])
      } catch {
        toast.error('Erro ao carregar categorias')
      } finally {
        setCarregando(false)
      }
    }
    carregar()
  }, [])

  // Abrir automaticamente as macros que jÃ¡ tÃªm folhas selecionadas
  useEffect(() => {
    if (todasCategorias.length === 0 || categoriasIds.length === 0) return
    const folhasSelecionadas = todasCategorias.filter((c) => !c.is_macro && categoriasIds.includes(c.id))
    const macrosComSel = new Set(folhasSelecionadas.map((f) => f.parent_id!).filter(Boolean))
    if (macrosComSel.size > 0) setMacrosAbertas((prev) => new Set([...prev, ...macrosComSel]))
  }, [todasCategorias, categoriasIds])

  const grupoPorMacro = agruparPorMacro(todasCategorias)

  function toggleFolha(id: number) {
    if (categoriasIds.includes(id)) {
      onChange(categoriasIds.filter((cid) => cid !== id))
    } else {
      onChange([...categoriasIds, id])
    }
  }

  function toggleMacro(macroId: number) {
    setMacrosAbertas((prev) => {
      const next = new Set(prev)
      if (next.has(macroId)) next.delete(macroId); else next.add(macroId)
      return next
    })
  }

  function selecionarTodasFolhasMacro(macroId: number) {
    const grupo = grupoPorMacro.get(macroId)
    if (!grupo) return
    const ids = grupo.folhas.map((f) => f.id)
    const novos = ids.filter((id) => !categoriasIds.includes(id))
    onChange([...categoriasIds, ...novos])
  }

  function desmarcarTodasFolhasMacro(macroId: number) {
    const grupo = grupoPorMacro.get(macroId)
    if (!grupo) return
    const ids = new Set(grupo.folhas.map((f) => f.id))
    onChange(categoriasIds.filter((id) => !ids.has(id)))
  }

  async function identificarComIA() {
    if (!personaData) return
    if (!personaData.nome.trim() || !personaData.descricao_perfil.trim()) {
      toast.error('Preencha o Nome e a DescriÃ§Ã£o do perfil antes de identificar categorias')
      return
    }
    setIdentificandoIA(true)
    setResultadoIA(null)
    try {
      const resp = await personasServico.identificarCategorias({
        nome: personaData.nome.trim(),
        descricao_perfil: personaData.descricao_perfil.trim(),
        categorias_interesse: personaData.categorias_interesse.split(',').map((c) => c.trim()).filter(Boolean),
      })
      const resultado = resp.dados!
      onChange(resultado.category_ids)
      setResultadoIA({ macros: resultado.macros, categorias: resultado.categorias, total: resultado.total })
      // Abrir as macros selecionadas pela IA
      const macrosSel = todasCategorias.filter((c) => c.is_macro && resultado.macros.includes(c.nome))
      setMacrosAbertas(new Set(macrosSel.map((m) => m.id)))
      toast.success(
        resultado.total > 0
          ? `IA identificou ${resultado.total} categoria(s) para esta persona`
          : 'IA nÃ£o encontrou categorias relevantes para esta persona',
      )
    } catch (e: unknown) {
      const msg = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail
        || 'Erro ao identificar categorias com IA'
      toast.error(msg)
    } finally {
      setIdentificandoIA(false)
    }
  }

  const totalSelecionadas = categoriasIds.length

  return (
    <div>
      {/* â”€â”€ BotÃ£o Identificar com IA â”€â”€ */}
      {personaData && (
        <div className="mb-3">
          <button
            type="button"
            onClick={identificarComIA}
            disabled={identificandoIA}
            className="btn-primario w-full justify-center"
          >
            {identificandoIA ? (
              <><Loader2 className="w-4 h-4 animate-spin" />Analisando perfil (2 etapas)...</>
            ) : (
              <><Sparkles className="w-4 h-4" />Identificar Categorias com IA</>
            )}
          </button>
          {resultadoIA && resultadoIA.total > 0 && (
            <div className="mt-2 p-3 bg-green-50 border border-green-200 rounded-lg text-xs space-y-1">
              <p className="font-semibold text-green-800">âœ“ {resultadoIA.total} categorias identificadas</p>
              {resultadoIA.macros.length > 0 && (
                <p className="text-green-700">
                  <span className="font-medium">Macros:</span> {resultadoIA.macros.join(', ')}
                </p>
              )}
              {resultadoIA.categorias.length > 0 && (
                <p className="text-green-700">
                  <span className="font-medium">Categorias:</span>{' '}
                  {resultadoIA.categorias.slice(0, 10).join(', ')}
                  {resultadoIA.categorias.length > 10 && ` +${resultadoIA.categorias.length - 10} mais`}
                </p>
              )}
            </div>
          )}
        </div>
      )}

      {/* â”€â”€ Seletor em Ã¡rvore â”€â”€ */}
      {carregando ? (
        <div className="flex items-center gap-2 text-xs text-gray-500 py-2">
          <Loader2 className="w-3 h-3 animate-spin" /> Carregando categorias...
        </div>
      ) : (
        <div className="border border-gray-200 rounded-lg overflow-hidden">
          {/* CabeÃ§alho */}
          <div className="bg-gray-50 px-3 py-2 flex items-center justify-between border-b border-gray-200">
            <span className="text-xs font-medium text-gray-600">
              {totalSelecionadas > 0
                ? `${totalSelecionadas} categoria${totalSelecionadas !== 1 ? 's' : ''} selecionada${totalSelecionadas !== 1 ? 's' : ''}`
                : 'Nenhuma categoria selecionada'}
            </span>
            {totalSelecionadas > 0 && (
              <button
                type="button"
                onClick={() => onChange([])}
                className="text-xs text-gray-500 hover:text-red-600 underline"
              >
                Limpar tudo
              </button>
            )}
          </div>

          {/* Lista de macros */}
          <div className="max-h-80 overflow-y-auto">
            {Array.from(grupoPorMacro.values()).map(({ macro, folhas }) => {
              const selecionadasNaMacro = folhas.filter((f) => categoriasIds.includes(f.id)).length
              const aberta = macrosAbertas.has(macro.id)
              return (
                <div key={macro.id} className="border-b border-gray-100 last:border-0">
                  {/* Linha da macro */}
                  <div
                    className="flex items-center gap-2 px-3 py-2 cursor-pointer hover:bg-gray-50 select-none"
                    onClick={() => toggleMacro(macro.id)}
                  >
                    <ChevronRight
                      className={`w-3.5 h-3.5 text-gray-400 transition-transform ${aberta ? 'rotate-90' : ''}`}
                    />
                    <span className="text-xs font-semibold text-gray-700 flex-1">{macro.nome}</span>
                    {selecionadasNaMacro > 0 && (
                      <span className="text-[10px] bg-brand-100 text-brand-700 px-1.5 py-0.5 rounded-full font-medium">
                        {selecionadasNaMacro}/{folhas.length}
                      </span>
                    )}
                  </div>

                  {/* Folhas expandidas */}
                  {aberta && (
                    <div className="px-3 pb-2 space-y-0.5">
                      <div className="flex gap-2 mb-1.5">
                        <button
                          type="button"
                          onClick={() => selecionarTodasFolhasMacro(macro.id)}
                          className="text-[10px] text-brand-600 hover:text-brand-800 underline"
                        >
                          Todas
                        </button>
                        {selecionadasNaMacro > 0 && (
                          <button
                            type="button"
                            onClick={() => desmarcarTodasFolhasMacro(macro.id)}
                            className="text-[10px] text-gray-500 hover:text-gray-700 underline"
                          >
                            Nenhuma
                          </button>
                        )}
                      </div>
                      {folhas.map((folha) => (
                        <label
                          key={folha.id}
                          className="flex items-center gap-2 py-0.5 cursor-pointer hover:text-brand-700"
                        >
                          <input
                            type="checkbox"
                            checked={categoriasIds.includes(folha.id)}
                            onChange={() => toggleFolha(folha.id)}
                            className="w-3.5 h-3.5 text-brand-600 border-gray-300 rounded focus:ring-brand-500"
                          />
                          <span className="text-xs text-gray-700">{folha.nome}</span>
                        </label>
                      ))}
                    </div>
                  )}
                </div>
              )
            })}
          </div>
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
      estilo_linguagem: persona.estilo_linguagem ?? { ...ESTILO_PADRAO },
      pontuacao_minima: persona.pontuacao_minima,
      min_comissao: Number(persona.min_comissao ?? 5),
      fetch_category_ids: persona.fetch_profile?.category_ids ?? [],
      fetch_min_commission:
        persona.fetch_profile?.min_commission != null
          ? String(persona.fetch_profile.min_commission)
          : '',
    })
    setModalAberto(true)
  }

  async function salvar() {
    if (!form.nome.trim() || !form.descricao_perfil.trim()) {
      toast.error('Preencha todos os campos obrigatÃ³rios')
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

    const fetchMinCommission = form.fetch_min_commission.trim()
    const fetchProfile = {
      category_ids: form.fetch_category_ids,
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
        estilo_linguagem: form.estilo_linguagem,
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
    <div>
      <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <Bot className="w-5 h-5 text-brand-600" />
          <div>
            <h1 className="text-lg font-bold text-gray-900">Personas</h1>
            <p className="text-sm text-gray-500">
              Cada persona representa um perfil de audiência com interesses específicos
            </p>
          </div>
        </div>
        <button onClick={abrirCriar} className="btn-primario">
          <Plus className="w-4 h-4" />
          Nova Persona
        </button>
      </div>
      <div className="p-8">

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
                  <p>ComissÃ£o mÃ­n.: <span className="font-medium text-gray-700">{Number(persona.min_comissao).toFixed(1)}%</span></p>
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
                PrÃ³xima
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
                <LabelComDica label="Nome" obrigatorio dica="Identifique esta persona. Ex: &quot;Tech Lovers&quot;, &quot;MamÃ£es EconÃ´micas&quot;." />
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
                <LabelComDica label="DescriÃ§Ã£o do perfil" obrigatorio dica="Descreva quem Ã© essa persona: faixa etÃ¡ria, hÃ¡bitos de compra, interesses, nÃ­vel de renda, etc. Quanto mais detalhada, melhores as mensagens geradas pela IA." />
                <textarea
                  value={form.descricao_perfil}
                  onChange={(e) => setForm({ ...form, descricao_perfil: e.target.value })}
                  className="input min-h-[100px] resize-y"
                  placeholder="Descreva com detalhes quem Ã© esta persona, seus interesses e comportamento de compra..."
                  maxLength={2000}
                />
                <p className="text-[10px] text-gray-400 mt-0.5">MÃ­n. 20 caracteres</p>
              </div>
              <div>
                <LabelComDica label="Categorias de interesse" obrigatorio dica="Liste os nichos de produtos que interessam a esta persona, separados por vÃ­rgula. A IA usarÃ¡ isso para filtrar as ofertas mais relevantes." />
                <input
                  type="text"
                  value={form.categorias_interesse}
                  onChange={(e) => setForm({ ...form, categorias_interesse: e.target.value })}
                  className="input"
                  placeholder="Tecnologia, Games, EletrÃ´nicos (separadas por vÃ­rgula)"
                />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <LabelComDica label="ComissÃ£o mÃ­nima (%)" obrigatorio dica="ComissÃ£o mÃ­nima da persona para o prÃ©-filtro antes da IA." />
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
                  <LabelComDica label="Fetch min comissÃ£o (override)" dica="Se informado, a comissÃ£o efetiva serÃ¡ max(persona.min_comissao, fetch_profile.min_commission)." />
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
                <LabelComDica label="Categorias" dica="Selecione as categorias canônicas relevantes para esta persona. Use o botão 'Identificar com IA' para deixar a IA escolher automaticamente." />
                <SeletorCategorias
                  categoriasIds={form.fetch_category_ids}
                  onChange={(ids) => setForm({ ...form, fetch_category_ids: ids })}
                  personaData={{
                    nome: form.nome,
                    descricao_perfil: form.descricao_perfil,
                    categorias_interesse: form.categorias_interesse,
                  }}
                />
              </div>

              {/* â”€â”€ Estilo de linguagem â”€â”€ */}
              <div className="rounded-lg border border-gray-200 bg-gray-50/60 p-4 space-y-4">
                <div>
                  <p className="text-sm font-medium text-gray-700 mb-0.5">Estilo de linguagem</p>
                  <p className="text-[11px] text-gray-500">Ajuste os seletores para definir como a IA deve escrever as mensagens para esta persona.</p>
                </div>
                {(
                  [
                    { campo: 'tom'       as const, label: 'Tom',       esq: 'Casual',      dir: 'Formal'      },
                    { campo: 'linguagem' as const, label: 'Linguagem', esq: 'Simples',     dir: 'TÃ©cnica'     },
                    { campo: 'abordagem' as const, label: 'Abordagem', esq: 'Informativa', dir: 'Persuasiva'  },
                    { campo: 'energia'   as const, label: 'Energia',   esq: 'Tranquila',   dir: 'Empolgante'  },
                    { campo: 'emoji'     as const, label: 'Emojis',    esq: 'Sem emojis',  dir: 'Muitos'      },
                  ] as const
                ).map(({ campo, label, esq, dir }) => (
                  <div key={campo}>
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-xs font-medium text-gray-600">{label}</span>
                      <span className="text-xs tabular-nums text-brand-700 font-semibold w-5 text-right">
                        {form.estilo_linguagem[campo]}
                      </span>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={10}
                      step={1}
                      value={form.estilo_linguagem[campo]}
                      onChange={(e) =>
                        setForm({
                          ...form,
                          estilo_linguagem: {
                            ...form.estilo_linguagem,
                            [campo]: Number(e.target.value),
                          },
                        })
                      }
                      className="w-full h-1.5 rounded-lg appearance-none cursor-pointer accent-brand-600"
                    />
                    <div className="flex justify-between text-[10px] text-gray-400 mt-0.5">
                      <span>{esq}</span>
                      <span>{dir}</span>
                    </div>
                  </div>
                ))}
              </div>

              {/* PontuaÃ§Ã£o mÃ­nima â€” destaque visual */}
              <div className="rounded-lg border border-brand-200 bg-brand-50/40 p-4">
                <LabelComDica label="PontuaÃ§Ã£o mÃ­nima" dica="Nota de corte (0â€“10) usada pela IA para filtrar ofertas. Somente ofertas com score acima deste valor serÃ£o enviadas para os grupos desta persona." />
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
                  <span>0 â€” qualquer oferta</span>
                  <span>10 â€” sÃ³ excelentes</span>
                </div>
              </div>
            </div>
            <div className="flex justify-end gap-3 p-5 border-t border-gray-200">
              <button onClick={() => setModalAberto(false)} className="btn-secundario text-sm">
                Cancelar
              </button>
              <button onClick={salvar} disabled={salvando} className="btn-primario text-sm disabled:opacity-50">
                {salvando ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
                {editando ? 'Salvar alteraÃ§Ãµes' : 'Criar persona'}
              </button>
            </div>
          </div>
        </div>
      )}
      </div>
    </div>
  )
}
