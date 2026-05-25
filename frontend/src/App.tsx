import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { useEffect } from 'react'
import { Loader2 } from 'lucide-react'
import { useAuthStore } from './contextos/authStore'
import { autenticacaoServico } from './servicos/autenticacao'
import LayoutAutenticado from './componentes/layout/LayoutAutenticado'
import PaginaLogin from './paginas/Login'
import PaginaRegistro from './paginas/Registro'
import PaginaAtivacao from './paginas/Ativacao'
import PaginaSelecionarPlano from './paginas/SelecionarPlano'
import PaginaDashboard from './paginas/Dashboard'
import PaginaPersonas from './paginas/Personas'
import PaginaGrupos from './paginas/Grupos'
import PaginaCobranca from './paginas/Cobranca'
import PaginaNaoEncontrada from './paginas/NaoEncontrada'
import PaginaAdminDashboard from './paginas/admin/AdminDashboard'
import PaginaAdminUsuarios from './paginas/admin/AdminUsuarios'
import PaginaAdminUsuarioDetalhe from './paginas/admin/AdminUsuarioDetalhe'
import PaginaAdminConfig from './paginas/admin/AdminConfig'
import PaginaAdminWhatsApp from './paginas/admin/AdminWhatsApp'
import PaginaAdminMonitoramento from './paginas/admin/AdminMonitoramento'
import PaginaAdminSessoesWhatsApp from './paginas/admin/AdminSessoesWhatsApp'
import PaginaWhatsApp from './paginas/WhatsApp'
import PaginaOfertas from './paginas/Ofertas'
import PaginaMonitoramento from './paginas/Monitoramento'
import PaginaCampanhas from './paginas/Campanhas'
import PaginaCarregarProdutos from './paginas/CarregarProdutos'
import PaginaListaEnvio from './paginas/ListaEnvio'
import PaginaConfiguracoes from './paginas/Configuracoes'

/**
 * Aguarda o Zustand persist reidratar o estado do localStorage
 * antes de avaliar qualquer rota. Evita redirect falso para /login.
 */
function HydrationGate({ children }: { children: React.ReactNode }) {
  const hasHydrated = useAuthStore((s) => s._hasHydrated)
  if (!hasHydrated) {
    return (
      <div className="flex h-screen items-center justify-center bg-gray-50">
        <Loader2 className="w-8 h-8 animate-spin text-brand-600" />
      </div>
    )
  }
  return <>{children}</>
}

/**
 * Atualiza dados do usuário em background quando autenticado.
 * Não bloqueia a renderização — o usuario já vem do localStorage persist.
 */
function UserRefresher({ children }: { children: React.ReactNode }) {
  const autenticado = useAuthStore((s) => s.autenticado)
  const token = useAuthStore((s) => s.token)
  const salvarUsuario = useAuthStore((s) => s.salvarUsuario)

  useEffect(() => {
    if (autenticado && token) {
      autenticacaoServico.obterUsuarioAtual()
        .then((resp) => {
          if (resp.dados) salvarUsuario(resp.dados)
        })
        .catch(() => {
          // 401 é tratado pelo interceptor do axios — não precisa fazer nada aqui
        })
    }
  }, [autenticado, token, salvarUsuario])

  return <>{children}</>
}

/** Rota protegida — redireciona para /login se não autenticado */
function RotaProtegida({ children }: { children: React.ReactNode }) {
  const autenticado = useAuthStore((s) => s.autenticado)
  return autenticado ? <>{children}</> : <Navigate to="/login" replace />
}

/** Rota protegida para admin — exibe 404 se não for admin (sem revelar que a rota existe) */
function RotaAdmin({ children }: { children: React.ReactNode }) {
  const autenticado = useAuthStore((s) => s.autenticado)
  const usuario = useAuthStore((s) => s.usuario)
  if (!autenticado) return <Navigate to="/login" replace />
  if (!usuario?.perfil_admin) return <PaginaNaoEncontrada />
  return <>{children}</>
}

export default function App() {
  return (
    <BrowserRouter>
      <HydrationGate>
        <UserRefresher>
          <Routes>
            {/* Rotas públicas */}
            <Route path="/login" element={<PaginaLogin />} />
            <Route path="/registro" element={<PaginaRegistro />} />
            <Route path="/ativacao" element={<PaginaAtivacao />} />
            <Route
              path="/planos"
              element={
                <RotaProtegida>
                  <PaginaSelecionarPlano />
                </RotaProtegida>
              }
            />

            {/* Rotas protegidas com layout */}
            <Route
              path="/"
              element={
                <RotaProtegida>
                  <LayoutAutenticado />
                </RotaProtegida>
              }
            >
              <Route index element={<Navigate to="/dashboard" replace />} />
              <Route path="dashboard" element={<PaginaDashboard />} />
              <Route path="whatsapp" element={<PaginaWhatsApp />} />
              <Route path="grupos" element={<PaginaGrupos />} />
              <Route path="personas" element={<PaginaPersonas />} />
              <Route path="ofertas" element={<PaginaOfertas />} />
              <Route path="carregar-produtos" element={<RotaAdmin><PaginaCarregarProdutos /></RotaAdmin>} />
              <Route path="campanhas" element={<PaginaCampanhas />} />
              <Route path="monitoramento" element={<PaginaMonitoramento />} />
              <Route path="lista-envio" element={<PaginaListaEnvio />} />
              <Route path="cobranca" element={<PaginaCobranca />} />
              <Route path="configuracoes" element={<PaginaConfiguracoes />} />

              {/* Rotas admin (dentro do layout autenticado, com guard extra) */}
              <Route path="admin" element={<RotaAdmin><Navigate to="/admin/dashboard" replace /></RotaAdmin>} />
              <Route path="admin/dashboard" element={<RotaAdmin><PaginaAdminDashboard /></RotaAdmin>} />
              <Route path="admin/usuarios" element={<RotaAdmin><PaginaAdminUsuarios /></RotaAdmin>} />
              <Route path="admin/usuarios/:id" element={<RotaAdmin><PaginaAdminUsuarioDetalhe /></RotaAdmin>} />
              <Route path="admin/config" element={<RotaAdmin><PaginaAdminConfig /></RotaAdmin>} />
              <Route path="admin/whatsapp" element={<RotaAdmin><PaginaAdminWhatsApp /></RotaAdmin>} />
              <Route path="admin/monitoramento" element={<RotaAdmin><PaginaAdminMonitoramento /></RotaAdmin>} />
              <Route path="admin/sessoes-whatsapp" element={<RotaAdmin><PaginaAdminSessoesWhatsApp /></RotaAdmin>} />
            </Route>

            {/* 404 */}
            <Route path="*" element={<PaginaNaoEncontrada />} />
          </Routes>
        </UserRefresher>
      </HydrationGate>
    </BrowserRouter>
  )
}
