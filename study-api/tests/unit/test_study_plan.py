"""Regra do cronograma de estudo (issue #133): função pura, sem I/O nem relógio."""

import pytest

from app.domain.exam_spec import TOPICS, TOPICS_BY_ID
from app.domain.study_plan import (
    MAX_WEEKS,
    NOTICE_FAR,
    NOTICE_SHORT,
    TOPICS_PER_DAY,
    TOPICS_PER_WEEK_NO_DATE,
    TopicSnapshot,
    build_study_plan,
)


def snaps(overrides: dict[str, tuple[int, int]] | None = None) -> list[TopicSnapshot]:
    """Um snapshot por tópico do exame; `overrides` = {topic: (answered, correct)}."""
    overrides = overrides or {}
    out = []
    for t in TOPICS:
        answered, correct = overrides.get(t.id, (0, 0))
        out.append(TopicSnapshot(topic=t.id, answered=answered, correct=correct))
    return out


def plan(overrides=None, *, days=None, passed=False, weak_topics=(), weak_domains=(), due=()):
    return build_study_plan(
        snaps(overrides),
        days_to_exam=days,
        exam_date_passed=passed,
        weak_topic_ids=frozenset(weak_topics),
        weak_domain_ids=frozenset(weak_domains),
        due_topic_ids=frozenset(due),
    )


def scheduled(p):
    return [item.topic for period in p.periods for item in period.items]


def status(p, topic):
    all_items = [i for per in p.periods for i in per.items] + list(p.covered) + list(p.unscheduled)
    return next(i for i in all_items if i.topic == topic).status


def test_aluno_novo_tudo_a_estudar_por_peso_do_dominio():
    p = plan(days=70)
    assert p.mode == "semanal"
    assert p.summary.to_study == len(TOPICS) and p.summary.seen == 0 and p.summary.to_review == 0
    first = scheduled(p)[0]
    # o maior peso (Tecnologia e Serviços, 34%) abre o plano; dentro do domínio, ordem do guia
    assert TOPICS_BY_ID[first].domain_id == "cloud_technology_services"
    assert first == "deploy_operate_methods"
    assert sorted(scheduled(p)) == sorted(t.id for t in TOPICS)  # todos aparecem, uma vez


def test_estados_visto_revisar_a_estudar():
    p = plan(
        {
            "cloud_benefits": (10, 9),  # 90% -> visto
            "cloud_economics": (10, 4),  # 40% -> revisar
            "cloud_migration": (2, 2),  # poucas respostas -> a estudar (pouca prática)
        },
        days=30,
    )
    assert status(p, "cloud_benefits") == "visto"
    assert status(p, "cloud_economics") == "revisar"
    assert status(p, "cloud_migration") == "a_estudar"
    assert status(p, "storage_services") == "a_estudar"
    reasons = {i.topic: i.reason for per in p.periods for i in per.items}
    assert reasons["cloud_economics"] == "acuracia_baixa"
    assert reasons["cloud_migration"] == "pouca_pratica"
    assert reasons["storage_services"] == "novo"
    assert [i.topic for i in p.covered] == ["cloud_benefits"]
    assert p.covered[0].reason == "dominado"


def test_limiar_de_70_por_cento_e_minimo_de_3_respostas():
    p = plan(
        {
            "cloud_benefits": (10, 7),
            "cloud_economics": (10, 6),
            "cloud_migration": (3, 3),
            "cloud_design_principles": (2, 0),
        },
        days=30,
    )
    assert status(p, "cloud_benefits") == "visto"  # exatamente 70% passa
    assert status(p, "cloud_economics") == "revisar"  # 60%
    assert status(p, "cloud_migration") == "visto"  # 3 respostas bastam
    assert status(p, "cloud_design_principles") == "a_estudar"  # 2 respostas: sem evidência


def test_revisao_vencida_torna_topico_dominado_em_revisar():
    p = plan({"cloud_benefits": (10, 10)}, days=30, due=["cloud_benefits"])
    assert status(p, "cloud_benefits") == "revisar"
    item = next(i for per in p.periods for i in per.items if i.topic == "cloud_benefits")
    assert item.reason == "revisao_vencida"


def test_revisao_vencida_sem_respostas_suficientes_continua_a_estudar():
    p = plan({"cloud_benefits": (1, 1)}, days=30, due=["cloud_benefits"])
    assert status(p, "cloud_benefits") == "a_estudar"


