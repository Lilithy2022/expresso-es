# Matérias da demonstração de 08/12/2026, escritas a partir dos feeds de A Gazeta e Tribuna Online.
import json, sys
from email.utils import parsedate_to_datetime
sys.path.insert(0, ".")
from pulso.util import slugify, hash_curto
G, T = "A Gazeta", "Tribuna Online"
def f(nome, titulo, url): return {"nome": nome, "titulo": titulo, "url": url}
A = []
def add(ed, modo, quando, titulo, fina, corpo, fontes):
    k = "|".join(x["url"] for x in fontes) + modo
    A.append({"id": hash_curto(k), "slug": f"{slugify(titulo,70)}-{hash_curto(k)[:6]}", "editoria": ed, "modo": modo,
              "titulo": titulo, "linha_fina": fina, "corpo": corpo, "tags": [], "fontes": fontes, "imagem": None,
              "publicado_em": parsedate_to_datetime(quando).isoformat(timespec="seconds")})

add("grande-vitoria", "original", "Tue, 08 Dec 2026 14:25:00 GMT",
    "Greve no Transcol chega ao 2º dia: o que se sabe até agora",
    "Ônibus seguem parados na Grande Vitória enquanto Justiça, governo, empresas e rodoviários disputam os termos do acordo.",
    ["A paralisação dos rodoviários do Sistema Transcol, iniciada na segunda-feira (7), entrou no segundo dia nesta terça-feira (8) sem previsão de normalização. Passageiros da Grande Vitória enfrentaram longas esperas nos pontos, enquanto boa parte dos ônibus permaneceu nas garagens.",
     "Uma decisão judicial determina que 70% da frota circule nos horários de pico, mas a ordem não vinha sendo cumprida na prática. O Tribunal Regional do Trabalho (TRT) autorizou a contratação emergencial de motoristas para garantir o serviço. O relator do caso defendeu a manutenção do transporte, considerado essencial, mas descartou o uso de força física para obrigar os rodoviários a voltar ao trabalho.",
     "O governo do estado cobrou a circulação de 70% da frota e afirmou que reúne provas de coação contra motoristas. O sindicato da categoria diz que a resistência dos trabalhadores se deve às mudanças propostas nos benefícios.",
     "No centro do impasse está a jornada. O GVBus, sindicato que reúne as empresas do sistema, propõe distribuir as 42 horas semanais em cinco dias de 8 horas e 24 minutos.",
     "A greve também afetou o trânsito. Em Vila Velha, ao menos cinco ônibus ficaram parados nos dois sentidos da Avenida Carlos Lindenberg, o que provocou lentidão e terminou em briga com um motociclista.",
     "Para quem faltou ao trabalho por falta de transporte, advogados trabalhistas explicam que o desconto do dia depende de cada situação."],
    [f(G, "Imagens mostram ônibus parados nas garagens no 2º dia de greve no Transcol", "https://www.agazeta.com.br/agora/imagens-mostram-onibus-parados-nas-garagens-no-2-dia-de-greve-no-transcol-1226"),
     f(G, "Greve no Transcol: TRT autoriza contratação emergencial para garantir circulação de ônibus", "https://www.agazeta.com.br/es/cotidiano/greve-no-transcol-trt-autoriza-contratacao-emergencial-para-garantir-circulacao-de-onibus-1226"),
     f(G, "Secretário cobra circulação de 70% da frota e sindicato diz que motoristas resistem", "https://www.agazeta.com.br/es/cotidiano/secretario-cobra-circulacao-de-70-da-frota-e-sindicato-diz-que-motoristas-resistem-1226"),
     f(G, "2º dia de greve no Transcol repete cenário de ônibus parados na Grande Vitória", "https://www.agazeta.com.br/es/cotidiano/greve-dos-rodoviarios-segundo-dia-tem-terminais-vazios-e-onibus-fora-de-circulacao-1226"),
     f(T, "Mudança na carga horária de trabalhadores causa impasse nas negociações entre empresas e rodoviários", "https://tribunaonline.com.br/cotidiano/mudanca-na-carga-horaria-de-trabalhadores-causa-impasse-nas-negociacoes-entre-empresas-e-rodoviarios/"),
     f(T, "Greve dos rodoviários: ônibus parados causam lentidão no trânsito e briga na Lindenberg, em Vila Velha", "https://tribunaonline.com.br/cotidiano/greve-dos-rodoviarios-onibus-parados-causam-lentidao-no-transito-e-briga-na-lindenberg-em-vila-velha/"),
     f(T, "Greve dos rodoviários: dia de quem faltou pode ser cortado?", "https://tribunaonline.com.br/cotidiano/greve-dos-rodoviarios-falta-trabalho/")])

