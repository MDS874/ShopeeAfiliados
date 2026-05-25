import { useState, useRef, KeyboardEvent } from 'react'
import { useNavigate, useLocation, Link } from 'react-router-dom'
import { useAuthStore } from '../contextos/authStore'
import { autenticacaoServico } from '../servicos/autenticacao'
import toast from 'react-hot-toast'
import { ShieldCheck, Zap } from 'lucide-react'

export default function Ativacao() {
  const navigate = useNavigate()
  const location = useLocation()
  const email: string = (location.state as { email?: string })?.email ?? ''
  const salvarToken = useAuthStore((s) => s.salvarToken)

  const [codigo, setCodigo] = useState<string[]>(Array(6).fill(''))
  const [carregando, setCarregando] = useState(false)
  const [reenvioCarregando, setReenvioCarregando] = useState(false)
  const inputs = useRef<(HTMLInputElement | null)[]>([])

  function handleChange(valor: string, index: number) {
    const digito = valor.replace(/\D/g, '').slice(-1)
    const novo = [...codigo]
    novo[index] = digito
    setCodigo(novo)
    if (digito && index < 5) {
      inputs.current[index + 1]?.focus()
    }
  }

  function handleKeyDown(e: KeyboardEvent<HTMLInputElement>, index: number) {
    if (e.key === 'Backspace' && !codigo[index] && index > 0) {
      inputs.current[index - 1]?.focus()
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    const codigoStr = codigo.join('')
    if (codigoStr.length < 6) {
      toast.error('Informe os 6 dígitos do código')
      return
    }
    setCarregando(true)
    try {
      const resposta = await autenticacaoServico.verificarCodigo(email, codigoStr)
      if (resposta.dados?.access_token) {
        salvarToken(resposta.dados.access_token)
        toast.success('Conta verificada com sucesso!')
        navigate('/planos', { replace: true })
      } else {
        toast.error(resposta.erro ?? 'Erro ao verificar código')
      }
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { mensagem?: string } } })?.response?.data?.mensagem ?? 'Código inválido ou expirado'
      toast.error(msg)
    } finally {
      setCarregando(false)
    }
  }

  async function handleReenviar() {
    if (!email) {
      toast.error('E-mail não identificado. Faça o cadastro novamente.')
      return
    }
    setReenvioCarregando(true)
    try {
      await autenticacaoServico.reenviarCodigo(email)
      toast.success('Novo código gerado! Verifique o arquivo codigos_verificacao.txt')
    } catch {
      toast.error('Erro ao reenviar código')
    } finally {
      setReenvioCarregando(false)
    }
  }

  return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center px-4">
      <div className="w-full max-w-md bg-white rounded-2xl shadow-sm border border-gray-200 p-8">
        <div className="flex flex-col items-center mb-8">
          <div className="w-14 h-14 bg-brand-50 rounded-full flex items-center justify-center mb-4">
            <ShieldCheck className="w-7 h-7 text-brand-600" />
          </div>
          <h1 className="text-2xl font-bold text-gray-900">Verifique sua conta</h1>
          {email && (
            <p className="text-sm text-gray-500 mt-2 text-center">
              Enviamos um código de 6 dígitos para <span className="font-semibold text-gray-700">{email}</span>
            </p>
          )}
          <p className="text-xs text-gray-400 mt-1">Consulte o arquivo <code>codigos_verificacao.txt</code> no servidor</p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-6">
          <div className="flex gap-3 justify-center">
            {codigo.map((d, i) => (
              <input
                key={i}
                ref={(el) => { inputs.current[i] = el }}
                type="text"
                inputMode="numeric"
                maxLength={1}
                value={d}
                onChange={(e) => handleChange(e.target.value, i)}
                onKeyDown={(e) => handleKeyDown(e, i)}
                className="w-12 h-14 text-center text-2xl font-bold border border-gray-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-500 focus:border-brand-500 text-gray-900"
              />
            ))}
          </div>

          <button
            type="submit"
            disabled={carregando || codigo.join('').length < 6}
            className="w-full py-3 bg-brand-600 text-white font-semibold rounded-xl hover:bg-brand-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {carregando ? 'Verificando...' : 'Verificar conta'}
          </button>
        </form>

        <div className="mt-6 text-center space-y-3">
          <button
            onClick={handleReenviar}
            disabled={reenvioCarregando}
            className="text-sm text-brand-600 hover:text-brand-700 font-medium disabled:opacity-50"
          >
            {reenvioCarregando ? 'Reenviando...' : 'Reenviar código'}
          </button>
          <div className="text-sm text-gray-400">
            <Link to="/login" className="text-gray-500 hover:text-gray-700">Voltar ao login</Link>
          </div>
        </div>
      </div>

      <div className="absolute top-5 left-6 flex items-center gap-2 text-brand-600">
        <Zap className="w-5 h-5" />
        <span className="font-bold text-sm">AchadinhosIA</span>
      </div>
    </div>
  )
}
