"""Gera o site estático (HTML puro) a partir de data/artigos.json.

Uso:
    python -m pulso.gerar_site                 # usa data/artigos.json
    python -m pulso.gerar_site --dados data/exemplo.json   # prévia com conteúdo de exemplo
O resultado fica na pasta  publico/  — é só hospedar essa pasta em qualquer lugar.
"""
import argparse
import json
import math
import random
import shutil
from collections import defaultdict
from datetime import datetime
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from .util import ARTIGOS, RAIZ, carregar_artigos, carregar_config, ler_json

AQUI = Path(__file__).resolve().parent
SAIDA = RAIZ / "publico"
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]
DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]


def capa_marca(semente: str, cor: str, editoria: str) -> Markup:
    """Capa da marca para matéria sem foto: as três faixas do símbolo do Expresso ES, o nome da editoria e o logo."""
    rnd = random.Random(semente)
    faixas, cores = [], ["#5B8DEF", "#FFFFFF", "#D2477F"]
    inclinacao = 34
    for k, (y, h) in enumerate([(62, 62), (149, 62), (236, 62)]):
        x0 = rnd.uniform(330, 420) - k * 26          # cada faixa começa um pouco mais à esquerda, como no símbolo
        pts = f"{x0 + inclinacao:.0f},{y} 700,{y} {700 - inclinacao},{y + h} {x0:.0f},{y + h}"
        faixas.append(f'<polygon points="{pts}" fill="{cores[k]}"{"" if k != 1 else " fill-opacity=\"0.94\""}/>')
    nome = escape(editoria)
    return Markup(
        f'<svg class="capa-marca" viewBox="0 0 640 360" preserveAspectRatio="xMidYMid slice" role="img" '
        f'aria-label="Expresso ES — {nome}" xmlns="http://www.w3.org/2000/svg">'
        f'<defs><linearGradient id="g{semente[:6]}" x1="0" y1="1" x2="0.7" y2="0">'
        f'<stop offset="0" stop-color="{cor}" stop-opacity="0.55"/><stop offset="1" stop-color="{cor}" stop-opacity="0"/>'
        f'</linearGradient></defs>'
        f'<rect width="640" height="360" fill="#13203D"/><rect width="640" height="360" fill="url(#g{semente[:6]})"/>'
        + "".join(faixas) +
        f'<rect x="40" y="132" width="44" height="6" rx="3" fill="{cor}"/>'
        f'<rect x="40" y="132" width="44" height="6" rx="3" fill="#fff" fill-opacity="0.25"/>'
        f'<text x="40" y="186" fill="#fff" font-family="Archivo, Arial Narrow, sans-serif" font-weight="800" '
        f'font-size="40"{' textLength="265" lengthAdjust="spacingAndGlyphs"' if len(editoria) > 12 else ''}>{nome}</text>'
        f'<image href="/estatico/marca/expresso-es-logo-branco.svg" x="40" y="272" width="190" height="30"/>'
        f'</svg>'
    )


def onda(semente: str, cor: str, largura: int = 640, altura: int = 360, densa: bool = True) -> Markup:
    """Capa gerada: uma onda de pulso única para cada matéria (sem fotos de terceiros)."""
    rnd = random.Random(semente)
    meio = altura / 2
    pico_x = rnd.uniform(0.3, 0.7) * largura
    linhas = []
    camadas = 5 if densa else 3
    for c in range(camadas):
        f1, f2 = rnd.uniform(1.2, 3.2), rnd.uniform(4, 9)
        a1, a2 = rnd.uniform(0.10, 0.22) * altura, rnd.uniform(0.02, 0.06) * altura
        fase = rnd.uniform(0, math.tau)
        pts = []
        for i in range(0, largura + 1, 6):
            x = i / largura
            y = meio + a1 * math.sin(x * f1 * math.tau + fase) * (0.35 + 0.65 * (c + 1) / camadas)
            y += a2 * math.sin(x * f2 * math.tau + fase * 1.7)
            d = (i - pico_x) / (largura * 0.035)
            y -= math.exp(-d * d) * altura * 0.34 * math.cos(d * 2.4) * (1 - c / (camadas + 1))
            pts.append(f"{i},{y:.1f}")
        op = 0.25 + 0.75 * (c + 1) / camadas
        larg = 1.2 if c < camadas - 1 else 2.6
        linhas.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{cor}" '
                      f'stroke-width="{larg}" stroke-opacity="{op:.2f}" stroke-linejoin="round"/>')
    return Markup(
        f'<svg class="onda" viewBox="0 0 {largura} {altura}" preserveAspectRatio="xMidYMid slice" '
        f'role="img" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">'
        f'<rect width="100%" height="100%" fill="{cor}" fill-opacity="0.08"/>'
        f'<line x1="0" y1="{meio}" x2="{largura}" y2="{meio}" stroke="{cor}" stroke-opacity="0.18" stroke-dasharray="2 6"/>'
        + "".join(linhas) + "</svg>"
    )


