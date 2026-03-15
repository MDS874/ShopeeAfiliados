/**
 * Zustand store de autenticação.
 * Persiste token, autenticado e usuario no localStorage.
 * Expõe _hasHydrated para que a UI aguarde a reidratação antes de avaliar rotas.
 */
import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { UsuarioResposta } from '../tipos'

interface AuthState {
  token: string | null
  usuario: UsuarioResposta | null
  autenticado: boolean
  /** true depois que o persist terminou de ler o localStorage */
  _hasHydrated: boolean
  salvarToken: (token: string) => void
  salvarUsuario: (usuario: UsuarioResposta) => void
  logout: () => void
  setHasHydrated: (v: boolean) => void
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      token: null,
      usuario: null,
      autenticado: false,
      _hasHydrated: false,

      salvarToken(token) {
        set({ token, autenticado: true })
      },

      salvarUsuario(usuario) {
        set({ usuario })
      },

      logout() {
        set({ token: null, usuario: null, autenticado: false })
      },

      setHasHydrated(v) {
        set({ _hasHydrated: v })
      },
    }),
    {
      name: 'afiliadoia-auth',
      partialize: (state) => ({
        token: state.token,
        autenticado: state.autenticado,
        usuario: state.usuario,
      }),
      onRehydrateStorage: () => (state) => {
        state?.setHasHydrated(true)
      },
    },
  ),
)
