import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { useAuthStore } from './contextos/authStore'
import LayoutAutenticado from './componentes/layout/LayoutAutenticado'
import PaginaLogin from './paginas/Login'
import PaginaRegistro from './paginas/Registro'
import PaginaDashboard from './paginas/Dashboard'
import PaginaPersonas from './paginas/Personas'
import PaginaGrupos from './paginas/Grupos'
import PaginaCobranca from './paginas/Cobranca'
import PaginaNaoEncontrada from './paginas/NaoEncontrada'

/** Rota protegida — redireciona para /login se não autenticado */
function RotaProtegida({ children }: { children: React.ReactNode }) {
  const autenticado = useAuthStore((s) => s.autenticado)
  return autenticado ? <>{children}</> : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* Rotas públicas */}
        <Route path="/login" element={<PaginaLogin />} />
        <Route path="/registro" element={<PaginaRegistro />} />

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
          <Route path="personas" element={<PaginaPersonas />} />
          <Route path="grupos" element={<PaginaGrupos />} />
          <Route path="cobranca" element={<PaginaCobranca />} />
        </Route>

        {/* 404 */}
        <Route path="*" element={<PaginaNaoEncontrada />} />
      </Routes>
    </BrowserRouter>
  )
}
