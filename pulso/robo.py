import re
"""O robô: coleta os feeds, decide o que publicar, pede os textos à IA e salva em data/artigos.json.

Uso:
    python -m pulso.robo              # execução normal (precisa de ANTHROPIC_API_KEY)
    python -m pulso.robo --simular    # testa o fluxo sem gastar com IA
"""
import argparse
import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from .coleta import coletar, ler_completo
from . import admin, banco_fotos
from .imagens import buscar_candidatas, registrar_uso
from .redator import Redator
from .util import ARTIGOS, VISTOS, agora_iso, carregar_artigos, carregar_config, hash_curto, ler_json, salvar_json, slugify

log = logging.getLogger("pulso.robo")


def _artigo(dados: dict, editoria: str, modo: str, fontes: list[dict], imagem=None) -> dict:
    titulo = dados["titulo"].strip()
    chave = "|".join(f["url"] for f in fontes)
    return {
        "id": hash_curto(chave + modo),
        "slug": f"{slugify(titulo, 70)}-{hash_curto(chave + modo)[:6]}",
        "editoria": editoria,
        "modo": modo,  # resumo | oficial | original
        "titulo": titulo,
        "linha_fina": (dados.get("linha_fina") or "").strip(),
        "corpo": [p.strip() for p in dados["corpo"] if p and p.strip()],
        "tags": dados.get("tags", [])[:4],
        "fontes": fontes,
        "imagem": imagem,
        "publicado_em": agora_iso(),
        "_busca_imagem": (dados.get("busca_imagem") or "").strip(),
    }


def _editoria_final(cfg: dict, editoria: str, dados: dict) -> str:
    """Fontes capixabas gerais ('es') recebem a editoria escolhida pela IA."""
    if editoria != "es":
        return editoria
    escolha = (dados.get("editoria") or "").strip()
    if escolha in cfg["editorias"]:
        return escolha
    validas = [s for s, e in cfg["editorias"].items() if e.get("grupo") == "es"]
    return validas[hash(dados["titulo"]) % len(validas)] if dados.get("_simulado") else validas[0]


_VAZIAS = set("a o as os de da do das dos e em no na nos nas por para com um uma que se ao à é diz após sobre".split())


def _palavras(titulo: str) -> set:
    import re, unicodedata
    t = unicodedata.normalize("NFKD", titulo.lower()).encode("ascii", "ignore").decode()
    return {w for w in re.findall(r"[a-z0-9]+", t) if len(w) > 2 and w not in _VAZIAS}


def _repetida(titulo: str, existentes: list[set]) -> bool:
    """True se o título fala do mesmo fato que uma matéria já publicada (palavras muito parecidas)."""
    p = _palavras(titulo)
    if not p:
        return False
    for e in existentes:
        if e and len(p & e) / len(p | e) >= 0.45:
            return True
    return False


BLOQUEADOS = ("direitos reserv", "reservados", "reprodução", "reproducao", "instagram", "redes sociais", "depositphotos", "shutterstock", "getty", "istock", "adobe stock",
              "freepik", "reuters", "afp", "associated press", "ap photo", "efe", "alamy", "123rf")


def credito_bloqueado(credito: str) -> bool:
    """Fotos de bancos pagos e agências internacionais: a licença não vale para outros sites."""
    c = (credito or "").lower()
    return any(re.search(r"\b" + re.escape(b), c) for b in BLOQUEADOS)


def _foto_original(item: dict) -> dict | None:
    """Foto da própria matéria, só para fontes que liberam o uso com crédito (fotos: true no config)."""
    if not item.get("fotos"):
        return None
    f = item.get("foto_original") or ({"url": item["imagem"], "credito": item.get("imagem_credito", "")} if item.get("imagem") else None)
    if not f or not f.get("url"):
        return None
    credito = (f.get("credito") or "").strip()
    if credito_bloqueado(credito):
        return None  # foto de banco pago ou agência parceira: a licença não vale para outros sites
    if credito and item["fonte"].lower() not in credito.lower():
        credito = f"{credito} / {item['fonte']}"
    return {"url": f["url"], "credito": credito or item["fonte"], "ilustrativa": False}


