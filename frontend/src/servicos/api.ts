/**
 * Cliente HTTP centralizado (Axios).
 * Injeta automaticamente o token JWT no header Authorization.
 * Redireciona para /login em caso de 401 (uma única vez).
 */
import axios, { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'
import { useAuthStore } from '../contextos/authStore'

const api = axios.create({
  baseURL: '/api',
  timeout: 30_000,
  headers: {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  },
})

// ── Interceptor de requisição — injeta token ──────────────────────────────

api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = useAuthStore.getState().token
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// ── Interceptor de resposta — trata 401 globalmente ──────────────────────

/** Flag para evitar múltiplos redirects simultâneos (ex.: Promise.all com 5 chamadas) */
let isRedirecting = false

api.interceptors.response.use(
  (response: AxiosResponse) => response,
  (error: AxiosError) => {
    if (error.response?.status === 401 && !isRedirecting) {
      const state = useAuthStore.getState()
      if (state.autenticado) {
        isRedirecting = true
        state.logout()
        // Evita loop se já estiver na tela de login
        if (!window.location.pathname.startsWith('/login')) {
          window.location.href = '/login'
        }
        // Reset flag após breve delay (caso o redirect não recarregue a página)
        setTimeout(() => { isRedirecting = false }, 2000)
      }
    }
    return Promise.reject(error)
  },
)

export default api
