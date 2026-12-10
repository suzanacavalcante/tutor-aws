"""Descrições em português das 11 tools MCP (ADR-0001, RF-14, RF-31, RF-32, issue #27).

As descrições fazem parte do contrato de segurança do Tutor AWS: orientam o LLM a nunca
inventar questões, gabaritos ou notas e a tratar a nota do simulado completo como estimativa.
"""

from app.domain.validators import TOPIC_TO_DOMAIN

CREATE_USER_DESCRIPTION = (
    "Cadastra um novo aluno no Tutor AWS com nome (1 a 50 caracteres), nível "
    "('iniciante' ou 'intermediario') e data opcional da prova no formato YYYY-MM-DD. "
    "Devolve o perfil criado com o `id` gerado pela Study API."
)

UPDATE_USER_DESCRIPTION = (
    "Atualiza o perfil de um aluno existente (`user_id` obrigatório): nome, nível "
    "('iniciante' ou 'intermediario') e/ou data da prova (YYYY-MM-DD, ou `clear_exam_date=True` "
    "para remover a data). Usa as mesmas regras de validação do cadastro."
)

GET_USER_PROFILE_DESCRIPTION = (
    "Consulta o perfil cadastrado de um aluno (`user_id` obrigatório): nome, nível e data da prova."
)

LIST_TOPICS_DESCRIPTION = (
    "Lista a estrutura fechada oficial do exame CLF-C02 (4 domínios com pesos e 19 tópicos) "
    "junto com a contagem de questões ativas disponíveis no banco para cada domínio e tópico."
)

NEXT_QUESTIONS_DESCRIPTION = (
    "Use SEMPRE esta tool para aplicar questões; NUNCA invente questões nem alternativas. "
    "Seleciona de 1 a 10 questões ativas (`n` entre 1 e 10) para o aluno (`user_id` obrigatório), "
    "com filtro opcional por `domain` e/ou `topic` do CLF-C02, priorizando revisões vencidas e "
    "questões inéditas. A saída nunca contém gabarito nem explicação."
)


def _topic_ids_by_domain() -> str:
    domains: dict[str, list[str]] = {}
    for topic, domain in TOPIC_TO_DOMAIN.items():
        domains.setdefault(domain, []).append(topic)
    return "; ".join(f"{domain}: {', '.join(topics)}" for domain, topics in domains.items())


#: Sem a lista fechada o modelo inventa o tópico (ex.: "IAM") e a Study API não é acionada.
TOPIC_PARAM_DESCRIPTION = (
    "Filtro opcional de tópico. Use EXATAMENTE um destes ids (outro valor é recusado), por "
    f"domínio: {_topic_ids_by_domain()}. IAM, usuários e permissões: access_management. "
    "Sem um id que sirva, omita o filtro."
)

SUBMIT_ANSWER_DESCRIPTION = (
    "Use SEMPRE para corrigir; NUNCA diga se a resposta está certa sem chamar esta tool. "
    "Registra e corrige a resposta do aluno (`user_id`, `question_id` e `selected` com letras) "
    "na Study API, devolvendo se acertou, o gabarito oficial, a explicação, o `why_wrong` de cada "
    "alternativa errada, o `source_ref` oficial da AWS e o próximo agendamento Leitner."
)

START_MOCK_EXAM_DESCRIPTION = (
    "Inicia um simulado para o aluno (`user_id` obrigatório). Em `kind='full'` (completo), "
    "sorteia 65 questões (50 pontuadas + 15 não pontuadas) com prazo de 90 minutos e nota final "
    "como ESTIMATIVA linear (100 a 1000, não substitui a pontuação oficial da AWS). Em "
    "`kind='domain'` (simulado de domínio, exige `domain`), gera um treino focado com percentual "
    "e faixa (sem nota estimada). Se o simulado completo retornar erro 409 (`bank_too_small` ou "
    "`domain_short`), explique ao aluno o motivo (`reason` e `shortages`) e ofereça alternativa "
    "(simulado de domínio de um domínio com questões ou estudo avulso); NUNCA invente nem complete "
    "questões por conta própria."
)

SUBMIT_MOCK_EXAM_DESCRIPTION = (
    "Submete e corrige um simulado em andamento (`user_id`, `mock_exam_id`, dicionário `answers` "
    "e `finish_mode` 'manual' ou 'automatic'). No simulado completo, devolve a nota como "
    "ESTIMATIVA linear de 100 a 1000 sobre as 50 questões pontuadas (não substitui o exame oficial "
    "da AWS) e, quando houver questões repetidas (`repeated_scored_count` e `repeated_warning`), "
    "repita o número e o aviso exatamente como recebidos. No simulado de domínio, devolve apenas "
    "percentual de acerto e faixa (sem nota estimada)."
)

GET_REVIEW_QUEUE_DESCRIPTION = (
    "Consulta a fila de revisão espaçada (Leitner) vencida do aluno (`user_id` obrigatório), "
    "mostrando quantas questões estão vencidas e quais domínios/tópicos precisam de revisão."
)

GET_PROGRESS_DESCRIPTION = (
    "Consulta o painel de progresso do aluno (`user_id` obrigatório): total respondido, "
    "acerto geral, desempenho por domínio e tópico, pontos fracos, prontidão, prévia de revisões "
    "vencidas, simulado ativo e histórico de simulados (incluindo contagem de repetidas e avisos)."
)

REPORT_QUESTION_DESCRIPTION = (
    "Registra um reporte do aluno sobre uma questão (`user_id`, `question_id` e `category` "
    "fechada: 'wrong_key', 'ambiguous', 'outdated_source' ou 'other', sem texto livre) para "
    "revisão humana posterior. Use quando o aluno relatar suspeita de erro; NUNCA afirme que "
    "o gabarito oficial está errado e NUNCA apresente outro gabarito — apenas confirme o "
    "registro do reporte."
)