add("grande-vitoria", "resumo", "Tue, 08 Dec 2026 14:21:44 GMT",
    "Vila Velha proíbe tendas nas praias e limita horário de quiosques no réveillon",
    "Portaria vale para a faixa de areia e o calçadão no dia 31 de dezembro.",
    ["A Prefeitura de Vila Velha publicou uma portaria que proíbe a montagem de estruturas, como tendas, na faixa de areia e no calçadão em 31 de dezembro. A medida também limita o horário de funcionamento dos quiosques durante a virada do ano.",
     "As regras valem para a noite da virada do ano nas praias do município."],
    [f(G, "Vila Velha barra tendas nas praias e limita horário de quiosques no réveillon", "https://www.agazeta.com.br/es/cotidiano/vila-velha-barra-tendas-nas-praias-e-limita-horario-de-quiosques-no-reveillon-1226")])

add("politica-es", "resumo", "Tue, 08 Dec 2026 11:18:27 GMT",
    "Governo do ES diz reunir provas de coação contra motoristas do Transcol",
    "Secretário cobra 70% da frota nas ruas; sindicato afirma que categoria resiste a mudanças em benefícios.",
    ["O governo do Espírito Santo cobrou que 70% da frota do Transcol volte a circular e informou que está reunindo provas de que motoristas estariam sendo coagidos a não trabalhar durante a greve.",
     "Do outro lado, o sindicato dos rodoviários afirma que a resistência da categoria se deve às mudanças propostas nos benefícios dos trabalhadores."],
    [f(G, "Secretário cobra circulação de 70% da frota e sindicato diz que motoristas resistem", "https://www.agazeta.com.br/es/cotidiano/secretario-cobra-circulacao-de-70-da-frota-e-sindicato-diz-que-motoristas-resistem-1226")])

add("grande-vitoria", "resumo", "Tue, 08 Dec 2026 13:40:00 GMT",
    "Acidente em Vitória congestiona a Segunda Ponte e afeta o trânsito em Vila Velha",
    "Lentidão se estendeu aos acessos entre as duas cidades.",
    ["Um acidente em Vitória provocou congestionamento na Segunda Ponte nesta terça-feira (8), com reflexos no trânsito de Vila Velha.",
     "O trânsito na região já estava mais lento por causa da greve dos rodoviários na Grande Vitória."],
    [f(G, "Acidente em Vitória congestiona a Segunda Ponte e tem reflexos em Vila Velha", "https://www.agazeta.com.br/agora/acidente-em-vitoria-congestiona-a-segunda-ponte-e-tem-reflexos-em-vila-velha-1226")])

add("interior", "resumo", "Tue, 08 Dec 2026 11:50:28 GMT",
    "Megaoperação busca prender 16 suspeitos em 10 cidades do ES e uma do RJ",
    "Oito pessoas já haviam sido detidas na manhã desta terça.",
    ["Uma operação policial cumpre 23 ordens judiciais, sendo 16 mandados de prisão, em dez cidades do Espírito Santo e uma do Rio de Janeiro. Até a manhã desta terça-feira (8), oito pessoas haviam sido detidas.",
     "A ação envolve diferentes forças de segurança do estado."],
    [f(G, "Megaoperação mira prender 16 criminosos em 10 cidades do ES e uma do RJ", "https://www.agazeta.com.br/es/policia/megaoperacao-mira-prender-16-criminosos-em-10-cidades-do-es-e-uma-do-rj-1226")])

