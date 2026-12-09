"""Funções compartilhadas: configuração, arquivos JSON, datas e slugs."""
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "data"
ARTIGOS = DADOS / "artigos.json"
VISTOS = DADOS / "vistos.json"
AJUSTES = DADOS / "ajustes.json"  # mudanças feitas pelo painel (fotos, edições, novas, retiradas)


def carregar_artigos() -> list:
    """Matérias do robô com as mudanças do painel aplicadas por cima.
    O robô escreve artigos.json; o painel só escreve ajustes.json — assim os dois nunca brigam pelo mesmo arquivo."""
    artigos = ler_json(ARTIGOS, [])
    aj = ler_json(AJUSTES, {"artigos": {}, "novas": []})
    ids = {a["id"] for a in artigos}
    for nova in aj.get("novas", []):
        if nova["id"] not in ids:
            artigos.insert(0, dict(nova))
    saida = []
    for a in artigos:
        o = aj.get("artigos", {}).get(a["id"])
        if o and o.get("remover"):
            continue
        if o:
            a.update({k: v for k, v in o.items() if k != "remover"})
        saida.append(a)
    return saida


def carregar_config() -> dict:
    with open(RAIZ / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def ler_json(caminho: Path, padrao):
    if caminho.exists():
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    return padrao


def salvar_json(caminho: Path, dados) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    tmp.replace(caminho)


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def slugify(texto: str, limite: int = 80) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t).strip("-").lower()
    return t[:limite].rstrip("-") or "materia"


def hash_curto(texto: str) -> str:
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()[:10]


def limpar_html(html: str) -> str:
    """Remove tags e espaços extras de trechos HTML vindos de feeds."""
    if not html:
        return ""
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    t = re.sub(r"<br\s*/?>|</p>", "\n", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    import html as _h
    t = _h.unescape(t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n\n", t)
    return t.strip()
