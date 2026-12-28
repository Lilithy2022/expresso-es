"""Painel do administrador pelo GitHub (Issues).

- Matéria sem foto: o robô abre um aviso ("issue") com a etiqueta foto-pendente. O administrador responde
  arrastando a foto e escrevendo "Crédito: Nome/Órgão". Também aceita "publicar" (sai com a capa desenhada)
  ou "descartar". Sem resposta em 24h, o aviso é fechado e a matéria não vai ao ar.
- Banner: o administrador abre um aviso pelo modelo "Novo banner" (etiqueta banner) com o espaço, o link e a imagem.

Só respostas do dono do repositório (ou colaboradores) são aceitas.
"""
import json
import logging
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from .util import AJUSTES, ARTIGOS, DADOS, carregar_artigos, agora_iso, carregar_config, hash_curto, ler_json, salvar_json, slugify

log = logging.getLogger("pulso.admin")

MIDIA = DADOS / "midia"
BANNERS = DADOS / "banners.json"
AUTORIZADOS = {"OWNER", "MEMBER", "COLLABORATOR"}
ROTULOS = {"foto-pendente": "D93F0B", "banner": "1F4FA8", "edicao": "FBCA04", "ES": "0E8A16", "Nacional": "5319E7"}
ESPACOS_VALIDOS = ("topo", "lateral", "lateral_2", "meio", "materia", "rodape")


# ----------------------------------------------------------------- API do GitHub
def _repo() -> str:
    return os.environ.get("GITHUB_REPOSITORY", "")


def ativo() -> bool:
    return bool(os.environ.get("GITHUB_TOKEN") and _repo())