add("interior", "resumo", "Tue, 08 Dec 2026 13:48:02 GMT",
    "Festival leva capoeira, jongo e forró de graça a Itaúnas nos dias 11 e 12",
    "Mestres do Espírito Santo e da Bahia participam da programação no Norte do estado.",
    ["A vila de Itaúnas, em Conceição da Barra, recebe nos dias 11 e 12 de dezembro um festival gratuito de capoeira, jongo e forró.",
     "O evento reúne mestres do Espírito Santo e da Bahia, com vivências abertas ao público."],
    [f(G, "Capoeira, jongo e forró: festival movimenta Itaúnas com programação gratuita", "https://www.agazeta.com.br/hz/cultura/capoeira-jongo-e-forro-festival-movimenta-itaunas-com-programacao-gratuita-1226")])

add("grande-vitoria", "resumo", "Tue, 08 Dec 2026 13:45:43 GMT",
    "Festa de Nossa Senhora da Conceição encerra programação na Serra com missa e shows",
    "Último dia da celebração à padroeira do município tem apresentações de GBA Worship e Messias.",
    ["A festa em homenagem a Nossa Senhora da Conceição, padroeira da Serra, chega ao último dia nesta terça-feira (8), data dedicada à santa.",
     "A programação inclui missa e shows de GBA Worship e Messias."],
    [f(T, "Festa com missa e shows agitam a terça-feira na Serra", "https://tribunaonline.com.br/entretenimento/agendacultural/festa-de-nossa-senhora-da-conceicao/")])

add("grande-vitoria", "resumo", "Tue, 08 Dec 2026 12:38:18 GMT",
    "Réveillon 2027 no ES: festas gratuitas, shows e eventos pagos pelo litoral",
    "Programação inclui queima de fogos, festas em beach clubs e pacotes de hotéis nas cidades costeiras.",
    ["As cidades do litoral capixaba já divulgaram a programação para a virada de 2026 para 2027, com shows gratuitos e queima de fogos.",
     "Para quem prefere eventos pagos, há festas em beach clubs e pacotes de hospedagem em hotéis da costa."],
    [f(G, "Réveillon 2027 no Espírito Santo: veja festas gratuitas, shows e eventos pagos", "https://www.agazeta.com.br/hz/cultura/reveillon-2027-no-espirito-santo-veja-festas-gratuitas-shows-e-eventos-pagos-1226")])

add("economia-es", "resumo", "Tue, 08 Dec 2026 12:34:00 GMT",
    "Com R$ 145 bilhões em investimentos previstos, ES desenha nova economia para a próxima década",
    "Projetos de infraestrutura, transição energética e indústria buscam diversificar a economia até 2030.",
    ["O Espírito Santo tem R$ 145 bilhões em investimentos previstos para os próximos anos. Os projetos se concentram em infraestrutura, transição energética e indústria, com o objetivo de diversificar a economia estadual até 2030.",
     "A combinação de capital privado e recursos públicos tem conectado os novos empreendimentos à cadeia de fornecedores locais, do Norte ao Sul do estado."],
    [f(G, "Com investimentos de R$ 145 bilhões, ES desenha nova economia para a próxima década", "https://www.agazeta.com.br/anuario/com-investimentos-de-r-145-bilhoes-es-desenha-nova-economia-para-a-proxima-decada-1226"),
     f(G, "Recursos públicos e privados formam novas bases para o crescimento de Norte a Sul do ES", "https://www.agazeta.com.br/anuario/recursos-publicos-e-privados-formam-novas-bases-para-o-crescimento-de-norte-a-sul-do-es-1226")])

