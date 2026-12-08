"""Banco de fotos autorizadas: guarda as fotos das fontes que liberaram o uso com crédito
(governo do ES, prefeituras, agências públicas) para ilustrar matérias relacionadas que vierem sem foto.
"""
import re
import unicodedata

from .util import DADOS, ler_json, salvar_json

ARQUIVO = DADOS / "fotos.json"
_VAZIAS = set("a o as os de da do das dos e em no na nos nas por para com um uma que se ao à é sobre mais "
              "foi sao serao ser esta este essa esse pelo pela pelos pelas como entre apos ate "
              "governo estado espirito santo capixaba prefeitura municipal vitoria grande nesta neste desta deste "
              "dias anos sera ainda tambem pode podem".split())


GENERICA = re.compile(r"imagem-padrao|imagens-compartilhamento|share-default|sem-imagem|placeholder|design-sem-nome", re.I)


def palavras(texto: str) -> set:
    t = unicodedata.normalize("NFKD", (texto or "").lower()).encode("ascii", "ignore").decode()
    return {w for w in re.findall(r"[a-z0-9]+", t) if len(w) > 3 and w not in _VAZIAS}


def carregar() -> list[dict]:
    """Fotos guardadas + fotos originais das matérias já publicadas (assim o banco nunca começa vazio)."""
    from .util import ARTIGOS
    fotos = [f for f in ler_json(ARQUIVO, []) if not GENERICA.search(f.get("url", ""))]
    urls = {f["url"] for f in fotos}
    for a in ler_json(ARTIGOS, []):
        im = a.get("imagem") or {}
        if im.get("url") and not GENERICA.search(im["url"]) and not im.get("ilustrativa") and not im.get("arquivo") and im["url"] not in urls:
            fotos.append({"url": im["url"], "credito": im.get("credito", ""), "titulo": a["titulo"],
                          "descricao": a.get("linha_fina", ""), "fonte": "", "data": a.get("publicado_em", "")})
            urls.add(im["url"])
    return fotos


def guardar(fotos: list[dict], novas: list[dict], limite: int = 2000) -> list[dict]:
    urls = {f["url"] for f in fotos}
    for n in novas:
        if n["url"] not in urls:
            fotos.insert(0, n)
            urls.add(n["url"])
    fotos = fotos[:limite]
    salvar_json(ARQUIVO, fotos)
    return fotos


def candidatas(fotos: list[dict], titulo: str, linha_fina: str, n: int = 10) -> list[dict]:
    """Pré-seleção por palavras em comum; a IA decide depois se alguma realmente combina."""
    alvo = palavras(titulo + " " + linha_fina)
    pontuadas = []
    for f in fotos:
        comum = alvo & palavras(f.get("titulo", "") + " " + f.get("descricao", ""))
        if len(comum) >= 2 or any(len(w) >= 6 for w in comum):
            pontuadas.append((len(comum), f))
    pontuadas.sort(key=lambda x: -x[0])
    return [f for _, f in pontuadas[:n]]