def test_prioridade_fracos_antes_de_revisoes_e_de_novos():
    p = plan(
        {
            "storage_services": (10, 5),  # 50%, fraco
            "cloud_economics": (10, 6),  # 60%, fraco, mas não na lista de pontos fracos
            "cloud_benefits": (10, 10),  # dominado, mas com revisão vencida
        },
        days=70,
        weak_topics=["storage_services"],
        due=["cloud_benefits"],
    )
    order = scheduled(p)
    assert order[:3] == ["storage_services", "cloud_economics", "cloud_benefits"]
    assert status(p, "network_services") == "a_estudar"


def test_dominio_fraco_puxa_seus_topicos_para_cima():
    p = plan({"access_management": (4, 1)}, days=70, weak_domains=["security_compliance"])
    order = scheduled(p)
    assert order[0] == "access_management"
    # entre os novos, o domínio fraco vem antes do de maior peso
    new_order = [t for t in order if t != "access_management"]
    assert TOPICS_BY_ID[new_order[0]].domain_id == "security_compliance"


def test_mesma_entrada_mesmo_plano():
    a = plan(
        {"cloud_economics": (10, 4), "storage_services": (5, 5)}, days=45, due=["storage_services"]
    )
    b = plan(
        {"storage_services": (5, 5), "cloud_economics": (10, 4)}, days=45, due=["storage_services"]
    )
    assert a == b


def test_ordem_dos_snapshots_nao_importa():
    inputs = snaps({"cloud_economics": (10, 4)})
    a = build_study_plan(
        inputs,
        days_to_exam=20,
        exam_date_passed=False,
        weak_topic_ids=frozenset(),
        weak_domain_ids=frozenset(),
        due_topic_ids=frozenset(),
    )
    b = build_study_plan(
        list(reversed(inputs)),
        days_to_exam=20,
        exam_date_passed=False,
        weak_topic_ids=frozenset(),
        weak_domain_ids=frozenset(),
        due_topic_ids=frozenset(),
    )
    assert a == b


@pytest.mark.parametrize(
    ("days", "weeks"),
    [(8, 2), (14, 2), (15, 3), (56, 8), (57, MAX_WEEKS), (400, MAX_WEEKS)],
)
def test_semanas_ate_a_prova_com_teto(days, weeks):
    p = plan(days=days)
    assert p.mode == "semanal"
    assert len(p.periods) <= weeks
    assert all(period.kind == "semana" for period in p.periods)
    assert [period.index for period in p.periods] == list(range(1, len(p.periods) + 1))
    assert p.unscheduled == ()
    assert p.horizon_weeks == weeks


def test_topicos_distribuidos_de_forma_pareja_nas_semanas():
    p = plan(days=28)  # 4 semanas, 19 tópicos
    sizes = [len(period.items) for period in p.periods]
    assert sizes == [5, 5, 5, 4]


def test_poucos_dias_prioriza_fracos_e_deixa_o_resto_fora_do_prazo():
    p = plan({"storage_services": (10, 3)}, days=3, weak_topics=["storage_services"])
    assert p.mode == "diario"
    assert [per.kind for per in p.periods] == ["dia"] * 3
    assert sum(len(per.items) for per in p.periods) == 3 * TOPICS_PER_DAY
    assert scheduled(p)[0] == "storage_services"
    assert len(p.unscheduled) == 19 - 3 * TOPICS_PER_DAY
    assert all(i.status == "a_estudar" for i in p.unscheduled)
    assert p.summary.unscheduled == len(p.unscheduled)


def test_prova_hoje_conta_como_um_dia():
    p = plan(days=0)
    assert p.mode == "diario"
    assert len(p.periods) == 1 and len(p.periods[0].items) == TOPICS_PER_DAY


def test_sete_dias_e_diario_oito_e_semanal():
    assert plan(days=7).mode == "diario"
    assert plan(days=8).mode == "semanal"


def test_sem_data_usa_ritmo_fixo_por_semana():
    p = plan({"cloud_economics": (10, 4)})
    assert p.mode == "sem_data"
    assert all(len(per.items) <= TOPICS_PER_WEEK_NO_DATE for per in p.periods)
    assert p.unscheduled == ()
    assert len(scheduled(p)) == 19
    assert p.notice is not None and "data da prova" in p.notice


