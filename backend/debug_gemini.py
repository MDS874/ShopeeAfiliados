"""Script de debug para testar Gemini no contexto do worker."""
import asyncio
import sys

sys.path.insert(0, "/app")


async def main():
    from app.modulos.classificador.gemini import ClassificadorGemini
    from app.nucleo.config import obter_configuracoes
    import google.generativeai as genai

    cfg = obter_configuracoes()
    genai.configure(api_key=cfg.gemini_api_key)

    c = ClassificadorGemini()
    print("Modelos candidatos:", c._modelos_candidatos)

    modelo = genai.GenerativeModel(
        model_name="gemini-2.5-flash",
        generation_config={
            "temperature": 0.2,
            "max_output_tokens": 1500,
            "response_mime_type": "application/json",
        },
    )
    prompt = 'Responda APENAS com JSON: {"is_relevant": true, "relevance_score": 8.0, "justification": "teste", "offer_text": "oferta"}'
    resp = await asyncio.to_thread(modelo.generate_content, prompt)
    print("finish_reason:", resp.candidates[0].finish_reason)
    try:
        t = resp.text
        print("text[:200]:", str(t)[:200])
    except Exception as e:
        print("ERRO ao acessar .text:", e)
        d = resp.to_dict()
        print("candidates:", d.get("candidates", [])[:1])


asyncio.run(main())
