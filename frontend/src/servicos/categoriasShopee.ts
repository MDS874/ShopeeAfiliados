/**
 * Serviço: Categorias Shopee
 * Cliente HTTP para endpoints de categorias Shopee
 */
import api from './api';
import { RespostaBase } from '../tipos';

export interface CategoriaShopee {
  id: number;
  categoria: string;
  subcategoria: string;
  nivel3: string | null;
}

export interface CategoriaPrincipal {
  id: number;
  categoria: string;
}

export interface SubcategoriaItem {
  id: number;
  subcategoria: string;
  id_categoria: number;
}

export interface Nivel3Item {
  id: number;
  nivel3: string;
  id_subcategoria: number;
}

/**
 * Lista todas as categorias (com filtros opcionais)
 */
export const listarCategorias = async (
  categoria?: string,
  subcategoria?: string
): Promise<RespostaBase<CategoriaShopee[]>> => {
  const params = new URLSearchParams();
  if (categoria) params.append('categoria', categoria);
  if (subcategoria) params.append('subcategoria', subcategoria);
  
  const { data } = await api.get<RespostaBase<CategoriaShopee[]>>(
    `/categorias-shopee?${params.toString()}`
  );
  return data;
};

/**
 * Lista categorias principais (Level 1)
 */
export const listarCategoriasPrincipais = async (): Promise<RespostaBase<CategoriaPrincipal[]>> => {
  const { data } = await api.get<RespostaBase<CategoriaPrincipal[]>>('/categorias-shopee/categorias');
  return data;
};

/**
 * Lista subcategorias de uma categoria pelo seu ID
 */
export const listarSubcategorias = async (id_categoria: number): Promise<RespostaBase<SubcategoriaItem[]>> => {
  const { data } = await api.get<RespostaBase<SubcategoriaItem[]>>(
    `/categorias-shopee/subcategorias?id_categoria=${id_categoria}`
  );
  return data;
};

/**
 * Lista níveis 3 de uma subcategoria pelo seu ID
 */
export const listarNiveis3 = async (id_subcategoria: number): Promise<RespostaBase<Nivel3Item[]>> => {
  const { data } = await api.get<RespostaBase<Nivel3Item[]>>(
    `/categorias-shopee/niveis3?id_subcategoria=${id_subcategoria}`
  );
  return data;
};
