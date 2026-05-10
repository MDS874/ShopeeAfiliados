/**
 * Serviço: Categorias Canônicas (store-agnostic)
 * Taxonomia própria com 16 macros e ~65 folhas, independente de loja.
 */
import api from './api'
import { RespostaBase } from '../tipos'

export interface CategoriaMacro {
  id: number
  slug: string
  nome: string
  ordem: number
}

export interface CategoriaFolha {
  id: number
  slug: string
  nome: string
  parent_id: number
  ordem: number
}

export interface CategoriaCanonica {
  id: number
  slug: string
  nome: string
  parent_id: number | null
  ordem: number
  is_macro: boolean
}

/** Lista todas as categorias (macros + folhas) */
export const listarTodasCategorias = async (): Promise<RespostaBase<CategoriaCanonica[]>> => {
  const { data } = await api.get<RespostaBase<CategoriaCanonica[]>>('/categorias')
  return data
}

/** Lista apenas macrocategorias (nível raiz) */
export const listarMacros = async (): Promise<RespostaBase<CategoriaMacro[]>> => {
  const { data } = await api.get<RespostaBase<CategoriaMacro[]>>('/categorias/macros')
  return data
}

/** Lista apenas folhas (selecionáveis pelo usuário) */
export const listarFolhas = async (): Promise<RespostaBase<CategoriaFolha[]>> => {
  const { data } = await api.get<RespostaBase<CategoriaFolha[]>>('/categorias/folhas')
  return data
}

/**
 * Agrupa folhas por macro.
 * Retorna { macroId: { macro, folhas[] } }
 */
export function agruparPorMacro(
  todas: CategoriaCanonica[]
): Map<number, { macro: CategoriaMacro; folhas: CategoriaFolha[] }> {
  const macros = todas.filter((c) => c.is_macro) as CategoriaMacro[]
  const folhas = todas.filter((c) => !c.is_macro) as CategoriaFolha[]
  const mapa = new Map<number, { macro: CategoriaMacro; folhas: CategoriaFolha[] }>()
  for (const macro of macros) {
    mapa.set(macro.id, {
      macro,
      folhas: folhas.filter((f) => f.parent_id === macro.id).sort((a, b) => a.ordem - b.ordem),
    })
  }
  return mapa
}
