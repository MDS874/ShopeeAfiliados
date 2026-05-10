import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Search, Users, Shield, ChevronRight } from 'lucide-react'
import toast from 'react-hot-toast'
import { adminServico } from '../../servicos/admin'
import type { AdminUsuarioLista } from '../../tipos'

const STATUS_CORES: Record<string, string> = {
  ativo: 'bg-green-100 text-green-700',
  suspenso: 'bg-yellow-100 text-yellow-700',
  cancelado: 'bg-red-100 text-red-700',
}

export default function PaginaAdminUsuarios() {
  const [usuarios, setUsuarios] = useState<AdminUsuarioLista[]>([])
  const [carregando, setCarregando] = useState(true)
  const [busca, setBusca] = useState('')
  const [statusFiltro, setStatusFiltro] = useState('')

  useEffect(() => {
    carregar()
  }, [statusFiltro])

  async function carregar() {
    setCarregando(true)
    try {
      const params: Record<string, string | number> = { por_pagina: 200 }
      if (busca) params.busca = busca
      if (statusFiltro) params.status = statusFiltro
      const resp = await adminServico.listarUsuarios(params)
      if (resp.dados) setUsuarios(resp.dados)
    } catch {
      toast.error('Erro ao carregar usuários')
    } finally {
      setCarregando(false)
    }
  }

  function handleBusca(e: React.FormEvent) {
    e.preventDefault()
    carregar()
  }

  return (
    <div>
      <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center gap-3 shrink-0">
        <Users className="w-5 h-5 text-brand-600" />
        <div>
          <h1 className="text-lg font-bold text-gray-900">Gerenciar Usuários</h1>
          <p className="text-sm text-gray-500">Visualize e gerencie os usuários da plataforma</p>
        </div>
      </div>
      <div className="p-6 space-y-6">

      {/* Filtros */}
      <div className="flex flex-col sm:flex-row gap-3">
        <form onSubmit={handleBusca} className="flex-1 relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input
            type="text"
            placeholder="Buscar por nome ou email..."
            className="input pl-10 w-full"
            value={busca}
            onChange={(e) => setBusca(e.target.value)}
          />
        </form>
        <select
          className="input w-auto"
          value={statusFiltro}
          onChange={(e) => setStatusFiltro(e.target.value)}
        >
          <option value="">Todos os status</option>
          <option value="ativo">Ativo</option>
          <option value="suspenso">Suspenso</option>
          <option value="cancelado">Cancelado</option>
        </select>
      </div>

      {/* Tabela */}
      {carregando ? (
        <div className="flex items-center justify-center h-40 text-gray-400">Carregando...</div>
      ) : usuarios.length === 0 ? (
        <div className="card">
          <div className="card-body text-center py-12">
            <Users className="w-12 h-12 text-gray-300 mx-auto mb-3" />
            <p className="text-gray-500">Nenhum usuário encontrado</p>
          </div>
        </div>
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-gray-200 bg-gray-50">
                  <th className="text-left text-xs font-medium text-gray-500 uppercase px-4 py-3">
                    Usuário
                  </th>
                  <th className="text-left text-xs font-medium text-gray-500 uppercase px-4 py-3">
                    Status
                  </th>
                  <th className="text-left text-xs font-medium text-gray-500 uppercase px-4 py-3">
                    Plano
                  </th>
                  <th className="text-center text-xs font-medium text-gray-500 uppercase px-4 py-3">
                    Personas
                  </th>
                  <th className="text-center text-xs font-medium text-gray-500 uppercase px-4 py-3">
                    Grupos
                  </th>
                  <th className="text-left text-xs font-medium text-gray-500 uppercase px-4 py-3">
                    Cadastro
                  </th>
                  <th className="px-4 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {usuarios.map((u) => (
                  <tr key={u.id} className="hover:bg-gray-50 transition-colors">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <div className="w-9 h-9 rounded-full bg-brand-100 flex items-center justify-center text-brand-700 font-semibold text-sm shrink-0">
                          {u.nome.charAt(0).toUpperCase()}
                        </div>
                        <div className="min-w-0">
                          <p className="text-sm font-medium text-gray-900 truncate flex items-center gap-1.5">
                            {u.nome}
                            {u.perfil_admin && (
                              <Shield className="w-3.5 h-3.5 text-amber-500" />
                            )}
                          </p>
                          <p className="text-xs text-gray-500 truncate">{u.email}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex text-xs font-medium px-2 py-0.5 rounded-full ${STATUS_CORES[u.status] ?? 'bg-gray-100 text-gray-600'}`}
                      >
                        {u.status}
                        {u.em_trial && ' (trial)'}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-sm text-gray-700">
                      {u.plano?.nome ?? 'Free'}
                    </td>
                    <td className="px-4 py-3 text-sm text-center text-gray-700">
                      {u.total_personas}
                    </td>
                    <td className="px-4 py-3 text-sm text-center text-gray-700">
                      {u.total_grupos}
                    </td>
                    <td className="px-4 py-3 text-xs text-gray-500">
                      {new Date(u.criado_em).toLocaleDateString('pt-BR')}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        to={`/admin/usuarios/${u.id}`}
                        className="text-brand-600 hover:text-brand-700 inline-flex items-center gap-1 text-sm"
                      >
                        Ver <ChevronRight className="w-4 h-4" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      </div>
    </div>
  )
}