add("economia-es", "resumo", "Tue, 08 Dec 2026 12:57:00 GMT",
    "Cidades capixabas revisam planos diretores para acompanhar crescimento acelerado",
    "Municípios antecipam a revisão das regras urbanas enquanto bilhões em investimentos chegam ao estado.",
    ["Prefeituras do Espírito Santo estão reescrevendo seus planos diretores, as leis que orientam o crescimento das cidades, com a intenção de crescer de forma integrada.",
     "A revisão foi antecipada por causa do ritmo acelerado da economia: os investimentos se concentram principalmente no litoral, e municípios de fora dessa faixa buscam se preparar para receber parte do desenvolvimento."],
    [f(G, "Cidades do ES reescrevem os planos diretores com a intenção de crescer juntas", "https://www.agazeta.com.br/anuario/cidades-do-es-reescrevem-os-planos-diretores-com-a-intencao-de-crescer-juntas-1226"),
     f(G, "Pacote de mudanças no ES leva à revisão antecipada de planos diretores municipais", "https://www.agazeta.com.br/anuario/pacote-de-mudancas-no-es-leva-a-revisao-antecipada-de-planos-diretores-municipais-1226")])

add("economia-es", "resumo", "Tue, 08 Dec 2026 13:12:31 GMT",
    "ES tem 27 concursos e seleções abertos, com salários acima de R$ 17 mil",
    "Há vagas para professor, médico, auxiliar de consultório dentário e cargos técnicos.",
    ["O Espírito Santo tem 27 concursos públicos e processos seletivos com inscrições abertas. Os maiores salários passam de R$ 17 mil.",
     "As oportunidades incluem cargos como professor, médico, auxiliar de consultório dentário e técnico."],
    [f(G, "ES tem 27 concursos e seleções abertos com salários que passam de R$ 17 mil", "https://www.agazeta.com.br/concursos/es-tem-27-concursos-e-selecoes-abertos-com-salarios-que-passam-de-r-17-mil-1226")])

# Brasil e mundo
add("brasil", "resumo", "Tue, 08 Dec 2026 14:08:00 GMT",
    "Bolsa Família de dezembro será pago para todos no dia 10, sem seguir o final do NIS",
    "Pagamento unificado é uma medida preventiva contra os efeitos do El Niño.",
    ["Em dezembro, os beneficiários do Bolsa Família não precisarão esperar o calendário pelo final do NIS: o pagamento será feito para todas as famílias no dia 10.",
     "A data única foi adotada como medida preventiva diante dos efeitos do fenômeno El Niño."],
    [f(T, "Beneficiários do Bolsa Família não precisarão esperar o final do NIS para receber em dezembro", "https://tribunaonline.com.br/variedades/beneficiarios-do-bolsa-familia-nao-precisarao-esperar-o-final-do-nis-para-receber-em-dezembro/")])

add("brasil", "resumo", "Tue, 08 Dec 2026 12:33:26 GMT",
    "USP abre inscrições para seleção com nota do Enem; são 1.500 vagas",
    "Vagas são divididas entre ampla concorrência e cotas.",
    ["A Universidade de São Paulo (USP) abriu as inscrições para o processo seletivo que usa a nota do Enem.",
     "São 1.500 vagas, divididas entre ampla concorrência e ações afirmativas."],
    [f(T, "USP abre inscrições para seleção com nota do Enem; veja vagas", "https://tribunaonline.com.br/cotidiano/educacao/usp-abre-inscricoes-para-selecao-com-nota-do-enem-veja-vagas/")])

