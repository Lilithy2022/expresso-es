"""A redação: prompts e chamadas ao Claude que transformam itens de feed em matérias."""
import json
import logging
import os
import re

log = logging.getLogger("pulso.redator")

REGRAS = """Você é repórter do portal de notícias {portal}. Escreva em português do Brasil,
em tom jornalístico, claro e neutro.

Regras inegociáveis:
1. Use SOMENTE fatos presentes no material fornecido. Não invente números, nomes, datas, falas ou detalhes.
   Se algo não está no material, não escreva.
2. Escreva com suas próprias palavras. Nunca copie frases do material; no máximo uma citação curta
   (menos de 15 palavras) entre aspas, atribuída a quem falou.
3. Neutralidade: em política, apresente as posições envolvidas sem adjetivos de juízo e sem opinião própria.
4. Saúde: não dê conselho médico além do que o material diz; não exagere riscos nem curas.
{regra_fonte}
6. Se o material for insuficiente, confuso, publicitário ou não for notícia, responda {{"pular": true}}.

Responda APENAS com um objeto JSON válido, sem texto antes ou depois."""

FORMATO = """Formato da resposta:
{{
  "titulo": "título informativo, até 90 caracteres, sem caixa alta",
  "linha_fina": "uma frase que complementa o título, até 160 caracteres",
  "corpo": ["parágrafo 1", "parágrafo 2", ...],
  "tags": ["até 4 palavras-chave"],
  "busca_imagem": "2 a 4 palavras EM INGLÊS para buscar uma foto ilustrativa genérica do tema (ex.: 'city bus terminal', 'hospital emergency room'). DEIXE VAZIO (\"\") quando a notícia for sobre um evento, festa, pessoa, lugar ou instituição específicos que uma foto genérica de banco de imagens não representaria bem (ex.: uma festa religiosa local, um político, um time, um prédio conhecido)."
}}
O corpo deve ter {paragrafos}."""


REGRA_FONTE_VISIVEL = '5. Atribua informações à fonte ("segundo a Agência Brasil", "de acordo com o g1").'
REGRA_FONTE_OCULTA = """5. Escreva como reportagem própria do portal. Atribua declarações e dados às fontes primárias que aparecem
   no material (órgãos públicos, empresas, polícia, tribunais, pesquisas, pessoas entrevistadas), como faria um
   jornalista. Nunca mencione o jornal, site ou agência de onde veio o material, e não diga que o texto foi feito por IA.
7. Reescreva por completo: estrutura, ordem e frases próprias. Não siga a sequência de parágrafos do material.
   Citações diretas só para falas de pessoas presentes no material, entre aspas e atribuídas a quem falou."""