def _dim(t):
    w, h = (t or "300x250").lower().split("x")
    return int(w), int(h)


def criar_anuncio(cfg: dict):
    """Devolve a função usada nos templates: {{ anuncio('topo') }}."""
    pub = cfg.get("publicidade") or {}
    espacos = dict(pub.get("espacos") or {})
    from .util import DADOS, ler_json
    espacos.update(ler_json(DADOS / "banners.json", {}))  # banners enviados pelo painel
    contato = pub.get("contato", "")

    def anuncio(nome: str, raiz: str = "") -> Markup:
        e = espacos.get(nome)
        if e and e.get("ate"):  # banner com data de fim: some sozinho quando a campanha acaba
            from datetime import datetime, timezone
            if datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") >= e["ate"]:
                e = (pub.get("espacos") or {}).get(nome)
        if not e or e.get("tipo", "reserva") == "desligado":
            return Markup("")
        if e.get("tipo", "reserva") == "reserva" and not pub.get("mostrar_vazios", True):  # espaço vazio: não aparece
            return Markup("")
        w, h = _dim(e.get("tamanho"))
        wc, hc = _dim(e.get("tamanho_celular") or e.get("tamanho"))
        tipo = e.get("tipo", "reserva")
        estilo = f"--w:{w}px;--h:{h}px;--wc:{wc}px;--hc:{hc}px"
        if tipo == "codigo":
            miolo = e.get("html", "")
        elif tipo == "imagem":
            alt = escape(e.get("alt", "Publicidade"), {'"': "&quot;"})
            cel = f'<source media="(max-width: 760px)" srcset="{escape(e["imagem_celular"])}">' if e.get("imagem_celular") else ""
            miolo = (f'<a href="{escape(e.get("link", "#"))}" rel="sponsored noopener" target="_blank">'
                     f'<picture>{cel}<img src="{escape(e["imagem"])}" alt="{alt}" width="{w}" height="{h}" loading="lazy"></picture></a>')
        else:
            miolo = (f'<a class="anuncio-reserva" href="{raiz}anuncie.html">'
                     f'<strong>Anuncie aqui</strong><span class="tam-d">{w} × {h}</span><span class="tam-c">{wc} × {hc}</span></a>')
        return Markup(f'<aside class="anuncio anuncio-{nome} anuncio--{tipo}" style="{estilo}" aria-label="Publicidade">'
                      f'<span class="anuncio-rotulo">Publicidade</span><div class="anuncio-caixa">{miolo}</div></aside>')
    return anuncio, espacos, contato