def _orgao(url: str) -> str:
    host = re.sub(r"^www\.", "", url.split("/")[2]) if "//" in url else url
    nomes = {"es.gov.br": "Governo do ES", "vitoria.es.gov.br": "Prefeitura de Vitória",
             "vilavelha.es.gov.br": "Prefeitura de Vila Velha", "serra.es.gov.br": "Prefeitura da Serra",
             "cariacica.es.gov.br": "Prefeitura de Cariacica", "agenciabrasil.ebc.com.br": "Agência Brasil",
             "pc.es.gov.br": "Polícia Civil do ES", "sesp.es.gov.br": "Sesp-ES", "pm.es.gov.br": "PMES",
             "saude.es.gov.br": "Sesa-ES", "sedu.es.gov.br": "Sedu-ES", "detran.es.gov.br": "Detran-ES",
             "bombeiros.es.gov.br": "Corpo de Bombeiros do ES", "der.es.gov.br": "DER-ES"}
    if host in nomes:
        return nomes[host]
    if host.endswith(".es.gov.br") and host.split(".")[0] not in ("www",):
        return f"{host.split('.')[0].upper()}-ES" if host.count(".") == 3 else "Governo do ES"
    return host


def _do_banco(redator, a: dict, cands: list[dict], usadas: set) -> dict | None:
    """A IA escolhe, entre as fotos autorizadas, uma que combine com a matéria."""
    cands = [c for c in cands if c["url"] not in usadas][:10]
    if not cands:
        return None
    opcoes = [{"descricao": f'{c["titulo"]} — {c["descricao"][:200]} (foto: {c["credito"]})'} for c in cands]
    try:
        k = redator.escolher_foto(a["titulo"], a["linha_fina"], opcoes, arquivo=True)
    except Exception as e:  # noqa: BLE001
        log.warning("Falha ao escolher foto do banco: %s", e)
        return None
    if k is None:
        return None
    c = cands[k]
    usadas.add(c["url"])
    credito = c["credito"] if (c.get("fonte") or "").lower() in c["credito"].lower() or not c.get("fonte") else f'{c["credito"]} / {c["fonte"]}'
    return {"url": c["url"], "credito": credito, "ilustrativa": False, "arquivo": True}


def _ref(item: dict) -> dict:
    return {"nome": item["fonte"], "titulo": item["titulo"], "url": item["link"]}


