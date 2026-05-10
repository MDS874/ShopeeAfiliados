import { useRef, useState } from 'react'
import { Package, Upload, FileText, X, RefreshCw, Hash } from 'lucide-react'
import toast from 'react-hot-toast'
import { adminServico } from '../servicos/admin'

/** Valida e normaliza o campo de IDs: aceita apenas dígitos e vírgulas */
function parsearIds(texto: string): string[] | null {
  // Rejeita qualquer caractere que não seja dígito, vírgula ou espaço
  if (/[^0-9,\s]/.test(texto)) return null
  return texto
    .split(',')
    .map((s) => s.trim())
    .filter((s) => /^\d+$/.test(s))
}

export default function PaginaCarregarProdutos() {
  // ── Estado: importação por arquivo ──────────────────────────────────────────
  const [arquivo, setArquivo] = useState<File | null>(null)
  const [importandoArquivo, setImportandoArquivo] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  // ── Estado: importação por texto ────────────────────────────────────────────
  const [textoIds, setTextoIds] = useState('')
  const [erroTexto, setErroTexto] = useState<string | null>(null)
  const [importandoTexto, setImportandoTexto] = useState(false)

  // ── Handlers: arquivo ───────────────────────────────────────────────────────

  function handleArquivo(e: React.ChangeEvent<HTMLInputElement>) {
    setArquivo(e.target.files?.[0] ?? null)
  }

  async function handleImportarArquivo() {
    if (!arquivo) return
    setImportandoArquivo(true)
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
      setImportandoArquivo(false)
    }
  }

  // ── Handlers: texto ─────────────────────────────────────────────────────────

  function handleTextoIds(e: React.ChangeEvent<HTMLTextAreaElement>) {
    const val = e.target.value
    // Bloqueia caracteres inválidos na entrada (apenas dígitos, vírgulas e espaços)
    if (/[^0-9,\s]/.test(val)) {
      setErroTexto('Apenas números e vírgulas são permitidos.')
    } else {
      setErroTexto(null)
    }
    // Filtra os caracteres inválidos antes de salvar no estado
    setTextoIds(val.replace(/[^0-9,\s]/g, ''))
  }

  async function handleImportarTexto() {
    const ids = parsearIds(textoIds)
    if (!ids || ids.length === 0) {
      setErroTexto('Informe pelo menos um ID numérico válido.')
      return
    }
    setErroTexto(null)
    setImportandoTexto(true)
    try {
      const resp = await adminServico.importarIdsShopeeTexto(ids)
      if (resp.dados) {
        toast.success(`${resp.dados.enfileirados} produto(s) enfileirado(s) para consulta`)
        setTextoIds('')
      }
    } catch {
      toast.error('Erro ao enviar os IDs')
    } finally {
      setImportandoTexto(false)
    }
  }

  const idsPreview = parsearIds(textoIds) ?? []

  return (
    <div>
      <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center gap-3 shrink-0">
        <Package className="w-5 h-5 text-brand-600" />
        <div>
          <h1 className="text-lg font-bold text-gray-900">Carregar Produtos</h1>
          <p className="text-sm text-gray-500">
            Importe produtos da Shopee via arquivo ou informando os IDs diretamente
          </p>
        </div>
      </div>
      <div className="p-6 space-y-6 max-w-2xl">
      {/* ── Seção 1: Importar por arquivo ────────────────────────────────── */}
      <div className="card">
        <div className="card-body space-y-4">
          <div className="flex items-center gap-2">
            <Upload className="w-4 h-4 text-gray-400" />
            <h2 className="text-sm font-semibold text-gray-700 uppercase tracking-wider">
              Importar por Arquivo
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
            onClick={handleImportarArquivo}
            disabled={!arquivo || importandoArquivo}
            className="btn btn-primary w-full flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {importandoArquivo ? (
              <RefreshCw className="w-4 h-4 animate-spin" />
            ) : (
              <Upload className="w-4 h-4" />
            )}
            {importandoArquivo ? 'Enfileirando…' : 'Importar IDs'}
          </button>
        </div>
      </div>

      {/* ── Seção 2: Importar por texto ────────────────────────────────────── */}
      <div className="card">
        <div className="card-body space-y-4">
          <div className="flex items-center gap-2">
            <Hash className="w-4 h-4 text-gray-400" />
            <h2 className="text-sm font-semibold text-gray-700 uppercase tracking-wider">
              Importar por IDs (texto)
            </h2>
          </div>

          <p className="text-xs text-gray-500">
            Cole os IDs numéricos separados por vírgula. Apenas dígitos e vírgulas são aceitos —
            qualquer outro caractere será ignorado automaticamente.
          </p>

          <div>
            <textarea
              value={textoIds}
              onChange={handleTextoIds}
              rows={4}
              placeholder="23693414550, 22097936321, 58250554219"
              className={`w-full rounded-lg border px-3 py-2 text-sm font-mono resize-none focus:outline-none focus:ring-2 transition-colors ${
                erroTexto
                  ? 'border-red-300 focus:ring-red-200 bg-red-50'
                  : 'border-gray-200 focus:ring-brand-200 bg-white'
              }`}
            />
            {erroTexto && (
              <p className="mt-1 text-xs text-red-500 flex items-center gap-1">
                <X className="w-3 h-3" />
                {erroTexto}
              </p>
            )}
            {idsPreview.length > 0 && !erroTexto && (
              <p className="mt-1 text-xs text-gray-400">
                {idsPreview.length} ID(s) reconhecido(s)
              </p>
            )}
          </div>

          <button
            onClick={handleImportarTexto}
            disabled={idsPreview.length === 0 || !!erroTexto || importandoTexto}
            className="btn btn-primary w-full flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {importandoTexto ? (
              <RefreshCw className="w-4 h-4 animate-spin" />
            ) : (
              <Hash className="w-4 h-4" />
            )}
            {importandoTexto ? 'Enfileirando…' : `Importar ${idsPreview.length > 0 ? idsPreview.length + ' ID(s)' : 'IDs'}`}
          </button>
        </div>
      </div>
      </div>
    </div>
  )
}
