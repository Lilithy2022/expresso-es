"""Coleta de itens dos feeds RSS configurados."""
import logging
import re
import time
from datetime import datetime, timezone

import feedparser

from .util import hash_curto, limpar_html

log = logging.getLogger("pulso.coleta")

AGENTE = "PulsoBot/1.0 (+portal de noticias com resumos por IA; respeita robots e cita fontes)"


def _data(entry) -> str:
    for campo in ("published_parsed", "updated_parsed"):
        t = entry.get(campo)
        if t:
            return datetime.fromtimestamp(time.mktime(t), tz=timezone.utc).isoformat(timespec="seconds")
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _imagem(entry):
    for chave in ("media_content", "media_thumbnail"):
        for m in entry.get(chave, []) or []:
            if m.get("url"):
                return m["url"]
    for l in entry.get("links", []):
        if l.get("type", "").startswith("image/"):
            return l.get("href")
    return None


def coletar(fontes: list[dict], por_fonte: int = 15) -> list[dict]:
    """Lê todos os feeds e devolve uma lista de itens normalizados."""
    itens = []
    for fonte in fontes:
        if fonte.get("lista"):  # site oficial sem RSS
            from .sites import coletar_site
            try:
                itens.extend(coletar_site(fonte))
            except Exception as e:  # noqa: BLE001
                log.warning("Fonte ignorada (%s): %s", fonte["nome"], e)
            continue
        try:
            feed = feedparser.parse(fonte["url"], agent=AGENTE)
            if feed.bozo and not feed.entries:
                raise RuntimeError(feed.bozo_exception)
        except Exception as e:  # noqa: BLE001
            log.warning("Fonte ignorada (%s - %s): %s", fonte["nome"], fonte["url"], e)
            continue

        for e in feed.entries[:por_fonte]:
            link = e.get("link")
            titulo = limpar_html(e.get("title", ""))
            if not link or not titulo:
                continue
            conteudo = ""
            if e.get("content"):
                conteudo = limpar_html(e.content[0].get("value", ""))
            resumo = limpar_html(e.get("summary", ""))
            itens.append({
                "id": hash_curto(link),
                "fonte": fonte["nome"],
                "editoria": fonte["editoria"],
                "tipo": fonte["tipo"],
                "titulo": titulo,
                "resumo_feed": resumo[:1500],
                "texto": (conteudo or resumo)[:12000],
                "link": link,
                "data": _data(e),
                "imagem": _imagem(e),
                "imagem_credito": (e.get("media_credit") or [{}])[0].get("content", "") if isinstance(e.get("media_credit"), list) else "",
                "fotos": bool(fonte.get("fotos", False)),
            })
        log.info("%-16s %-15s %3d itens", fonte["nome"], fonte["editoria"], len(feed.entries[:por_fonte]))
    itens.sort(key=lambda i: i["data"], reverse=True)
    return itens


_CREDITO = re.compile(r"(?:Foto|Fotos|Crédito|Imagem)\s*:\s*([^<\n\"]{3,90})", re.I)


def _foto_da_pagina(html: str) -> dict | None:
    """Foto principal da matéria (og:image) e o crédito que aparece na página."""
    import html as _html
    m = re.search(r'<meta[^>]+property=["\']og:image(?::url|:secure_url)?["\'][^>]+content=["\']([^"\']+)', html, re.I) or \
        re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image(?::url)?["\']', html, re.I)
    if not m:
        return None
    url = _html.unescape(m.group(1).strip())
    arquivo = url.split("?")[0].rsplit("/", 1)[-1]
    generica = re.search(r"imagem-padrao|imagens-compartilhamento|share-default|sem-imagem|placeholder|design-sem-nome", url, re.I)
    if not url.startswith("http") or generica or re.search(r"logo|default-", arquivo, re.I):
        return None
    bloco = re.search(r'class=["\'][^"\']*\bcredito\b[^"\']*["\'][^>]*>([^<]{3,90})<', html, re.I)
    if bloco:
        credito = re.sub(r"^\s*(?:Fotos?|Crédito|Imagem)\s*:?\s*", "", bloco.group(1), flags=re.I)
    else:
        c = _CREDITO.search(re.sub(r"<[^>]+>", " ", html))
        credito = c.group(1) if c else ""
    credito = re.sub(r"\s+", " ", _html.unescape(credito)).strip(" .-–")
    return {"url": url, "credito": credito}


def ler_completo(item: dict, foto: bool = False) -> dict:
    """Abre a página da notícia: guarda o texto completo e, se permitido para a fonte, a foto original."""
    try:
        import trafilatura
        html = trafilatura.fetch_url(item["link"])
        texto = trafilatura.extract(html, include_comments=False, include_tables=False) if html else None
        if texto and len(texto) > len(item.get("texto") or ""):
            item["texto"] = texto[:12000]
        if foto and html:
            item["foto_original"] = _foto_da_pagina(html)
            t = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', html, re.I)
            if t:
                import html as _h
                item["titulo_pagina"] = _h.unescape(t.group(1)).strip()
            log.info("Foto original %s: %s", "encontrada" if item["foto_original"] else "não encontrada", item["link"])
    except Exception as e:  # noqa: BLE001
        log.info("Página indisponível (%s): %s", item["link"], e)
    return item
