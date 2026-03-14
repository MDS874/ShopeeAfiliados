import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Bot, Eye, EyeOff } from 'lucide-react'
import toast from 'react-hot-toast'
import { autenticacaoServico } from '../servicos/autenticacao'
import { useAuthStore } from '../contextos/authStore'

const schema = z.object({
  email: z.string().email('E-mail inválido'),
  senha: z.string().min(6, 'Mínimo 6 caracteres'),
})

type LoginForm = z.infer<typeof schema>

export default function PaginaLogin() {
  const [verSenha, setVerSenha] = useState(false)
  const [carregando, setCarregando] = useState(false)
  const { salvarToken, salvarUsuario } = useAuthStore()
  const navigate = useNavigate()

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginForm>({ resolver: zodResolver(schema) })

  async function onSubmit(dados: LoginForm) {
    setCarregando(true)
    try {
      const resposta = await autenticacaoServico.login(dados)
      if (resposta.sucesso && resposta.dados) {
        salvarToken(resposta.dados.access_token)
        const me = await autenticacaoServico.obterUsuarioAtual()
        if (me.dados) salvarUsuario(me.dados)
        navigate('/dashboard')
      } else {
        toast.error(resposta.mensagem ?? 'Credenciais inválidas')
      }
    } catch {
      toast.error('Erro ao fazer login. Tente novamente.')
    } finally {
      setCarregando(false)
    }
  }

  return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center px-4">
      <div className="w-full max-w-md">
        {/* Logo */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-12 h-12 bg-brand-600 rounded-xl mb-3">
            <Bot className="w-7 h-7 text-white" />
          </div>
          <h1 className="text-2xl font-bold text-gray-900">AfiliadoIA</h1>
          <p className="text-sm text-gray-500 mt-1">Faça login na sua conta</p>
        </div>

        {/* Formulário */}
        <div className="card">
          <div className="card-body">
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
              <div>
                <label className="label">E-mail</label>
                <input
                  type="email"
                  placeholder="seu@email.com"
                  className={`input ${errors.email ? 'input-erro' : ''}`}
                  {...register('email')}
                />
                {errors.email && (
                  <p className="mt-1 text-xs text-red-600">{errors.email.message}</p>
                )}
              </div>

              <div>
                <label className="label">Senha</label>
                <div className="relative">
                  <input
                    type={verSenha ? 'text' : 'password'}
                    placeholder="••••••••"
                    className={`input pr-10 ${errors.senha ? 'input-erro' : ''}`}
                    {...register('senha')}
                  />
                  <button
                    type="button"
                    onClick={() => setVerSenha(!verSenha)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
                  >
                    {verSenha ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
                {errors.senha && (
                  <p className="mt-1 text-xs text-red-600">{errors.senha.message}</p>
                )}
              </div>

              <button type="submit" className="btn-primario w-full" disabled={carregando}>
                {carregando ? 'Entrando...' : 'Entrar'}
              </button>
            </form>
          </div>
        </div>

        <p className="text-center text-sm text-gray-500 mt-4">
          Não tem conta?{' '}
          <Link to="/registro" className="text-brand-600 hover:text-brand-700 font-medium">
            Criar conta grátis
          </Link>
        </p>
      </div>
    </div>
  )
}