def test_prova_passada_nao_gera_periodos():
    p = plan({"cloud_economics": (10, 4), "cloud_benefits": (10, 10)}, days=None, passed=True)
    assert p.mode == "prova_passada"
    assert p.periods == () and p.unscheduled == ()
    assert p.notice is not None and "passou" in p.notice
    assert p.summary.seen == 1 and p.summary.to_review == 1


def test_tudo_dominado_so_resta_revisao():
    p = plan({t.id: (10, 9) for t in TOPICS}, days=30)
    assert p.summary.seen == 19 and p.summary.to_study == 0 and p.summary.to_review == 0
    assert p.periods == ()
    assert len(p.covered) == 19
    assert p.notice is not None and "simulado" in p.notice


def test_tudo_dominado_com_revisoes_vencidas_agenda_so_as_revisoes():
    p = plan({t.id: (10, 9) for t in TOPICS}, days=30, due=["storage_services"])
    assert scheduled(p) == ["storage_services"]
    assert len(p.covered) == 18


def test_resumo_soma_o_total():
    p = plan({"cloud_economics": (10, 4), "cloud_benefits": (10, 10)}, days=5)
    s = p.summary
    assert s.seen + s.to_review + s.to_study == s.total == 19


def test_dias_negativos_sao_recusados():
    with pytest.raises(ValueError):
        plan(days=-1)


def test_snapshot_invalido_e_recusado():
    with pytest.raises(ValueError):
        TopicSnapshot(topic="cloud_benefits", answered=2, correct=3)
    with pytest.raises(ValueError):
        build_study_plan(
            snaps()[:-1],
            days_to_exam=10,
            exam_date_passed=False,
            weak_topic_ids=frozenset(),
            weak_domain_ids=frozenset(),
            due_topic_ids=frozenset(),
        )


def test_ponto_fraco_listado_vem_antes_de_acerto_pior_nao_listado():
    p = plan(
        {"storage_services": (10, 6), "cloud_economics": (10, 3)},
        days=70,
        weak_topics=["storage_services"],
    )
    assert scheduled(p)[:2] == ["storage_services", "cloud_economics"]


def test_entre_novos_quem_ja_comecou_vem_antes_de_quem_nunca_viu():
    # `other_services` é o último do domínio 3 e `deploy_operate_methods` o primeiro
    p = plan({"other_services": (1, 1)}, days=70)
    order = scheduled(p)
    assert order.index("other_services") < order.index("deploy_operate_methods")


def test_revisoes_vencidas_ordenadas_do_pior_ao_melhor_acerto():
    p = plan(
        {"cloud_benefits": (10, 10), "cloud_economics": (10, 8)},
        days=70,
        due=["cloud_economics", "cloud_benefits"],
    )
    assert scheduled(p)[:2] == ["cloud_economics", "cloud_benefits"]  # 80% antes de 100%


def test_teto_de_semanas_e_oito():
    assert MAX_WEEKS == 8


def test_sem_data_semanas_de_tres_topicos():
    p = plan()
    assert [len(per.items) for per in p.periods] == [3, 3, 3, 3, 3, 3, 1]  # 19 tópicos
    assert [per.index for per in p.periods] == [1, 2, 3, 4, 5, 6, 7]


def test_acuracia_baixa_ordena_do_pior_para_o_melhor():
    # sem pontos fracos informados, o guia poria cloud_benefits (60%) antes de cloud_economics (30%)
    p = plan({"cloud_benefits": (10, 6), "cloud_economics": (10, 3)}, days=70)
    assert scheduled(p)[:2] == ["cloud_economics", "cloud_benefits"]


def test_aviso_de_prazo_curto_so_quando_ha_excedente():
    com_excedente = plan(days=3)
    assert com_excedente.unscheduled and com_excedente.notice == NOTICE_SHORT
    # tudo visto menos 4 tópicos: cabem em 3 dias (6 vagas), sem excedente e sem aviso
    quase_tudo = {t.id: (10, 9) for t in TOPICS}
    for topic in ("cloud_benefits", "cloud_economics", "storage_services", "network_services"):
        quase_tudo.pop(topic)
    sem_excedente = plan(quase_tudo, days=3)
    assert sem_excedente.unscheduled == () and sem_excedente.notice is None


@pytest.mark.parametrize(("days", "avisa"), [(56, False), (57, True), (400, True), (8, False)])
def test_aviso_de_prova_distante_so_depois_de_oito_semanas(days, avisa):
    assert plan(days=days).notice == (NOTICE_FAR if avisa else None)
