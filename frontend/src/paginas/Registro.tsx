import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Bot } from 'lucide-react'
import toast from 'react-hot-toast'
import { autenticacaoServico } from '../servicos/autenticacao'

const schema = z.object({
  nome: z.string().min(3, 'Mínimo 3 caracteres'),
  email: z.string().email('E-mail inválido'),
  telefone: z.string().min(8, 'Telefone inválido').max(20),
  senha: z
    .string()
    .min(8, 'Mínimo 8 caracteres')
    .regex(/[A-Z]/, 'Precisa de uma letra maiúscula')
    .regex(/[0-9]/, 'Precisa de um número'),
  confirmar_senha: z.string(),
}).refine((d) => d.senha === d.confirmar_senha, {
  path: ['confirmar_senha'],
  message: 'Senhas não coincidem',
})

type RegistroForm = z.infer<typeof schema>

export default function PaginaRegistro() {
  const [carregando, setCarregando] = useState(false)
  const navigate = useNavigate()

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<RegistroForm>({ resolver: zodResolver(schema) })

  async function onSubmit({ nome, email, telefone, senha }: RegistroForm) {
    setCarregando(true)
    try {
      const resposta = await autenticacaoServico.registrar({ nome, email, telefone, senha })
      if (!resposta.erro) {
        toast.success('Conta criada! Verifique seu código de ativação.')
        navigate('/ativacao', { state: { email } })
      } else {
        toast.error(resposta.erro ?? 'Erro ao criar conta')
      }
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? 'Erro inesperado. Tente novamente.'
      toast.error(msg)
    } finally {
      setCarregando(false)
    }
  }

  return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center px-4 py-8">
      <div className="w-full max-w-md">
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-12 h-12 bg-brand-600 rounded-xl mb-3">
            <Bot className="w-7 h-7 text-white" />
          </div>
          <h1 className="text-2xl font-bold text-gray-900">Criar conta grátis</h1>
          <p className="text-sm text-gray-500 mt-1">7 dias de trial inclusos</p>
        </div>

        <div className="card">
          <div className="card-body">
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
              {[
                { campo: 'nome', label: 'Seu nome', type: 'text', placeholder: 'João Silva' },
                { campo: 'email', label: 'E-mail', type: 'email', placeholder: 'joao@email.com' },
                { campo: 'telefone', label: 'Telefone / WhatsApp', type: 'tel', placeholder: '+55 11 99999-9999' },
                { campo: 'senha', label: 'Senha', type: 'password', placeholder: '••••••••' },
                { campo: 'confirmar_senha', label: 'Confirmar senha', type: 'password', placeholder: '••••••••' },
              ].map(({ campo, label, type, placeholder }) => (
                <div key={campo}>
                  <label className="label">{label}</label>
                  <input
                    type={type}
                    placeholder={placeholder}
                    className={`input ${errors[campo as keyof RegistroForm] ? 'input-erro' : ''}`}
                    {...register(campo as keyof RegistroForm)}
                  />
                  {errors[campo as keyof RegistroForm] && (
                    <p className="mt-1 text-xs text-red-600">
                      {errors[campo as keyof RegistroForm]?.message}
                    </p>
                  )}
                </div>
              ))}

              <button type="submit" className="btn-primario w-full" disabled={carregando}>
                {carregando ? 'Criando conta...' : 'Criar conta'}
              </button>
            </form>
          </div>
        </div>

        <p className="text-center text-sm text-gray-500 mt-4">
          Já tem conta?{' '}
          <Link to="/login" className="text-brand-600 hover:text-brand-700 font-medium">
            Fazer login
          </Link>
        </p>
      </div>
    </div>
  )
}

