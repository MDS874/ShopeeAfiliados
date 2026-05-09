import asyncio
import google.generativeai as genai
from app.nucleo.config import obter_configuracoes

cfg = obter_configuracoes()
genai.configure(api_key=cfg.gemini_api_key)
print("API Key:", cfg.gemini_api_key[:10] + "..." if cfg.gemini_api_key else "NAO CONFIGURADA")
print("Modelo configurado:", cfg.gemini_model)

async def main():
    modelo = genai.GenerativeModel(
        model_name='gemini-2.5-flash',
        generation_config={
            'temperature': 0.2,
            'max_output_tokens': 500,
            'response_mime_type': 'application/json',
        },
    )
    prompt = 'Produto: Tablet Android. Retorne JSON com is_relevant (bool), relevance_score (0-10), justification (string)'
    try:
        resposta = await asyncio.to_thread(modelo.generate_content, prompt)
        txt = getattr(resposta, 'text', None) or ''
        print('TEXTO_RESPOSTA:', repr(txt[:500]))
        cands = getattr(resposta, 'candidates', []) or []
        print('NUM_CANDIDATES:', len(cands))
        if cands:
            c = cands[0]
            print('FINISH_REASON:', getattr(c, 'finish_reason', 'N/A'))
    except Exception as e:
        print('ERRO:', type(e).__name__, str(e))

asyncio.run(main())
