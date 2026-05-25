/**
 * Página de Configurações — gerenciamento de credenciais de afiliado.
 * Permite ao usuário cadastrar suas chaves Shopee para geração de links personalizados.
 */
import { useEffect, useState } from 'react'
import { Settings, ShoppingBag, CheckCircle, XCircle, Eye, EyeOff, Loader2, Trash2, TestTube2 } from 'lucide-react'
import toast from 'react-hot-toast'
import { afiliadosServico } from '../servicos/afiliados'
import type { StatusCredenciaisShopee } from '../tipos'

export default function PaginaConfiguracoes() {
  const [status, setStatus] = useState<StatusCredenciaisShopee | null>(null)
  const [carregando, setCarregando] = useState(true)
  const [salvando, setSalvando] = useState(false)
  const [testando, setTestando] = useState(false)
  const [removendo, setRemovendo] = useState(false)
  const [modoEdicao, setModoEdicao] = useState(false)
  const [mostrarSecret, setMostrarSecret] = useState(false)
  const [form, setForm] = useState({ app_id: '', secret_key: '' })
  const [confirmarRemover, setConfirmarRemover] = useState(false)

  useEffect(() => {
    carregar()
  }, [])

  async function carregar() {
    setCarregando(true)
    try {
      const resp = await afiliadosServico.obterStatusShopee()
      setStatus(resp.dados ?? null)
    } catch {
      toast.error('Erro ao carregar configurações')
    } finally {
      setCarregando(false)
    }
  }

  async function salvar(e: React.FormEvent) {
    e.preventDefault()
    if (!form.app_id.trim() || !form.secret_key.trim()) {
      toast.error('Preencha o App ID e o Secret Key')
      return
    }
    setSalvando(true)
    try {
      const resp = await afiliadosServico.salvarCredenciaisShopee(form.app_id.trim(), form.secret_key.trim())
      setStatus(resp.dados ?? null)
      setModoEdicao(false)
      setForm({ app_id: '', secret_key: '' })
      toast.success('Credenciais Shopee salvas com sucesso!')
    } catch {
      toast.error('Erro ao salvar credenciais')
    } finally {
      setSalvando(false)
    }
  }

  async function testar() {
    setTestando(true)
    try {
      const resp = await afiliadosServico.testarCredenciaisShopee()
      if (resp.dados?.valido) {
        toast.success('Credenciais válidas! API Shopee respondeu corretamente.')
      } else {
        toast.error(`Credenciais inválidas: ${resp.dados?.erro ?? 'Erro desconhecido'}`)
      }
    } catch {
      toast.error('Erro ao testar credenciais')
    } finally {
      setTestando(false)
    }
  }

  async function remover() {
    if (!confirmarRemover) {
      setConfirmarRemover(true)
      return
    }
    setRemovendo(true)
    try {
      await afiliadosServico.removerCredenciaisShopee()
      setStatus(null)
      setConfirmarRemover(false)
      toast.success('Credenciais removidas.')
    } catch {
      toast.error('Erro ao remover credenciais')
    } finally {
      setRemovendo(false)
    }
  }

  function cancelarEdicao() {
    setModoEdicao(false)
    setForm({ app_id: '', secret_key: '' })
    setMostrarSecret(false)
  }

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center gap-3 shrink-0">
        <Settings className="w-5 h-5 text-brand-600" />
        <div>
          <h1 className="text-lg font-semibold text-gray-900">Configurações</h1>
          <p className="text-sm text-gray-500">Gerencie suas integrações e credenciais</p>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-6">
        <div className="max-w-2xl mx-auto space-y-6">

          {/* Seção Shopee */}
          <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
            <div className="px-6 py-4 border-b border-gray-100 flex items-center gap-3">
              <ShoppingBag className="w-5 h-5 text-orange-500" />
              <div>
                <h2 className="font-semibold text-gray-900">Credenciais Shopee Afiliados</h2>
                <p className="text-sm text-gray-500">
                  Suas chaves pessoais do programa de afiliados Shopee para geração de links comissionados.
                </p>
              </div>
            </div>

            <div className="px-6 py-5">
              {carregando ? (
                <div className="flex items-center gap-2 text-gray-500">
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span className="text-sm">Carregando...</span>
                </div>
              ) : !modoEdicao ? (
                <div className="space-y-4">
                  {/* Status atual */}
                  <div className="flex items-center gap-3 p-4 rounded-lg bg-gray-50 border border-gray-100">
                    {status?.configurado ? (
                      <>
                        <CheckCircle className="w-5 h-5 text-green-500 shrink-0" />
                        <div className="flex-1 min-w-0">
                          <p className="text-sm font-medium text-gray-900">Credenciais configuradas</p>
                          <p className="text-xs text-gray-500">App ID: {status.app_id_prefixo}</p>
                          {status.criado_em && (
                            <p className="text-xs text-gray-400">
                              Salvas em {new Date(status.criado_em).toLocaleDateString('pt-BR')}
                            </p>
                          )}
                        </div>
                        <span className="text-xs px-2 py-0.5 rounded-full bg-green-100 text-green-700 font-medium">
                          {status.status === 'ativo' ? 'Ativo' : status.status}
                        </span>
                      </>
                    ) : (
                      <>
                        <XCircle className="w-5 h-5 text-gray-400 shrink-0" />
                        <div>
                          <p className="text-sm font-medium text-gray-700">Sem credenciais configuradas</p>
                          <p className="text-xs text-gray-500">
                            Os links enviados usarão o link padrão do produto como fallback.
                          </p>
                        </div>
                      </>
                    )}
                  </div>

                  {/* Informativo */}
                  <div className="text-sm text-gray-600 space-y-1">
                    <p>
                      <strong>Por que configurar?</strong> Com suas próprias chaves, os links gerados
                      serão rastreados na sua conta do programa de afiliados Shopee, garantindo que
                      você receba as comissões das vendas realizadas.
                    </p>
                  </div>

                  {/* Ações */}
                  <div className="flex gap-2 pt-2">
                    <button
                      onClick={() => setModoEdicao(true)}
                      className="px-4 py-2 text-sm font-medium text-white bg-brand-600 hover:bg-brand-700 rounded-lg transition-colors"
                    >
                      {status?.configurado ? 'Atualizar credenciais' : 'Configurar credenciais'}
                    </button>

                    {status?.configurado && (
                      <>
                        <button
                          onClick={testar}
                          disabled={testando}
                          className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 hover:bg-gray-50 rounded-lg transition-colors flex items-center gap-1.5 disabled:opacity-50"
                        >
                          {testando ? (
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          ) : (
                            <TestTube2 className="w-3.5 h-3.5" />
                          )}
                          Testar
                        </button>

                        <button
                          onClick={remover}
                          disabled={removendo}
                          className={`px-4 py-2 text-sm font-medium rounded-lg transition-colors flex items-center gap-1.5 disabled:opacity-50 ${
                            confirmarRemover
                              ? 'text-white bg-red-600 hover:bg-red-700'
                              : 'text-red-600 bg-white border border-red-200 hover:bg-red-50'
                          }`}
                          onBlur={() => setConfirmarRemover(false)}
                        >
                          {removendo ? (
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          ) : (
                            <Trash2 className="w-3.5 h-3.5" />
                          )}
                          {confirmarRemover ? 'Confirmar remoção' : 'Remover'}
                        </button>
                      </>
                    )}
                  </div>
                </div>
              ) : (
                /* Formulário de edição */
                <form onSubmit={salvar} className="space-y-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1.5">
                      App ID <span className="text-red-500">*</span>
                    </label>
                    <input
                      type="text"
                      value={form.app_id}
                      onChange={(e) => setForm((f) => ({ ...f, app_id: e.target.value }))}
                      placeholder="Ex: 1234567890"
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-brand-500 focus:border-brand-500 outline-none"
                      autoComplete="off"
                      required
                    />
                    <p className="mt-1 text-xs text-gray-400">
                      Encontre no painel do programa de afiliados Shopee → Ferramentas → App ID
                    </p>
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1.5">
                      Secret Key <span className="text-red-500">*</span>
                    </label>
                    <div className="relative">
                      <input
                        type={mostrarSecret ? 'text' : 'password'}
                        value={form.secret_key}
                        onChange={(e) => setForm((f) => ({ ...f, secret_key: e.target.value }))}
                        placeholder="Sua chave secreta"
                        className="w-full px-3 py-2 pr-10 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-brand-500 focus:border-brand-500 outline-none"
                        autoComplete="new-password"
                        required
                      />
                      <button
                        type="button"
                        onClick={() => setMostrarSecret((v) => !v)}
                        className="absolute right-2.5 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
                      >
                        {mostrarSecret ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                      </button>
                    </div>
                    <p className="mt-1 text-xs text-gray-400">
                      Chave secreta do App. Armazenada com criptografia AES-256 — nunca fica visível após salvar.
                    </p>
                  </div>

                  <div className="flex gap-2 pt-1">
                    <button
                      type="submit"
                      disabled={salvando}
                      className="px-4 py-2 text-sm font-medium text-white bg-brand-600 hover:bg-brand-700 rounded-lg transition-colors flex items-center gap-1.5 disabled:opacity-50"
                    >
                      {salvando && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                      Salvar credenciais
                    </button>
                    <button
                      type="button"
                      onClick={cancelarEdicao}
                      className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 hover:bg-gray-50 rounded-lg transition-colors"
                    >
                      Cancelar
                    </button>
                  </div>
                </form>
              )}
            </div>
          </div>

        </div>
      </div>
    </div>
  )
}