def executar(simular: bool = False) -> int:
    cfg = carregar_config()
    ia = cfg["ia"]
    redator = Redator(cfg, simular=simular)

    artigos = carregar_artigos()
    vistos = ler_json(VISTOS, {})  # id do item -> data em que foi visto

    itens = coletar(cfg["fontes"])
    log.info("Coletados %d itens", len(itens))
    recentes_limite = (datetime.now(timezone.utc) - timedelta(hours=36)).isoformat()
    novos = [i for i in itens if i["id"] not in vistos and i["data"] >= recentes_limite]
    log.info("Novos e recentes: %d", len(novos))

    publicados = []
    titulos_existentes = {a["titulo"].lower() for a in artigos}
    palavras_existentes = [_palavras(a["titulo"]) for a in artigos[:300]]
    # o mesmo fato vindo de duas fontes no mesmo lote: fica só o primeiro
    novos_unicos = []
    for i in novos:
        if not _repetida(i["titulo"], [_palavras(x["titulo"]) for x in novos_unicos]):
            novos_unicos.append(i)
        else:
            vistos[i["id"]] = i["data"]
    novos = novos_unicos

    # 1) Matérias oficiais (reescrita completa de fonte pública)
    for item in [i for i in novos if i["tipo"] == "oficial"][: ia["max_oficiais_por_execucao"]]:
        vistos[item["id"]] = item["data"]
        if _repetida(item["titulo"], palavras_existentes):
            continue
        if item.get("fotos") and not redator.simular:
            ler_completo(item, foto=True)
        try:
            dados = redator.reescrever_oficial(item)
        except Exception as e:  # noqa: BLE001
            log.error("Falha ao reescrever %s: %s", item["link"], e)
            continue
        if dados and dados["titulo"].lower() not in titulos_existentes and not _repetida(dados["titulo"], palavras_existentes):
            palavras_existentes.append(_palavras(dados["titulo"]))
            publicados.append(_artigo(dados, _editoria_final(cfg, item["editoria"], dados), "oficial", [_ref(item)], _foto_original(item)))
            titulos_existentes.add(dados["titulo"].lower())

    # 2) Resumos com crédito, distribuídos entre editorias
    por_editoria = defaultdict(list)
    for i in novos:
        if i["tipo"] == "resumo":
            por_editoria[i["editoria"]].append(i)
    # foco no ES: até metade das vagas vai primeiro para as fontes capixabas
    fila = por_editoria.pop("es", [])[: max(1, ia["max_resumos_por_execucao"] // 2)]
    while any(por_editoria.values()) and len(fila) < ia["max_resumos_por_execucao"]:
        for ed in list(por_editoria):
            # foco no ES: as fontes capixabas ganham 3 vagas por rodada
            for _ in range(3 if ed == "es" else 1):
                if por_editoria[ed] and len(fila) < ia["max_resumos_por_execucao"]:
                    fila.append(por_editoria[ed].pop(0))
    for item in fila:
        vistos[item["id"]] = item["data"]
        if _repetida(item["titulo"], palavras_existentes):
            continue
        if cfg["portal"].get("ler_texto_completo") and not redator.simular:
            ler_completo(item, foto=item.get("fotos", False))
        try:
            dados = redator.resumir(item)
        except Exception as e:  # noqa: BLE001
            log.error("Falha ao resumir %s: %s", item["link"], e)
            continue
        if dados and dados["titulo"].lower() not in titulos_existentes and not _repetida(dados["titulo"], palavras_existentes):
            palavras_existentes.append(_palavras(dados["titulo"]))
            publicados.append(_artigo(dados, _editoria_final(cfg, item["editoria"], dados), "resumo", [_ref(item)], _foto_original(item)))
            titulos_existentes.add(dados["titulo"].lower())

    # 3) Matérias originais: explicadores que cruzam várias fontes
    janela = (datetime.now(timezone.utc) - timedelta(hours=18)).isoformat()
    ultimos_originais = {a["editoria"] for a in artigos if a["modo"] == "original" and a["publicado_em"] >= janela}
    if any(cfg["editorias"].get(e, {}).get("grupo") == "es" for e in ultimos_originais):
        ultimos_originais.add("es")
    candidatas = defaultdict(list)
    for i in itens:
        if i["data"] >= janela and i["editoria"] not in ultimos_originais:
            candidatas[i["editoria"]].append(i)
    feitas = 0
    # o ES vem sempre primeiro na fila dos explicadores
    for ed, lista in sorted(candidatas.items(), key=lambda kv: (kv[0] != "es", -len({i["fonte"] for i in kv[1]}))):
        if feitas >= ia["max_originais_por_execucao"]:
            break
        lista = lista[:40]
        if len({i["fonte"] for i in lista}) < 2:
            continue
        try:
            nome_ed = "Espírito Santo" if ed == "es" else cfg["editorias"][ed]["nome"]
            pauta = redator.escolher_pauta(nome_ed, lista)
            if not pauta:
                continue
            escolhidos = [lista[i] for i in pauta["indices"]][:6]
            if cfg["portal"].get("ler_texto_completo") and not redator.simular:
                for it in escolhidos:
                    ler_completo(it, foto=it.get("fotos", False))
            dados = redator.escrever_original(escolhidos, pauta["angulo"], ed)
        except Exception as e:  # noqa: BLE001
            log.error("Falha no explicador de %s: %s", ed, e)
            continue
        if dados:
            foto = next((f for f in (_foto_original(i) for i in escolhidos) if f), None)
            publicados.append(_artigo(dados, _editoria_final(cfg, ed, dados), "original", [_ref(i) for i in escolhidos], foto))
            feitas += 1

    # Banco de fotos autorizadas: guarda as fotos originais das fontes liberadas
    novas_fotos = []
    for i in itens:
        f = _foto_original(i) if i.get("fotos") and (i.get("foto_original") or i.get("imagem")) else None
        if f:
            novas_fotos.append({"url": f["url"], "credito": f["credito"], "titulo": i["titulo"],
                                "descricao": (i.get("resumo_feed") or "")[:300], "fonte": i["fonte"], "data": i["data"]})
    for a in publicados:
        if a.get("imagem") and not a["imagem"].get("ilustrativa") and not a["imagem"].get("arquivo"):
            novas_fotos.append({"url": a["imagem"]["url"], "credito": a["imagem"]["credito"], "titulo": a["titulo"],
                                "descricao": a["linha_fina"], "fonte": a["fontes"][0]["nome"], "data": a["publicado_em"]})
    banco = banco_fotos.guardar(banco_fotos.carregar(), novas_fotos)

    # Matérias sem foto (as novas e as dos últimos 3 dias): procura uma foto relacionada nas fontes autorizadas
    limite_rec = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    fontes_foto = {f["nome"]: f for f in cfg["fontes"] if f.get("fotos")}
    grupo_es = {k for k, v in cfg["editorias"].items() if v.get("grupo") == "es"}
    recentes = [a for a in artigos if not a.get("imagem") and a.get("publicado_em", "") >= limite_rec]
    # primeiro as que vieram de fonte autorizada (basta reler a página), depois as do ES, depois o resto
    alvos = [a for a in publicados if not a.get("imagem")]
    alvos += [a for a in recentes if (a.get("fontes") or [{}])[0].get("nome") in fontes_foto]
    alvos += [a for a in recentes if a not in alvos and a.get("editoria") in grupo_es][:10]
    alvos += [a for a in recentes if a not in alvos][:6]
    alvos.sort(key=lambda a: (a.get("editoria") not in grupo_es))
    dominios = (cfg.get("imagens") or {}).get("sites_autorizados", [])
    usadas_banco = {a["imagem"]["url"] for a in artigos[:60] if a.get("imagem")}
    buscas = 0
    for a in alvos:
        # 1) a própria matéria original (fonte autorizada) tem foto? (corrige matérias antigas)
        ref = (a.get("fontes") or [{}])[0]
        if ref.get("nome") in fontes_foto and ref.get("url"):
            item = {"link": ref["url"], "fonte": ref["nome"], "fotos": True, "texto": ""}
            ler_completo(item, foto=True)
            f = _foto_original(item)
            if f:
                a["imagem"] = f
                log.info("Foto original recuperada para '%s': %s", a["titulo"][:60], f["credito"])
                continue
        texto_ref = a["linha_fina"] + " " + " ".join(a.get("corpo") or [])[:400]
        # 2) banco de fotos autorizadas
        foto = _do_banco(redator, a, banco_fotos.candidatas(banco, a["titulo"], texto_ref), usadas_banco)
        # 3) busca na web, só nos sites autorizados, por notícias do mesmo tema
        if not foto and dominios and buscas < 6:
            buscas += 1
            achadas = []
            try:
                for url in redator.buscar_paginas(a["titulo"], a["linha_fina"], dominios):
                    pag = {"link": url, "fonte": "", "fotos": True, "texto": "", "titulo": ""}
                    ler_completo(pag, foto=True)
                    fo = pag.get("foto_original")
                    if fo and not credito_bloqueado(fo["credito"]) and not banco_fotos.GENERICA.search(fo["url"]):
                        achadas.append({"url": fo["url"], "credito": fo["credito"] or _orgao(url),
                                        "titulo": pag.get("titulo_pagina") or url.rsplit("/", 1)[-1].replace("-", " "),
                                        "descricao": (pag.get("texto") or "")[:300], "fonte": _orgao(url), "data": ""})
            except Exception as e:  # noqa: BLE001
                log.warning("Falha na busca de foto relacionada: %s", e)
            log.info("Busca de foto para '%s': %d páginas com foto", a["titulo"][:60], len(achadas))
            if achadas:
                banco = banco_fotos.guardar(banco, achadas)
                foto = _do_banco(redator, a, achadas, usadas_banco)
        if foto:
            a["imagem"] = foto
            log.info("Foto relacionada para '%s': %s", a["titulo"][:60], foto["credito"])
    log.info("Fotos relacionadas: %d matérias analisadas, %d buscas na web", len(alvos), buscas)

    # Fotos ilustrativas para as matérias que não trouxeram foto de fonte oficial
    fonte_fotos = (cfg.get("imagens") or {}).get("fonte", "nenhuma")
    if fonte_fotos in ("unsplash", "pexels"):
        usados = {a["imagem"]["url"] for a in artigos[:200] if a.get("imagem")}
        for a in publicados:
            if a.get("imagem") or not a.get("_busca_imagem"):
                continue
            candidatas = buscar_candidatas(a["_busca_imagem"], usados, fonte_fotos)
            try:
                i = redator.escolher_foto(a["titulo"], a["linha_fina"], candidatas)
            except Exception as e:  # noqa: BLE001
                log.warning("Falha ao escolher foto: %s", e)
                i = None
            if i is None:
                continue  # nenhuma foto combina: a matéria fica com a capa desenhada
            foto = candidatas[i]
            registrar_uso(foto)
            foto["conferida"] = True
            a["imagem"] = foto
            usados.add(foto["url"])
    for a in publicados:
        a.pop("_busca_imagem", None)
    log.info("Fotos: %d originais, %d de banco conferidas, %d com capa desenhada",
             sum(1 for a in publicados if a.get("imagem") and not a["imagem"].get("ilustrativa")),
             sum(1 for a in publicados if a.get("imagem") and a["imagem"].get("ilustrativa")),
             sum(1 for a in publicados if not a.get("imagem")))

    # Limpeza única: fotos de arquivo escolhidas por engano na rodada de 08/12 às 19h (a IA disse "nenhuma serve")
    erradas = ("Caminhão bate em poste na BR 262", "Marataízes abre processo seletivo", "Ituano anuncia o atacante",
               "Santos inicia troca de gramado", "Comissão da Câmara debate enquadramento automático")
    for a in artigos:
        if a.get("imagem", {}) and a["imagem"].get("arquivo") and a["titulo"].startswith(erradas) and not a.get("_limpo"):
            a["imagem"], a["_limpo"] = None, True
            if cfg["portal"].get("exigir_foto"):
                admin.abrir_avisos([a], cfg) if admin.ativo() else None

    # Nacionais/mundo sem foto saem com a capa da marca; só as do ES esperam a foto do administrador
    if cfg["portal"].get("exigir_foto") and not cfg["portal"].get("exigir_foto_nacional", False):
        for a in publicados + artigos:
            if not a.get("imagem") and a.get("editoria") not in grupo_es:
                a["sem_foto_ok"] = True

    # Painel do administrador: matérias novas sem foto viram aviso; as que ganharam foto têm o aviso fechado
    if admin.ativo():
        admin.garantir_rotulos()
        admin.fechar_resolvidos(artigos + publicados)
        admin.expirar(artigos)
        admin.sincronizar_avisos(artigos)
        if cfg["portal"].get("exigir_foto"):
            admin.abrir_avisos([a for a in publicados if not a.get("imagem") and not a.get("sem_foto_ok")], cfg)

    # Salva (mais novos primeiro), corta o excesso e limpa a memória de itens vistos
    ids = {a["id"] for a in artigos}
    novos_artigos = [a for a in publicados if a["id"] not in ids]
    artigos = (novos_artigos + artigos)[: ia["max_artigos_no_site"]]
    limite_vistos = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    vistos = {k: v for k, v in vistos.items() if v >= limite_vistos}
    salvar_json(ARTIGOS, artigos)
    salvar_json(VISTOS, vistos)
    log.info("Publicadas %d matérias novas (%d no site)", len(novos_artigos), len(artigos))
    return len(novos_artigos)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Robô de notícias do Pulso")
    p.add_argument("--simular", action="store_true", help="não chama a IA; gera texto de teste")
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    executar(simular=a.simular)