def construir(arquivo_dados: Path | None = None, aviso: str | None = None) -> Path:
    cfg = carregar_config()
    fuso = ZoneInfo(cfg["portal"].get("fuso", "America/Sao_Paulo"))
    editorias = cfg["editorias"]
    artigos = ler_json(arquivo_dados, []) if arquivo_dados else carregar_artigos()
    artigos = [a for a in artigos if a.get("editoria") in editorias]
    from .robo import credito_bloqueado
    for a in artigos:
        img = a.get("imagem")
        if not img:
            continue
        # fotos de banco de imagens só aparecem se a IA conferiu que combinam com a matéria
        if img.get("ilustrativa") and not img.get("conferida"):
            a["imagem"] = None
        # fotos de bancos pagos ou agências internacionais nunca aparecem
        if img.get("manual"):
            from .admin import limpar_credito
            a["imagem"] = {**img, "credito": limpar_credito(img.get("credito", "")) or "Divulgação"}
        elif not img.get("manual") and credito_bloqueado(img.get("credito", "")):  # foto enviada pelo administrador: decisão dele
            a["imagem"] = None
    # Só vai ao ar matéria com foto (ou que o administrador liberou sem foto)
    if cfg["portal"].get("exigir_foto"):
        artigos = [a for a in artigos if a.get("imagem") or a.get("sem_foto_ok")]
    artigos.sort(key=lambda a: a["publicado_em"], reverse=True)
    from .robo import _palavras, _repetida
    unicos, vistos_t = [], []
    for a in sorted(artigos, key=lambda a: a["publicado_em"]):  # mantém a primeira versão do fato
        if not _repetida(a["titulo"], vistos_t):
            unicos.append(a); vistos_t.append(_palavras(a["titulo"]))
    artigos = sorted(unicos, key=lambda a: a["publicado_em"], reverse=True)

    def dt(iso):
        return datetime.fromisoformat(iso).astimezone(fuso)

    env = Environment(loader=FileSystemLoader(AQUI / "templates"), autoescape=select_autoescape(["html"]))
    env.filters["hora"] = lambda iso: dt(iso).strftime("%H:%M")
    env.filters["data_longa"] = lambda iso: f"{dt(iso).day} de {MESES[dt(iso).month - 1]} de {dt(iso).year}, {dt(iso):%H:%M}"
    env.filters["onda"] = lambda a, densa=True: capa_marca(a["id"], editorias[a["editoria"]]["cor"], editorias[a["editoria"]]["nome"])
    anuncio, espacos, contato = criar_anuncio(cfg)
    env.globals["anuncio"] = anuncio
    def foto_corpo(p: str) -> dict:
        partes = (p[len("[[foto:"):].rstrip("]") + "||").split("|")
        return {"url": partes[0].strip(), "credito": partes[1].strip(), "legenda": partes[2].strip()}
    env.filters["foto_corpo"] = foto_corpo
    env.filters["palavras"] = lambda a: sum(len(p.split()) for p in a["corpo"] if not p.startswith("[[foto:"))

    hoje = datetime.now(fuso)
    base = {
        "portal": cfg["portal"],
        "editorias": editorias,
        "hoje": f"{DIAS[hoje.weekday()].capitalize()}, {hoje.day} de {MESES[hoje.month - 1]} de {hoje.year}",
        "atualizado": hoje.strftime("%H:%M"),
        "previa": arquivo_dados is not None,
        "aviso": aviso if aviso is not None else ("Prévia com matérias de exemplo. No site real, o robô publica as notícias do dia." if arquivo_dados else ""),
        "discreto": cfg["portal"].get("creditos", "discreto") in ("discreto", "oculto"),
        "oculto": cfg["portal"].get("creditos", "discreto") == "oculto",
        "assinatura": cfg["portal"].get("assinatura") or f"Redação {cfg['portal']['nome']}",
        "contato": (cfg.get("publicidade") or {}).get("contato", ""),
        "banco_fotos": {"unsplash": ("Unsplash", "https://unsplash.com/?utm_source=expresso_es&utm_medium=referral"),
                        "pexels": ("Pexels", "https://www.pexels.com")}.get((cfg.get("imagens") or {}).get("fonte")),
        "legenda_foto": (cfg.get("imagens") or {}).get("legenda", "Imagem ilustrativa"),
        "nomes_previa": cfg["portal"].get("nomes_previa") or [cfg["portal"]["nome"]],
        "grupo_es": {k: v for k, v in editorias.items() if v.get("grupo") == "es"},
        "grupo_br": {k: v for k, v in editorias.items() if v.get("grupo") != "es"},
    }

    if SAIDA.exists():
        shutil.rmtree(SAIDA)
    (SAIDA / "materia").mkdir(parents=True)
    (SAIDA / "editoria").mkdir()
    shutil.copytree(AQUI / "estatico", SAIDA / "estatico")
    (SAIDA / "admin").mkdir()
    shutil.copy(AQUI / "estatico" / "admin.html", SAIDA / "admin" / "index.html")  # painel do administrador
    import json as _json
    (SAIDA / "admin" / "editorias.json").write_text(_json.dumps(
        [{"id": k, "nome": v["nome"], "grupo": v.get("grupo", ""), "cor": v.get("cor", "#1F4FA8")} for k, v in editorias.items()], ensure_ascii=False), encoding="utf-8")
    from .util import DADOS as _D
    if (_D / "midia").exists():  # fotos e banners enviados pelo administrador
        shutil.copytree(_D / "midia", SAIDA / "midia")

    def escrever(rel: str, tpl: str, **ctx):
        raiz = "../" * rel.count("/")
        html = env.get_template(tpl).render(**base, raiz=raiz, **ctx)
        (SAIDA / rel).write_text(html, encoding="utf-8")

    por_ed = defaultdict(list)
    for a in artigos:
        por_ed[a["editoria"]].append(a)

    # Home: o Espírito Santo abre a página
    es = [a for a in artigos if editorias[a["editoria"]].get("grupo") == "es"]
    fortes_es = [a for a in es if a["modo"] != "resumo"]
    # Matéria de capa escolhida no painel (vale até a data marcada); a mais recente marcada vence
    from datetime import datetime as _dt, timezone as _tz
    agora_capa = _dt.now(_tz.utc).isoformat()
    de_capa = sorted([a for a in artigos if (a.get("capa_ate") or "") > agora_capa],
                     key=lambda a: a.get("capa_desde", ""), reverse=True)
    destaque = (de_capa or fortes_es or es or artigos or [None])[0]
    usados = {id(destaque)}
    # explicadores vão para a faixa "Para entender"; os secundários preferem matérias completas
    secundarios = [a for a in ([x for x in fortes_es if x["modo"] == "oficial"] + es) if id(a) not in usados]
    secundarios = list({id(a): a for a in secundarios}.values())[:2]
    usados |= {id(a) for a in secundarios}
    explicadores = [a for a in artigos if a["modo"] == "original" and id(a) not in usados][:4]
    usados |= {id(a) for a in explicadores}

    def montar(grupo):
        out = []
        for slug, ed in editorias.items():
            if (ed.get("grupo") == "es") != (grupo == "es"):
                continue
            lista = [a for a in por_ed[slug] if id(a) not in usados]
            if lista:
                out.append({"slug": slug, "ed": ed, "abre": lista[0], "lista": lista[1:5]})
        return out
    escrever("index.html", "index.html", destaque=destaque, secundarios=secundarios,
             agora=artigos[:12], explicadores=explicadores,
             secoes_es=montar("es"), secoes_br=montar("brasil"))

    # Editorias
    for slug, ed in editorias.items():
        mesmo_grupo = [a for a in artigos if editorias[a["editoria"]].get("grupo") == ed.get("grupo")]
        escrever(f"editoria/{slug}.html", "editoria.html", slug=slug, ed=ed, artigos=por_ed[slug][:60],
                 outras=(mesmo_grupo or artigos)[:10])

    # Matérias
    for a in artigos:
        relacionadas = [r for r in por_ed[a["editoria"]] if r is not a][:4]
        escrever(f"materia/{a['slug']}.html", "materia.html", a=a, ed=editorias[a["editoria"]],
                 relacionadas=relacionadas)

    escrever("sobre.html", "sobre.html")
    formatos = [{"nome": n, **{k: v for k, v in e.items() if k in ("tamanho", "tamanho_celular")}}
                for n, e in espacos.items() if e.get("tipo") != "desligado"]
    escrever("anuncie.html", "anuncie.html", formatos=formatos)
    escrever("busca.html", "busca.html")

    # Índice de busca, RSS e sitemap
    indice = [{"t": a["titulo"], "l": a["linha_fina"], "e": a["editoria"], "s": a["slug"],
               "h": dt(a["publicado_em"]).strftime("%d/%m %H:%M")} for a in artigos]
    (SAIDA / "busca.json").write_text(json.dumps(indice, ensure_ascii=False), encoding="utf-8")

    url = cfg["portal"]["url"].rstrip("/")
    itens_rss = "".join(
        f"<item><title>{escape(a['titulo'])}</title><link>{url}/materia/{a['slug']}.html</link>"
        f"<guid>{url}/materia/{a['slug']}.html</guid><description>{escape(a['linha_fina'])}</description>"
        f"<category>{escape(editorias[a['editoria']]['nome'])}</category>"
        f"<pubDate>{format_datetime(datetime.fromisoformat(a['publicado_em']))}</pubDate></item>"
        for a in artigos[:50]
    )
    (SAIDA / "rss.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
        f"<title>{escape(cfg['portal']['nome'])}</title><link>{url}</link>"
        f"<description>{escape(cfg['portal']['slogan'])}</description><language>pt-br</language>"
        f"{itens_rss}</channel></rss>", encoding="utf-8")
    paginas = ["", "sobre.html", "anuncie.html"] + [f"editoria/{s}.html" for s in editorias] + [f"materia/{a['slug']}.html" for a in artigos]
    (SAIDA / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{url}/{p}</loc></url>" for p in paginas) + "</urlset>", encoding="utf-8")
    (SAIDA / ".nojekyll").write_text("")
    print(f"Site gerado em {SAIDA} — {len(artigos)} matérias")
    return SAIDA


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--dados", type=Path, help="arquivo JSON alternativo (ex.: data/exemplo.json)")
    p.add_argument("--aviso", help="faixa de aviso no topo (ex.: versão de demonstração)")
    a = p.parse_args()
    construir(a.dados, a.aviso)
