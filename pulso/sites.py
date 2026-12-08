"""Coleta de notícias de sites oficiais que não têm RSS (governo do ES, prefeituras).

O robô abre a página de lista de notícias, pega os links das matérias mais recentes e lê cada uma:
título, data, texto, foto principal e crédito da foto.
Use apenas para fontes que autorizaram o uso de conteúdo e fotos com crédito.
"""
import logging
import re
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

from .util import hash_curto, limpar_html

log = logging.getLogger("pulso.sites")


def _links(html: str, base: str, padrao: str) -> list[str]:
    host = urlparse(base).netloc
    vistos, out = set(), []
    for href in re.findall(r'href=["\']([^"\'#]+)', html, re.I):
        url = urljoin(base, href.strip())
        if urlparse(url).netloc != host or url.rstrip("/") == base.rstrip("/"):
            continue
        if re.search(r"[?&]page=|/relacionadas|/categoria|/tag/|/busca|\.(pdf|jpg|png)$", url, re.I):
            continue
        if not re.search(padrao, url, re.I) or url in vistos:
            continue
        vistos.add(url)
        out.append(url)
    return out


def coletar_site(fonte: dict, maximo: int = 8) -> list[dict]:
    import trafilatura
    from .coleta import _foto_da_pagina
    lista = fonte["lista"]
    html = trafilatura.fetch_url(lista)
    if not html:
        log.warning("Fonte ignorada (%s - %s): página de notícias indisponível", fonte["nome"], lista)
        return []
    itens = []
    for url in _links(html, lista, fonte.get("padrao", r"(-[a-z0-9]+){3,}"))[:maximo]:
        pagina = trafilatura.fetch_url(url)
        if not pagina:
            continue
        meta = trafilatura.extract_metadata(pagina)
        texto = trafilatura.extract(pagina, include_comments=False, include_tables=False) or ""
        titulo = limpar_html((meta.title if meta else "") or "")
        if not titulo or len(texto) < 200:
            continue
        data = None
        if meta and meta.date:
            try:
                data = datetime.fromisoformat(meta.date).replace(tzinfo=timezone.utc)
            except ValueError:
                data = None
        if not data:
            d = re.search(r'article:published_time["\'][^>]+content=["\'](\d{4}-\d{2}-\d{2}T\d{2}:\d{2}[^"\']*)', pagina) \
                or re.search(r'content=["\'](\d{4}-\d{2}-\d{2}T\d{2}:\d{2}[^"\']*)["\'][^>]+article:published_time', pagina)
            b = re.search(r"Publicad[ao] em:?\s*(\d{2})/(\d{2})/(\d{4}),?\s*(?:às\s*)?(\d{1,2})h(\d{2})", pagina)
            try:
                if d:
                    data = datetime.fromisoformat(d.group(1)).astimezone(timezone.utc)
                elif b:
                    dd, mm, aa, hh, mi = map(int, b.groups())
                    data = datetime(aa, mm, dd, hh + 3, mi, tzinfo=timezone.utc) if hh + 3 < 24 else datetime(aa, mm, dd, 23, 59, tzinfo=timezone.utc)
            except ValueError:
                data = None
        # sem data ou antiga demais: provavelmente não é notícia (página institucional) — ignora
        if not data or (datetime.now(timezone.utc) - data).days > 3:
            continue
        data = data.isoformat(timespec="seconds")
        itens.append({
            "id": hash_curto(url),
            "fonte": fonte["nome"],
            "editoria": fonte["editoria"],
            "tipo": fonte.get("tipo", "oficial"),
            "titulo": titulo,
            "resumo_feed": texto[:600],
            "texto": texto[:12000],
            "link": url,
            "data": data,
            "imagem": None,
            "imagem_credito": "",
            "fotos": bool(fonte.get("fotos", False)),
            "foto_original": _foto_da_pagina(pagina) if fonte.get("fotos") else None,
        })
    log.info("%-16s %-15s %3d itens (site)", fonte["nome"], fonte["editoria"], len(itens))
    return itens
