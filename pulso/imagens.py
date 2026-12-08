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


def _unsplash(consulta: str, usados: set) -> list[dict]:
    chave = os.environ.get("UNSPLASH_ACCESS_KEY")
    if not chave:
        return []
    url = "https://api.unsplash.com/search/photos?" + urllib.parse.urlencode(
        {"query": consulta, "orientation": "landscape", "per_page": 10, "content_filter": "high"})
    fotos = _get(url, {"Authorization": f"Client-ID {chave}", "Accept-Version": "v1"}).get("results", [])
    candidatas = []
    for f in fotos:
        base = f["urls"]["raw"]
        grande = base + "&w=1200&h=630&fit=crop&q=80&fm=jpg"
        if grande in usados:
            continue
        utm = f"?utm_source={APP}&utm_medium=referral"
        local = ", ".join(x for x in [(f.get("location") or {}).get("city"), (f.get("location") or {}).get("country")] if x)
        candidatas.append({
            "url": grande,
            "url_pequena": base + "&w=640&h=360&fit=crop&q=75&fm=jpg",
            "credito": f"{f['user']['name']} / Unsplash",
            "autor": f["user"]["name"],
            "autor_url": f["user"]["links"]["html"] + utm,
            "banco": "Unsplash",
            "banco_url": "https://unsplash.com/" + utm,
            "alt": f.get("alt_description") or consulta,
            "descricao": " | ".join(x for x in [f.get("description"), f.get("alt_description"), local] if x),
            "_download": f["links"]["download_location"],
            "ilustrativa": True,
        })
    return candidatas[:6]


def registrar_uso(foto: dict) -> None:
    """Regra do Unsplash: avisar o "download" quando a foto é de fato usada."""
    chave = os.environ.get("UNSPLASH_ACCESS_KEY")
    url = foto.pop("_download", None)
    foto.pop("descricao", None)
    if chave and url:
        try:
            _get(url, {"Authorization": f"Client-ID {chave}"})
        except Exception:  # noqa: BLE001
            pass


def _pexels(consulta: str, usados: set) -> list[dict]:
    chave = os.environ.get("PEXELS_API_KEY")
    if not chave:
        return []
    url = "https://api.pexels.com/v1/search?" + urllib.parse.urlencode(
        {"query": consulta, "orientation": "landscape", "per_page": 15})
    out = []
    for f in _get(url, {"Authorization": chave}).get("photos", []):
        if f["src"]["landscape"] in usados:
            continue
        out.append({
            "url": f["src"]["landscape"], "url_pequena": f["src"]["medium"],
            "credito": f"{f.get('photographer', 'Pexels')} / Pexels",
            "autor": f.get("photographer", "Pexels"), "autor_url": f.get("photographer_url", "https://www.pexels.com"),
            "banco": "Pexels", "banco_url": "https://www.pexels.com",
            "alt": f.get("alt") or consulta, "descricao": f.get("alt") or "", "ilustrativa": True,
        })
    return out[:6]


def buscar_candidatas(consulta: str, usados: set | None = None, fonte: str = "unsplash") -> list[dict]:
    """Devolve até 6 fotos candidatas; a IA escolhe depois se alguma combina com a matéria."""
    if not consulta:
        return []
    try:
        return (_pexels if fonte == "pexels" else _unsplash)(consulta, usados or set())
    except Exception as e:  # noqa: BLE001
        log.warning("Banco de fotos indisponível para '%s': %s", consulta, e)
        return []
