"""Busca de fotos ilustrativas com licença livre para as matérias (banco de imagens Pexels).

Por que não usar as fotos dos jornais? Fotos jornalísticas têm direito autoral do fotógrafo e do veículo.
O Pexels oferece fotos de uso livre, inclusive comercial. Crie uma chave gratuita em https://www.pexels.com/api/
e cadastre-a como PEXELS_API_KEY (variável de ambiente ou secret do GitHub).
"""
import json
import logging
import os
import urllib.parse
import urllib.request

log = logging.getLogger("pulso.imagens")


def buscar_foto(consulta: str, usados: set[str] | None = None) -> dict | None:
    """Devolve {"url", "url_pequena", "credito", "alt"} de uma foto horizontal, ou None."""
    chave = os.environ.get("PEXELS_API_KEY")
    if not chave or not consulta:
        return None
    url = "https://api.pexels.com/v1/search?" + urllib.parse.urlencode(
        {"query": consulta, "orientation": "landscape", "per_page": 15, "locale": "pt-BR"})
    try:
        req = urllib.request.Request(url, headers={"Authorization": chave, "User-Agent": "ExpressoES/1.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            fotos = json.load(r).get("photos", [])
    except Exception as e:  # noqa: BLE001
        log.warning("Pexels indisponível para '%s': %s", consulta, e)
        return None
    usados = usados or set()
    for f in fotos:
        if f["src"]["landscape"] in usados:
            continue  # evita repetir a mesma foto em matérias diferentes
        return {
            "url": f["src"]["landscape"],          # 1200 x 627, bom para capa e compartilhamento
            "url_pequena": f["src"]["medium"],
            "credito": f"{f.get('photographer', 'Pexels')}/Pexels",
            "alt": f.get("alt") or consulta,
            "ilustrativa": True,
        }
    return None
