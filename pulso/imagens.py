"""Busca de fotos ilustrativas com licença livre para as matérias.

Bancos suportados (escolha em config.yaml → imagens.fonte):
  unsplash -> chave gratuita em https://unsplash.com/oauth/applications  (secret UNSPLASH_ACCESS_KEY)
              Regras do Unsplash: usar o endereço original da foto, registrar o "download" e creditar o fotógrafo.
  pexels   -> chave em https://www.pexels.com/api/ (secret PEXELS_API_KEY)
Fotos de jornais NÃO são usadas: elas têm direito autoral do fotógrafo e do veículo.
"""
import json
import logging
import os
import urllib.parse
import urllib.request

log = logging.getLogger("pulso.imagens")
APP = "expresso_es"


def _get(url: str, headers: dict) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "ExpressoES/1.0", **headers})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def _unsplash(consulta: str, usados: set) -> dict | None:
    chave = os.environ.get("UNSPLASH_ACCESS_KEY")
    if not chave:
        return None
    url = "https://api.unsplash.com/search/photos?" + urllib.parse.urlencode(
        {"query": consulta, "orientation": "landscape", "per_page": 10, "content_filter": "high"})
    fotos = _get(url, {"Authorization": f"Client-ID {chave}", "Accept-Version": "v1"}).get("results", [])
    for f in fotos:
        base = f["urls"]["raw"]
        grande = base + "&w=1200&h=630&fit=crop&q=80&fm=jpg"
        if grande in usados:
            continue
        try:  # regra do Unsplash: avisar o "download" quando a foto é usada
            _get(f["links"]["download_location"], {"Authorization": f"Client-ID {chave}"})
        except Exception:  # noqa: BLE001
            pass
        utm = f"?utm_source={APP}&utm_medium=referral"
        return {
            "url": grande,
            "url_pequena": base + "&w=640&h=360&fit=crop&q=75&fm=jpg",
            "credito": f"{f['user']['name']} / Unsplash",
            "autor": f["user"]["name"],
            "autor_url": f["user"]["links"]["html"] + utm,
            "banco": "Unsplash",
            "banco_url": "https://unsplash.com/" + utm,
            "alt": f.get("alt_description") or consulta,
            "ilustrativa": True,
        }
    return None


def _pexels(consulta: str, usados: set) -> dict | None:
    chave = os.environ.get("PEXELS_API_KEY")
    if not chave:
        return None
    url = "https://api.pexels.com/v1/search?" + urllib.parse.urlencode(
        {"query": consulta, "orientation": "landscape", "per_page": 15})
    for f in _get(url, {"Authorization": chave}).get("photos", []):
        if f["src"]["landscape"] in usados:
            continue
        return {
            "url": f["src"]["landscape"], "url_pequena": f["src"]["medium"],
            "credito": f"{f.get('photographer', 'Pexels')} / Pexels",
            "autor": f.get("photographer", "Pexels"), "autor_url": f.get("photographer_url", "https://www.pexels.com"),
            "banco": "Pexels", "banco_url": "https://www.pexels.com",
            "alt": f.get("alt") or consulta, "ilustrativa": True,
        }
    return None


def buscar_foto(consulta: str, usados: set | None = None, fonte: str = "unsplash") -> dict | None:
    """Devolve os dados de uma foto horizontal para a matéria, ou None."""
    if not consulta:
        return None
    try:
        return (_pexels if fonte == "pexels" else _unsplash)(consulta, usados or set())
    except Exception as e:  # noqa: BLE001
        log.warning("Banco de fotos indisponível para '%s': %s", consulta, e)
        return None