class Redator:
    def __init__(self, cfg: dict, simular: bool = False):
        self.cfg = cfg
        self.portal = cfg["portal"]["nome"]
        self.oculto = cfg["portal"].get("creditos", "discreto") == "oculto"
        if not simular and not os.environ.get("ANTHROPIC_API_KEY"):
            raise SystemExit("Falta a chave ANTHROPIC_API_KEY. Cadastre-a nos secrets do GitHub (ou use --simular para testar).")
        self.simular = simular
        if self.simular:
            log.warning("Sem ANTHROPIC_API_KEY: rodando em MODO SIMULADO (texto gerado sem IA, só para teste).")
            self.cliente = None
        else:
            import anthropic
            self.cliente = anthropic.Anthropic()

    # ---------------------------------------------------------------- base
    def _criar(self, **kw):
        """Chamada à IA sem "pensamento estendido" (que consome o limite de texto e cortava as respostas)."""
        kw["max_tokens"] = max(kw.get("max_tokens", 0), 2000)
        try:
            resp = self.cliente.messages.create(thinking={"type": "disabled"}, **kw)
        except Exception as e:  # noqa: BLE001
            if "thinking" not in str(e).lower():
                raise
            kw["max_tokens"] = max(kw["max_tokens"], 8000)
            resp = self.cliente.messages.create(**kw)
        if getattr(resp, "stop_reason", "") == "max_tokens":
            log.warning("Resposta da IA cortada pelo limite de tamanho")
        return resp

    def _chamar(self, modelo: str, prompt: str, max_tokens: int = 3000) -> dict | None:
        resp = self._criar(
            model=modelo,
            max_tokens=max_tokens,
            system=REGRAS.format(portal=self.portal, regra_fonte=REGRA_FONTE_OCULTA if self.oculto else REGRA_FONTE_VISIVEL),
            messages=[{"role": "user", "content": prompt}],
        )
        texto = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        m = re.search(r"\{.*\}", texto, re.S)
        if not m:
            log.warning("Resposta sem JSON: %s", texto[:200])
            return None
        try:
            dados = json.loads(m.group(0))
        except json.JSONDecodeError:
            log.warning("JSON inválido: %s", texto[:200])
            return None
        if dados.get("pular"):
            return None
        if not dados.get("titulo") or not dados.get("corpo"):
            return None
        return dados

    def _instrucao_editoria(self, editoria: str) -> str:
        """Para fontes capixabas gerais, a IA escolhe a editoria do grupo ES."""
        if editoria != "es":
            return ""
        es = ", ".join(f'"{s}" ({e["nome"]})' for s, e in self.cfg["editorias"].items() if e.get("grupo") == "es")
        br = ", ".join(f'"{s}" ({e["nome"]})' for s, e in self.cfg["editorias"].items() if e.get("grupo") != "es")
        return (f'\nInclua também a chave "editoria". Se o fato acontece no Espírito Santo ou afeta diretamente o estado, '
                f'escolha uma destas: {es}. "grande-vitoria" vale para Vitória, Vila Velha, Serra, Cariacica, Viana, '
                'Guarapari e Fundão; "interior" para os demais municípios capixabas. '
                f'Se NÃO for um fato do Espírito Santo (notícia nacional, internacional, celebridades, cultura de fora), '
                f'escolha uma destas: {br}.')

    def escolher_foto(self, titulo: str, linha_fina: str, candidatas: list[dict], arquivo: bool = False) -> int | None:
        """A IA confere se alguma foto combina de verdade com a matéria.
        arquivo=True: fotos de arquivo de órgãos públicos (critério de tema); False: banco de imagens genérico (mais rígido)."""
        if not candidatas:
            return None
        if self.simular:
            return _escolha_simulada(candidatas)
        lista = "\n".join(f"[{i}] {c.get('descricao') or c.get('alt')}" for i, c in enumerate(candidatas))
        if arquivo:
            criterio = (
                "Essas fotos são de arquivo, de outras notícias de órgãos públicos, e serão publicadas com a marca "
                "'(arquivo)' no crédito. Escolha uma que mostre o MESMO TEMA, LUGAR, SERVIÇO ou INSTITUIÇÃO da matéria, "
                "mesmo que seja de outra data (ex.: ônibus ou terminal do Transcol para uma matéria sobre greve do "
                "Transcol; blocos de carnaval de Vitória para regras dos desfiles; fachada de um hospital para matéria "
                "sobre ele; viatura da polícia para uma ocorrência policial genérica). Rejeite só se a foto puder "
                "enganar o leitor: mostrar outra tragédia, acidente ou crime específico como se fosse este, mostrar "
                "autoridade ou pessoa identificável que não tem relação com a matéria, ou ser de outro tema."
            )
        else:
            criterio = (
                "Escolha a foto que ilustra o assunto de forma coerente, sem enganar o leitor. Rejeite fotos de outro "
                "país ou cultura quando a matéria for local, fotos de outro evento que o leitor confundiria com o fato "
                "noticiado (ex.: foto de uma festa para outra festa, pessoas identificáveis que não fazem parte da "
                "notícia), e qualquer foto só vagamente relacionada."
            )
        prompt = (
            f"Matéria do portal {self.portal} (Espírito Santo, Brasil):\nTítulo: {titulo}\nLinha fina: {linha_fina}\n\n"
            f"Fotos disponíveis (descrição, contexto e local):\n{lista}\n\n{criterio}\n"
            'Responda só JSON, sem texto antes: {"indice": número ou null, "motivo": "frase curta"}'
        )
        resp = self._criar(model=self.cfg["ia"]["modelo_resumo"], max_tokens=300,
                                            messages=[{"role": "user", "content": prompt}])
        texto = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        m = re.search(r"\{.*\}", texto, re.S)
        try:
            dados = json.loads(m.group(0)) if m else {}
        except json.JSONDecodeError:
            dados = {}
        i = dados.get("indice")
        motivo = str(dados.get("motivo") or "")
        if re.match(r"\s*(nenhum|não há|nao ha|sem foto)", motivo, re.I):
            i = None  # a própria IA disse que nenhuma serve
        log.info("Escolha de foto para '%s' (%d opções): %s — %s", titulo[:50], len(candidatas), i, dados.get("motivo", texto[:120]))
        return i if isinstance(i, int) and 0 <= i < len(candidatas) else None

    # ------------------------------------------------------------- modos
    def buscar_paginas(self, titulo: str, linha_fina: str, dominios: list[str]) -> list[str]:
        """Busca na web, só nos sites autorizados, notícias do mesmo assunto (que costumam ter foto)."""
        if self.simular or not dominios:
            return []
        prompt = (
            f"Matéria: {titulo}\n{linha_fina}\n\n"
            "Procure notícias publicadas nesses sites sobre o MESMO assunto ou tema (podem ser de outras datas; "
            "ex.: para uma matéria sobre regras dos blocos de carnaval de Vitória, procure notícias sobre blocos de "
            "carnaval em Vitória). Faça no máximo 2 buscas curtas em português e liste os endereços encontrados."
        )
        resp = self._criar(
            model=self.cfg["ia"]["modelo_resumo"], max_tokens=600,
            tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 2, "allowed_domains": dominios}],
            messages=[{"role": "user", "content": prompt}],
        )
        urls = []
        for bloco in resp.content:
            for r in (getattr(bloco, "content", None) or []) if getattr(bloco, "type", "") == "web_search_tool_result" else []:
                u = getattr(r, "url", None)
                if u and u not in urls:
                    urls.append(u)
        return urls[:8]

    def resumir(self, item: dict) -> dict | None:
        """Modo 'resumo': nota curta própria, com crédito e link para o original."""
        if self.simular:
            return _simulado(item, 2)
        if self.oculto:
            prompt = (
                f"Título original: {item['titulo']}\nMaterial:\n{(item['texto'] or item['resumo_feed'])[:9000]}\n\n"
                "Escreva uma matéria jornalística completa sobre esse fato: lide com o essencial (o quê, quem, quando, onde), "
                "depois contexto e desdobramentos, em ordem de importância. Se o material for só um resumo curto, "
                "escreva uma nota curta e não preencha lacunas com suposições.\n"
                + FORMATO.format(paragrafos="de 2 a 6 parágrafos, conforme a quantidade de informação disponível")
                + self._instrucao_editoria(item["editoria"])
            )
            return self._chamar(self.cfg["ia"]["modelo_resumo"], prompt, 1800)
        prompt = (
            f"Fonte: {item['fonte']}\nTítulo original: {item['titulo']}\n"
            f"Trecho publicado no feed:\n{item['resumo_feed'] or item['texto'][:1500]}\n\n"
            "Escreva uma nota curta que informe o essencial e convide o leitor a ler a matéria completa na fonte.\n"
            + FORMATO.format(paragrafos="2 parágrafos curtos (no máximo 90 palavras no total)")
            + self._instrucao_editoria(item["editoria"])
        )
        return self._chamar(self.cfg["ia"]["modelo_resumo"], prompt, 700)

    def reescrever_oficial(self, item: dict) -> dict | None:
        """Modo 'oficial': matéria completa a partir de fonte pública que permite reprodução com crédito."""
        if self.simular:
            return _simulado(item, 4)
        prompt = (
            ("" if self.oculto else f"Fonte pública (reprodução permitida com crédito): {item['fonte']}\n") +
            f"Título original: {item['titulo']}\nTexto original:\n{item['texto'][:9000]}\n\n"
            "Reescreva como uma matéria completa e bem organizada: o fato principal no primeiro parágrafo, "
            "depois contexto e detalhes, em ordem de importância.\n"
            + FORMATO.format(paragrafos="de 4 a 7 parágrafos")
            + self._instrucao_editoria(item["editoria"])
        )
        return self._chamar(self.cfg["ia"]["modelo_resumo"], prompt, 1800)

    def escolher_pauta(self, editoria: str, itens: list[dict]) -> dict | None:
        """Escolhe, entre as manchetes recentes, um assunto coberto por várias fontes."""
        if self.simular:
            fontes = {}
            for i, it in enumerate(itens):
                fontes.setdefault(it["fonte"], i)
            idx = list(fontes.values())[:3]
            return {"indices": idx, "angulo": "Entenda o que está em jogo"} if len(idx) >= 2 else None
        lista = "\n".join(f"[{i}] ({it['fonte']}) {it['titulo']}" for i, it in enumerate(itens))
        prompt = (
            f"Manchetes recentes da editoria '{editoria}':\n{lista}\n\n"
            "Escolha UM assunto importante que apareça em pelo menos 2 fontes diferentes e que renda um "
            "explicador útil para o leitor (contexto, o que muda, próximos passos). Responda: "
            '{"indices": [números das manchetes sobre esse assunto], "angulo": "a pergunta que o explicador responde"} '
            'ou {"pular": true} se não houver assunto assim.'
        )
        resp = self._criar(
            model=self.cfg["ia"]["modelo_resumo"], max_tokens=300,
            messages=[{"role": "user", "content": prompt}],
        )
        texto = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        m = re.search(r"\{.*\}", texto, re.S)
        try:
            dados = json.loads(m.group(0)) if m else None
        except json.JSONDecodeError:
            return None
        if not dados or dados.get("pular"):
            return None
        idx = [i for i in dados.get("indices", []) if isinstance(i, int) and 0 <= i < len(itens)]
        if len({itens[i]["fonte"] for i in idx}) < 2:
            return None
        return {"indices": idx, "angulo": dados.get("angulo", "")}

    def escrever_original(self, itens: list[dict], angulo: str, editoria: str = "") -> dict | None:
        """Modo 'original': explicador próprio que cruza o que várias fontes publicaram."""
        if self.simular:
            base = dict(itens[0])
            base["titulo"] = f"{angulo}: {itens[0]['titulo']}"
            return _simulado(base, 5)
        material = "\n\n".join(
            f"--- Fonte {n + 1}: {it['fonte']} ---\nTítulo: {it['titulo']}\n{(it['texto'] or it['resumo_feed'])[:3000]}"
            for n, it in enumerate(itens)
        )
        prompt = (
            f"Material de {len(itens)} veículos sobre o mesmo assunto:\n{material}\n\n"
            f"Escreva um explicador original que responda: {angulo}\n"
            + ("Organize o que se sabe, o contexto e o que ainda está em aberto. Quando as versões divergirem, "
               "diga que há versões diferentes sobre o ponto, sem citar os veículos.\n" if self.oculto else
               "Organize o que se sabe, o contexto e o que ainda está em aberto. Aponte quando as fontes "
               "divergem. Cite cada informação pelo nome do veículo.\n")
            + FORMATO.format(paragrafos="de 5 a 8 parágrafos")
            + self._instrucao_editoria(editoria)
        )
        return self._chamar(self.cfg["ia"]["modelo_original"], prompt, 2500)


def _escolha_simulada(candidatas):
    return 0 if candidatas else None


def _simulado(item: dict, n: int) -> dict:
    """Texto de teste usado quando não há chave de API (não é publicado como IA real)."""
    base = item.get("resumo_feed") or item.get("texto") or item["titulo"]
    frases = [f.strip() for f in re.split(r"(?<=[.!?])\s+", base) if f.strip()] or [base]
    corpo = [" ".join(frases[i::n]) for i in range(n)]
    corpo = [p for p in corpo if p] or [base]
    return {
        "titulo": item["titulo"][:110],
        "linha_fina": f"[Modo simulado] Texto de teste baseado em {item['fonte']}.",
        "corpo": corpo,
        "tags": [],
        "_simulado": True,
    }
