import { useEffect, useRef, useState } from 'react'
import { Settings, ToggleLeft, ToggleRight, RefreshCw, Upload, FileText, X } from 'lucide-react'
import toast from 'react-hot-toast'
import { adminServico } from '../../servicos/admin'
import type { FeatureFlag } from '../../tipos'

const LABELS: Record<string, string> = {
  scraping_shopee_auto: 'Busca Automática Shopee',
}

export default function PaginaAdminConfig() {
  const [flags, setFlags] = useState<FeatureFlag[]>([])
  const [carregando, setCarregando] = useState(true)
  const [salvando, setSalvando] = useState<string | null>(null)

  // Import IDs state
  const [arquivo, setArquivo] = useState<File | null>(null)
  const [importando, setImportando] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    carregar()
  }, [])

  async function carregar() {
    setCarregando(true)
    try {
      const resp = await adminServico.listarFlags()
      if (resp.dados) setFlags(resp.dados)
    } catch {
      toast.error('Erro ao carregar configurações')
    } finally {
      setCarregando(false)
    }
  }

  async function toggleFlag(flag: FeatureFlag) {
    setSalvando(flag.nome)
    const novoValor = !flag.ativo
    try {
      const resp = await adminServico.atualizarFlag(flag.nome, novoValor)
      if (resp.dados) {
        setFlags((prev) => prev.map((f) => (f.nome === flag.nome ? resp.dados! : f)))
        toast.success(novoValor ? 'Funcionalidade ativada' : 'Funcionalidade pausada')
      }
    } catch {
      toast.error('Erro ao atualizar a configuração')
    } finally {
      setSalvando(null)
    }
  }

  async function handleImportar() {
    if (!arquivo) return
    setImportando(true)
    try {
      const resp = await adminServico.importarIdsShopee(arquivo)
      if (resp.dados) {
        toast.success(`${resp.dados.enfileirados} produto(s) enfileirado(s) para consulta`)
        setArquivo(null)
        if (inputRef.current) inputRef.current.value = ''
      }
    } catch {
      toast.error('Erro ao enviar o arquivo')
    } finally {
      setImportando(false)
    }
  }

  function handleArquivo(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0] ?? null
    setArquivo(f)
  }

  return (
    <div>
      <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <Settings className="w-5 h-5 text-brand-600" />
          <div>
            <h1 className="text-lg font-bold text-gray-900">Configurações do Sistema</h1>
            <p className="text-sm text-gray-500">Ative ou pause funcionalidades em tempo real</p>
          </div>
        </div>
        <button
          onClick={carregar}
          disabled={carregando}
          className="p-2 text-gray-400 hover:text-gray-600 rounded-lg hover:bg-gray-100 transition-colors"
          title="Recarregar"
        >
          <RefreshCw className={`w-5 h-5 ${carregando ? 'animate-spin' : ''}`} />
        </button>
      </div>
      <div className="p-6 space-y-6 max-w-2xl">

      {/* Feature flags */}
      <div className="card">
        <div className="card-body divide-y divide-gray-100">
          <div className="flex items-center gap-2 pb-3">
            <Settings className="w-4 h-4 text-gray-400" />
            <h2 className="text-sm font-semibold text-gray-700 uppercase tracking-wider">
              Automações
            </h2>
          </div>

          {carregando ? (
            <div className="py-8 text-center text-sm text-gray-400">Carregando...</div>
          ) : flags.length === 0 ? (
            <div className="py-8 text-center text-sm text-gray-400">
              Nenhuma configuração disponível
            </div>
          ) : (
            flags.map((flag) => (
              <div key={flag.nome} className="flex items-center justify-between py-4">
                <div className="flex-1 min-w-0 pr-6">
                  <p className="text-sm font-medium text-gray-900">
                    {LABELS[flag.nome] ?? flag.nome}
                  </p>
                  <p className="text-xs text-gray-500 mt-0.5">{flag.descricao}</p>
                </div>
                <button
                  onClick={() => toggleFlag(flag)}
                  disabled={salvando === flag.nome}
                  className="shrink-0 focus:outline-none disabled:opacity-60 disabled:cursor-not-allowed transition-opacity"
                  title={flag.ativo ? 'Clique para pausar' : 'Clique para ativar'}
                >
                  {flag.ativo ? (
                    <ToggleRight className="w-9 h-9 text-brand-600" />
                  ) : (
                    <ToggleLeft className="w-9 h-9 text-gray-300" />
                  )}
                </button>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Import por IDs */}
      <div className="card">
        <div className="card-body space-y-4">
          <div className="flex items-center gap-2">
            <Upload className="w-4 h-4 text-gray-400" />
            <h2 className="text-sm font-semibold text-gray-700 uppercase tracking-wider">
              Importar Produtos por ID Shopee
            </h2>
          </div>

          <p className="text-xs text-gray-500">
            Envie um arquivo <code className="bg-gray-100 px-1 rounded">.txt</code> ou{' '}
            <code className="bg-gray-100 px-1 rounded">.json</code> com uma lista de item IDs da
            Shopee. O sistema consultará cada produto individualmente na API de afiliados e o
            salvará para análise.
          </p>

          <div className="p-3 rounded-lg bg-gray-50 border border-dashed border-gray-200 text-xs text-gray-400 font-mono">
            {`['23693414550', '22097936321', '58250554219', ...]`}
          </div>

          {/* File picker */}
          <div className="flex items-center gap-3">
            <label className="flex-1">
              <input
                ref={inputRef}
                type="file"
                accept=".txt,.json"
                className="hidden"
                onChange={handleArquivo}
              />
              <div
                onClick={() => inputRef.current?.click()}
                className="cursor-pointer flex items-center gap-2 px-4 py-2.5 rounded-lg border border-gray-200 bg-white hover:bg-gray-50 transition-colors text-sm text-gray-600"
              >
                <FileText className="w-4 h-4 text-gray-400" />
                {arquivo ? (
                  <span className="truncate text-gray-800">{arquivo.name}</span>
                ) : (
                  <span>Escolher arquivo…</span>
                )}
              </div>
            </label>

            {arquivo && (
              <button
                onClick={() => {
                  setArquivo(null)
                  if (inputRef.current) inputRef.current.value = ''
                }}
                className="p-2 text-gray-400 hover:text-gray-600 rounded-lg hover:bg-gray-100"
                title="Remover arquivo"
              >
                <X className="w-4 h-4" />
              </button>
            )}
          </div>

          <button
            onClick={handleImportar}
            disabled={!arquivo || importando}
            className="btn btn-primary w-full flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {importando ? (
              <RefreshCw className="w-4 h-4 animate-spin" />
            ) : (
              <Upload className="w-4 h-4" />
            )}
            {importando ? 'Enfileirando…' : 'Importar IDs'}
          </button>
        </div>
      </div>
      </div>
    </div>
  )
}