add("economia", "resumo", "Tue, 08 Dec 2026 12:24:01 GMT",
    "Pix bate recorde e passa de 330 milhões de transações em um dia",
    "Marca anterior havia sido registrada no início de novembro.",
    ["O Pix bateu um novo recorde e superou 330 milhões de transações em um único dia.",
     "O recorde anterior havia sido registrado no início de novembro."],
    [f(T, "Pix bate recorde e supera 330 milhões de transações em um dia", "https://tribunaonline.com.br/economia/pix-bate-recorde-e-supera-330-milhoes-de-transacoes-em-um-dia/")])

add("mundo", "resumo", "Tue, 08 Dec 2026 12:43:32 GMT",
    "Reino Unido vai proibir redes sociais para menores de 16 anos a partir de maio",
    "Governo britânico prepara outras medidas, como limites ao uso noturno.",
    ["O governo do Reino Unido anunciou que vai proibir o uso de redes sociais por menores de 16 anos a partir de maio.",
     "Outras medidas devem ser apresentadas nos próximos meses, incluindo limites ao uso durante a noite e às transmissões ao vivo feitas por crianças."],
    [f(T, "Reino Unido anuncia proibição de redes sociais para menores de 16 anos a partir de maio", "https://tribunaonline.com.br/internacional/reino-unido-anuncia-proibicao-de-redes-sociais-para-menores-de-16-anos-a-partir-de-maio/")])

add("mundo", "resumo", "Tue, 08 Dec 2026 10:14:44 GMT",
    "Condenada por matar o ex-marido foge de prisão na Bélgica trocando de roupa com a filha",
    "Mulher cumpria pena de 30 anos em presídio da região de Bruxelas.",
    ["Uma mulher que cumpria pena de 30 anos pelo assassinato do ex-marido fugiu de uma prisão na região de Bruxelas, na Bélgica.",
     "Ela conseguiu escapar depois de trocar de roupa com a filha adolescente."],
    [f(G, "A assassina que fugiu da prisão na Bélgica após trocar de roupa com a filha adolescente", "https://www.agazeta.com.br/mundo/a-assassina-que-fugiu-da-prisao-na-belgica-apos-trocar-de-roupa-com-a-filha-adolescente-1226")])

add("ciencia-saude", "resumo", "Tue, 08 Dec 2026 13:58:52 GMT",
    "Nasa divulga as primeiras imagens do Universo feitas pelo telescópio Nancy Grace Roman",
    "Novo telescópio espacial da agência americana começou a enviar registros.",
    ["A Nasa divulgou as primeiras imagens do Universo captadas pelo telescópio espacial Nancy Grace Roman, seu novo observatório de grande potência.",
     "O telescópio é uma das principais apostas da Nasa para os próximos anos de observação do espaço."],
    [f(G, "'Emocionante': Nasa divulga primeiras imagens do Universo captadas por novo telescópio espacial", "https://www.agazeta.com.br/mundo/emocionante-nasa-divulga-primeiras-imagens-do-universo-captadas-por-novo-telescopio-espacial-1226")])

add("tecnologia", "resumo", "Tue, 08 Dec 2026 09:34:38 GMT",
    "Data centers de IA no espaço: plano da SpaceX com até 1 milhão de satélites gera críticas",
    "Projeto aprovado nos EUA divide especialistas sobre impacto ambiental e riscos.",
    ["Os Estados Unidos aprovaram o plano da SpaceX de lançar até 1 milhão de satélites para abrigar data centers de inteligência artificial em órbita.",
     "A ideia divide opiniões: o plano é defendido como uma opção melhor para o planeta, mas especialistas criticam os riscos do experimento."],
    [f(G, "Data centers de inteligência artificial no espaço: melhor para o planeta ou um experimento arriscado?", "https://www.agazeta.com.br/mundo/data-centers-de-inteligencia-artificial-no-espaco-melhor-para-o-planeta-ou-um-experimento-arriscado-1226")])

A.sort(key=lambda a: a["publicado_em"], reverse=True)
json.dump(A, open("data/demo.json", "w"), ensure_ascii=False, indent=1)
print(len(A))
