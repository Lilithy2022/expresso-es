"""Coleta de itens dos feeds RSS configurados."""
import logging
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
            })
        log.info("%-16s %-15s %3d itens", fonte["nome"], fonte["editoria"], len(feed.entries[:por_fonte]))
    itens.sort(key=lambda i: i["data"], reverse=True)
    return itens


def ler_completo(item: dict) -> dict:
    """Abre a página da notícia e guarda o texto completo em item["texto"] (se conseguir)."""
    try:
        import trafilatura
        html = trafilatura.fetch_url(item["link"])
        texto = trafilatura.extract(html, include_comments=False, include_tables=False) if html else None
        if texto and len(texto) > len(item.get("texto") or ""):
            item["texto"] = texto[:12000]
    except Exception as e:  # noqa: BLE001
        log.info("Texto completo indisponível (%s): %s", item["link"], e)
    return item