def _api(metodo: str, caminho: str, dados=None):
    url = f"https://api.github.com/repos/{_repo()}{caminho}"
    corpo = json.dumps(dados).encode() if dados is not None else None
    req = urllib.request.Request(url, data=corpo, method=metodo, headers={
        "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "expresso-es-robo",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        txt = r.read()
        return json.loads(txt) if txt else None


def garantir_rotulos() -> None:
    for nome, cor in ROTULOS.items():
        try:
            _api("POST", "/labels", {"name": nome, "color": cor})
        except urllib.error.HTTPError as e:
            if e.code != 422:  # 422 = já existe
                log.warning("Não foi possível criar a etiqueta %s: %s", nome, e)


def _comentar(n: int, texto: str) -> None:
    _api("POST", f"/issues/{n}/comments", {"body": texto})


def _fechar(n: int, texto: str) -> None:
    try:
        _comentar(n, texto)
        _api("PATCH", f"/issues/{n}", {"state": "closed"})
    except Exception as e:  # noqa: BLE001
        log.warning("Não foi possível fechar o aviso #%s: %s", n, e)


def _abertos(rotulo: str) -> list[dict]:
    return _api("GET", f"/issues?state=open&labels={rotulo}&per_page=100") or []


# ----------------------------------------------------------------- imagens enviadas
def _urls_imagens(texto: str) -> list[str]:
    # imagens já enviadas pelo painel ficam no repositório (data/midia/...)
    urls = [m for m in re.findall(r"(?<![\w/])(midia/[\w.\-]+\.(?:jpe?g|png|webp|gif))", texto or "", re.I)
            if (DADOS / m).exists()]
    urls += re.findall(r"!\[[^\]]*\]\((https?://[^)\s]+)\)", texto or "")
    urls += re.findall(r'<img[^>]+src="(https?://[^"]+)"', texto or "", re.I)
    return urls


def _baixar(url: str, nome: str, largura_max: int = 1600) -> str | None:
    """Baixa a imagem anexada no GitHub e guarda em data/midia. Devolve o caminho público (/midia/...)."""
    if url.startswith("midia/"):  # já está no repositório (enviada pelo painel)
        return "/" + url
    dados, tipo = None, ""
    for com_token in (False, True):
        hdr = {"User-Agent": "expresso-es-robo"}
        if com_token:
            hdr["Authorization"] = f"Bearer {os.environ.get('GITHUB_TOKEN', '')}"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=60) as r:
                tipo = r.headers.get("Content-Type", "")
                dados = r.read()
            break
        except Exception as e:  # noqa: BLE001
            log.info("Download da imagem falhou (%s): %s", "com token" if com_token else "sem token", e)
    if not dados or not tipo.startswith("image/"):
        return None
    ext = {"image/png": "png", "image/webp": "webp", "image/gif": "gif"}.get(tipo.split(";")[0], "jpg")
    MIDIA.mkdir(parents=True, exist_ok=True)
    destino = MIDIA / f"{nome}.{ext}"
    destino.write_bytes(dados)
    try:  # reduz fotos grandes para o site ficar leve
        from PIL import Image
        with Image.open(destino) as im:
            if im.width > largura_max and ext in ("jpg", "png", "webp"):
                im.thumbnail((largura_max, largura_max * 3))
                im.save(destino, quality=85, optimize=True)
    except Exception:  # noqa: BLE001
        pass
    return f"/midia/{destino.name}"


def limpar_credito(c: str) -> str:
    c = re.sub(r"(?i)\.{0,3}\s*leia mais.*$", "", c or "")          # "... Leia mais em https://..."
    c = re.sub(r"https?://\S+", "", c)
    c = re.sub(r"(?i)^\s*(fotos?|cr[eé]dito)\s*:\s*", "", c)
    return re.sub(r"\s+", " ", c).strip(" .-–")[:90]


def _credito(texto: str) -> str:
    m = re.search(r"(?:cr[eé]dito|foto)\s*:\s*([^\n<]{2,200})", texto or "", re.I)
    return limpar_credito(m.group(1)) if m else ""


def sincronizar_avisos(artigos: list[dict]) -> int:
    """Fecha avisos de foto que já não precisam de resposta (a matéria ganhou foto, foi liberada ou saiu do site)."""
    if not ativo():
        return 0
    por_aviso = {a["_aviso"]: a for a in artigos if a.get("_aviso")}
    fechados = 0
    for issue in _abertos("foto-pendente"):
        a = por_aviso.get(issue["number"])
        if a is None:
            _fechar(issue["number"], "Esta matéria não está mais esperando foto.")
        elif a.get("imagem") or a.get("sem_foto_ok"):
            _fechar(issue["number"], "Resolvido: a matéria já está publicada.")
            a["_aviso_fechado"] = True
        else:
            continue
        fechados += 1
    return fechados


# ----------------------------------------------------------------- matérias sem foto
def abrir_avisos(novas_sem_foto: list[dict], cfg: dict) -> None:
    """Uma matéria sem foto = um aviso para o administrador."""
    if not ativo() or not novas_sem_foto:
        return
    dono = os.environ.get("GITHUB_REPOSITORY_OWNER", "")
    grupo_es = {k for k, v in cfg["editorias"].items() if v.get("grupo") == "es"}
    for a in novas_sem_foto:
        ed = cfg["editorias"].get(a["editoria"], {}).get("nome", a["editoria"])
        fonte = (a.get("fontes") or [{}])[0]
        corpo = (
            f"{'@' + dono + ' ' if dono else ''}esta matéria está pronta, mas **ainda não tem foto** e só vai ao ar quando tiver.\n\n"
            f"**{a['titulo']}**\n_{a['linha_fina']}_\n\nEditoria: {ed}\n\n"
            + "\n\n".join(a.get("corpo", [])[:2]) + "\n\n"
            + (f"Matéria de referência: {fonte.get('url')}\n\n" if fonte.get("url") else "")
            + "---\n**Como responder** (aqui embaixo, em *Add a comment*):\n"
            "- **Para publicar com foto:** arraste a imagem para a caixa de comentário e escreva na mesma resposta "
            "`Crédito: Nome do fotógrafo/Órgão`. Use só fotos que você tem direito de usar.\n"
            "- **Para publicar sem foto** (com a capa desenhada): responda `publicar`.\n"
            "- **Para não publicar:** responda `descartar`.\n\n"
            "Sem resposta em 24 horas, a matéria é descartada automaticamente. "
            "Se o robô achar uma foto autorizada antes disso, ele publica sozinho e fecha este aviso."
        )
        rotulos = ["foto-pendente", "ES" if a["editoria"] in grupo_es else "Nacional"]
        try:
            r = _api("POST", "/issues", {"title": f"Foto pendente: {a['titulo'][:200]}", "body": corpo, "labels": rotulos})
            a["_aviso"] = r["number"]
            a["_aviso_em"] = agora_iso()
            log.info("Aviso #%s aberto: %s", r["number"], a["titulo"][:60])
        except Exception as e:  # noqa: BLE001
            log.warning("Não foi possível abrir aviso para '%s': %s", a["titulo"][:60], e)


def fechar_resolvidos(artigos: list[dict]) -> None:
    """Fecha os avisos das matérias que ganharam foto automaticamente."""
    if not ativo():
        return
    for a in artigos:
        if a.get("_aviso") and a.get("imagem") and not a.get("_aviso_fechado"):
            _fechar(a["_aviso"], f"O robô encontrou uma foto autorizada (Foto: {a['imagem'].get('credito', '')}). "
                                 "A matéria foi publicada; não precisa fazer nada.")
            a["_aviso_fechado"] = True
            a["publicado_em"] = agora_iso()


def expirar(artigos: list[dict]) -> None:
    """Usado pelo robô de hora em hora: matéria sem foto há mais de 24h sai e o aviso é fechado."""
    if not ativo():
        return
    limite = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    vencidas = [a for a in artigos if a.get("_aviso") and not a.get("_aviso_fechado") and not a.get("imagem")
                and not a.get("sem_foto_ok") and (a.get("_aviso_em") or "9") < limite]
    for a in vencidas:
        _fechar(a["_aviso"], "Sem foto em 24 horas: matéria descartada.")
    if vencidas:
        ids = {a["id"] for a in vencidas}
        artigos[:] = [a for a in artigos if a["id"] not in ids]


def processar_pendentes(artigos: list[dict], cfg: dict) -> int:
    """Lê as respostas do administrador nos avisos abertos e aplica (foto, publicar, descartar, expirar)."""
    if not ativo():
        return 0
    # avisos em aberto + avisos fechados à mão nas últimas 48h cuja resposta ainda não foi lida
    recente = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()
    por_aviso = {a["_aviso"]: a for a in artigos if a.get("_aviso") and not a.get("_aviso_lido") and (
        not a.get("_aviso_fechado") or (not a.get("imagem") and not a.get("sem_foto_ok") and (a.get("_aviso_em") or "") >= recente))}
    if not por_aviso:
        return 0
    url_site = cfg["portal"]["url"].rstrip("/")
    abertos = {i["number"]: i for i in _abertos("foto-pendente")}
    limite = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    mudou, remover = 0, set()
    for n, a in por_aviso.items():
        issue = abertos.get(n)
        fechado_a_mao = issue is None
        if fechado_a_mao:  # o administrador fechou o aviso: ainda assim vale a resposta que deixou nele
            a["_aviso_fechado"] = True
            a["_aviso_lido"] = True
            issue = {"comments": 1}
        acao = None
        if issue.get("comments"):
            for c in reversed(_api("GET", f"/issues/{n}/comments?per_page=100") or []):
                if c.get("author_association") not in AUTORIZADOS or c.get("performed_via_github_app"):
                    continue
                texto = c.get("body") or ""
                imgs = _urls_imagens(texto)
                if imgs:
                    acao = ("foto", imgs[0], _credito(texto))
                elif re.search(r"\bdescartar\b", texto, re.I):
                    acao = ("descartar",)
                elif re.search(r"\bpublicar\b", texto, re.I):
                    acao = ("publicar",)
                if acao:
                    break
        if acao and acao[0] == "foto":
            caminho = _baixar(acao[1], f"{a['slug'][:60]}-{hash_curto(acao[1])[:6]}")
            if not caminho:
                _comentar(n, "Não consegui baixar essa imagem. Tente enviar de novo em JPG ou PNG.")
                continue
            a["imagem"] = {"url": url_site + caminho, "credito": acao[2] or "Divulgação", "ilustrativa": False, "manual": True}
            a["publicado_em"] = agora_iso()
            a["_aviso_fechado"] = True
            if fechado_a_mao:
                _comentar(n, f"Foto recebida. Matéria publicada: {url_site}/materia/{a['slug']}.html")
            else:
                _fechar(n, f"Foto recebida. Matéria publicada: {url_site}/materia/{a['slug']}.html")
            mudou += 1
        elif acao and acao[0] == "publicar":
            a["sem_foto_ok"] = True
            a["publicado_em"] = agora_iso()
            a["_aviso_fechado"] = True
            _fechar(n, f"Publicada com a capa desenhada: {url_site}/materia/{a['slug']}.html")
            mudou += 1
        elif acao and acao[0] == "descartar":
            remover.add(a["id"])
            _fechar(n, "Matéria descartada.")
            mudou += 1
        elif not fechado_a_mao and (a.get("_aviso_em") or "") < limite:
            remover.add(a["id"])
            _fechar(n, "Sem foto em 24 horas: matéria descartada.")
            mudou += 1
    if remover:
        artigos[:] = [a for a in artigos if a["id"] not in remover]
    return mudou


# ----------------------------------------------------------------- banners
def _campos_formulario(corpo: str) -> dict:
    """Lê o texto de um aviso feito pelo formulário (### Campo + valor) ou em texto livre (Campo: valor)."""
    campos = {}
    for titulo, valor in re.findall(r"###\s*([^\n]+)\n+(.*?)(?=\n###|\Z)", corpo or "", re.S):
        campos[titulo.strip().lower()] = valor.strip()
    for chave, valor in re.findall(r"^\s*(espa[cç]o|link|texto)\s*:\s*(.+)$", corpo or "", re.I | re.M):
        campos.setdefault(chave.lower(), valor.strip())
    return campos


def processar_banners(cfg: dict) -> int:
    if not ativo():
        return 0
    banners = ler_json(BANNERS, {})
    feitos = 0
    for issue in _abertos("banner"):
        if issue.get("author_association") not in AUTORIZADOS:
            continue
        n, corpo = issue["number"], issue.get("body") or ""
        c = _campos_formulario(corpo)
        espaco_txt = next((v for k, v in c.items() if k.startswith("espa")), "")
        espaco = next((e for e in ESPACOS_VALIDOS if re.search(rf"\b{e}\b", espaco_txt.lower().replace("lateral 2", "lateral_2"))), None)
        if not espaco:
            _comentar(n, "Não entendi o espaço do banner. Edite o aviso e escolha um de: " + ", ".join(ESPACOS_VALIDOS))
            continue
        if re.search(r"\bremover\b", corpo, re.I):
            banners.pop(espaco, None)
            feitos += 1
            _fechar(n, f"Banner do espaço **{espaco}** removido. O espaço volta a mostrar \"Anuncie aqui\".")
            continue
        def _img_do_campo(prefixo):
            v = next((v for k, v in c.items() if prefixo in k), "")
            return (_urls_imagens(v) or [None])[0]
        imgs = _urls_imagens(corpo)
        img_pc = _img_do_campo("computador") or (imgs[0] if imgs else None)
        img_cel = _img_do_campo("celular") or (imgs[1] if len(imgs) > 1 else None)
        if not img_pc:
            _comentar(n, "Faltou a imagem do banner. Edite o aviso e arraste a imagem para o campo correspondente.")
            continue
        base = cfg["portal"]["url"].rstrip("/")
        nome = f"banner-{espaco}-{hash_curto(img_pc)[:6]}"
        p1 = _baixar(img_pc, nome, largura_max=2000)
        p2 = _baixar(img_cel, nome + "-celular", largura_max=1000) if img_cel else None
        if not p1:
            _comentar(n, "Não consegui baixar a imagem do banner. Tente enviar de novo em JPG, PNG ou GIF.")
            continue
        link = next((v for k, v in c.items() if k.startswith("link")), "").strip()
        link = link if link.startswith("http") else ""
        texto = next((v for k, v in c.items() if k.startswith("nome") or k.startswith("texto")), "")
        original = ((cfg.get("publicidade") or {}).get("espacos") or {}).get(espaco, {})
        banners[espaco] = {**{k: original[k] for k in ("tamanho", "tamanho_celular") if k in original},
                           "tipo": "imagem", "imagem": base + p1, "link": link or "#",
                           "alt": (texto if texto and texto != "_No response_" else "Publicidade")}
        if p2:
            banners[espaco]["imagem_celular"] = base + p2
        feitos += 1
        _fechar(n, f"Banner publicado no espaço **{espaco}**. Ele aparece no site em alguns minutos.")
    if feitos:
        salvar_json(BANNERS, banners)
    return feitos


# ----------------------------------------------------------------- edições pelo painel (corrigir, criar, tirar do ar)
def _paragrafos(texto: str, url_site: str = "") -> list[str]:
    """Texto do painel → parágrafos. Linhas "## …" viram intertítulos e "[[foto:…]]" fotos no meio do texto."""
    partes = re.split(r"\n\s*\n", (texto or "").strip())
    if len(partes) == 1 and not re.search(r"^(##\s|\[\[foto:)", texto or "", re.M):
        partes = (texto or "").strip().split("\n")
    blocos = []
    for parte in partes:
        atual = []
        for linha in parte.split("\n"):
            l = linha.strip()
            if l.startswith("## ") or l.startswith("[[foto:"):
                if atual:
                    blocos.append(" ".join(atual)); atual = []
                if l.startswith("[[foto:midia/") and url_site:
                    l = "[[foto:" + url_site + "/" + l[len("[[foto:"):]
                blocos.append(re.sub(r"\s+", " ", l))
            elif l:
                atual.append(l)
        if atual:
            blocos.append(re.sub(r"\s+", " ", " ".join(atual)))
    return [b for b in blocos if b.strip()]


def _aplicar_capa(a: dict, pedido: dict) -> None:
    """capa: true + capa_horas (número) ou capa_ate (data e hora ISO) põe a matéria na capa; capa: false tira."""
    if "capa" not in pedido:
        return
    if not pedido.get("capa"):
        a["capa_ate"] = None
        return
    ate = None
    if pedido.get("capa_ate"):
        try:
            ate = datetime.fromisoformat(str(pedido["capa_ate"]).replace("Z", "+00:00"))
            if ate.tzinfo is None:
                ate = ate.replace(tzinfo=timezone(timedelta(hours=-3)))  # horário de Brasília
        except ValueError:
            ate = None
    if ate is None:
        horas = max(1, min(24 * 30, int(float(pedido.get("capa_horas") or 24))))
        ate = datetime.now(timezone.utc) + timedelta(hours=horas)
    a["capa_ate"] = ate.astimezone(timezone.utc).isoformat(timespec="minutes")
    a["capa_desde"] = agora_iso()


def processar_edicoes(artigos: list[dict], cfg: dict) -> int:
    if not ativo():
        return 0
    url_site = cfg["portal"]["url"].rstrip("/")
    feitos = 0
    for issue in _abertos("edicao"):
        n = issue["number"]
        if issue.get("author_association") not in AUTORIZADOS:
            continue
        m = re.search(r"```json\s*(\{.*?\})\s*```", issue.get("body") or "", re.S)
        try:
            pedido = json.loads(m.group(1)) if m else None
        except json.JSONDecodeError:
            pedido = None
        if not pedido:
            _fechar(n, "Não entendi este pedido de edição. Use o painel em /admin.")
            continue
        acao = pedido.get("acao")
        foto = None
        if pedido.get("foto"):
            caminho = _baixar(pedido["foto"], f"edicao-{hash_curto(pedido['foto'])[:8]}")
            if caminho:
                foto = {"url": url_site + caminho, "credito": limpar_credito(pedido.get("credito")) or "Divulgação",
                        "ilustrativa": False, "manual": True, "legenda": (pedido.get("legenda") or "").strip()[:200]}
        if acao == "nova":
            titulo = (pedido.get("titulo") or "").strip()
            corpo = _paragrafos(pedido.get("texto"), url_site)
            editoria = pedido.get("editoria") if pedido.get("editoria") in cfg["editorias"] else "grande-vitoria"
            if not titulo or not corpo:
                _fechar(n, "Faltou título ou texto. A matéria não foi criada.")
                continue
            ident = hash_curto(f"manual|{titulo}|{agora_iso()}")
            artigos.insert(0, {
                "id": ident, "slug": f"{slugify(titulo, 70)}-{ident[:6]}", "editoria": editoria, "modo": "oficial",
                "titulo": titulo, "linha_fina": (pedido.get("linha_fina") or "").strip(), "corpo": corpo, "tags": [],
                "fontes": [{"nome": cfg["portal"].get("assinatura") or "Redação", "titulo": titulo, "url": url_site}],
                "imagem": foto, "sem_foto_ok": not foto, "publicado_em": agora_iso(), "manual": True,
                "patrocinado": {"empresa": (pedido.get("patrocinador") or "").strip()[:80]} if pedido.get("patrocinado") else None,
            })
            _aplicar_capa(artigos[0], pedido)
            _fechar(n, f"Matéria publicada: {url_site}/materia/{artigos[0]['slug']}.html (aparece em alguns minutos)")
            feitos += 1
            continue
        a = next((x for x in artigos if x["id"] == pedido.get("id")), None)
        if not a:
            _fechar(n, "Não encontrei essa matéria (talvez já tenha saído do site).")
            continue
        if acao == "tirar":
            artigos[:] = [x for x in artigos if x["id"] != a["id"]]
            _fechar(n, f"Matéria retirada do site: {a['titulo']}")
        elif acao == "capa":
            _aplicar_capa(a, {**pedido, "capa": pedido.get("capa", True)})
            _fechar(n, "Capa atualizada: " + (f"{a['titulo']} fica na capa até {a['capa_ate']}" if a.get("capa_ate") else f"{a['titulo']} saiu da capa"))
        elif acao == "editar":
            if (pedido.get("titulo") or "").strip():
                a["titulo"] = pedido["titulo"].strip()
            if "linha_fina" in pedido:
                a["linha_fina"] = (pedido.get("linha_fina") or "").strip()
            if (pedido.get("texto") or "").strip():
                a["corpo"] = _paragrafos(pedido["texto"], url_site)
            if pedido.get("editoria") in cfg["editorias"]:
                a["editoria"] = pedido["editoria"]
            if "patrocinado" in pedido:
                a["patrocinado"] = {"empresa": (pedido.get("patrocinador") or "").strip()[:80]} if pedido["patrocinado"] else None
            if foto:
                a["imagem"] = foto
                a["_aviso_fechado"] = True
            elif pedido.get("sem_foto"):
                a["imagem"], a["sem_foto_ok"] = None, True
            elif a.get("imagem") and (pedido.get("credito") or "").strip():
                a["imagem"] = {**a["imagem"], "credito": limpar_credito(pedido["credito"])}
            _aplicar_capa(a, pedido)
            a["editado_em"] = agora_iso()
            _fechar(n, f"Alterações salvas: {url_site}/materia/{a['slug']}.html (aparecem em alguns minutos)")
        else:
            _fechar(n, "Pedido de edição desconhecido.")
            continue
        feitos += 1
    return feitos


# ----------------------------------------------------------------- execução avulsa (respostas do administrador)
def _guardar_ajustes(antes: dict, depois: list[dict]) -> None:
    """Grava só o que o painel mudou em ajustes.json (o robô continua dono de artigos.json)."""
    aj = ler_json(AJUSTES, {"artigos": {}, "novas": []})
    aj.setdefault("artigos", {}); aj.setdefault("novas", [])
    ids_depois = {a["id"] for a in depois}
    for i in antes:
        if i not in ids_depois:
            aj["artigos"][i] = {"remover": True, "em": agora_iso()}
    for a in depois:
        if a["id"] not in antes:
            if not any(n["id"] == a["id"] for n in aj["novas"]):
                aj["novas"].insert(0, a)
            continue
        mudou = {k: v for k, v in a.items() if antes[a["id"]].get(k) != v}
        if mudou:
            aj["artigos"].setdefault(a["id"], {}).update(mudou)
            aj["artigos"][a["id"]]["em"] = agora_iso()
    # limpeza: guarda no máximo 15 dias de ajustes e 100 matérias novas
    corte = (datetime.now(timezone.utc) - timedelta(days=15)).isoformat()
    aj["artigos"] = {k: v for k, v in aj["artigos"].items() if v.get("em", "") >= corte}
    aj["novas"] = aj["novas"][:100]
    salvar_json(AJUSTES, aj)


def executar() -> None:
    import copy
    cfg = carregar_config()
    if not ativo():
        log.info("Painel do GitHub desligado (sem GITHUB_TOKEN).")
        return
    garantir_rotulos()
    artigos = carregar_artigos()
    antes = {a["id"]: copy.deepcopy(a) for a in artigos}
    p = processar_pendentes(artigos, cfg)
    b = processar_banners(cfg)
    e = processar_edicoes(artigos, cfg)
    sincronizar_avisos(artigos)
    _guardar_ajustes(antes, artigos)
    log.info("Painel: %d matérias resolvidas, %d banners atualizados, %d edições", p, b, e)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    executar()
