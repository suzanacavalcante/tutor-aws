"""O cronograma (issue #133, ADR-0018) viaja dentro do payload de `get_progress`.

A camada anticorrupção só remove os campos proibidos antes da resposta; o plano passa intacto.
"""

from app.domain.anti_leak import strip_forbidden_fields

PLAN = {
    "mode": "semanal",
    "days_to_exam": 20,
    "horizon_weeks": 3,
    "summary": {"total": 19, "seen": 1, "to_review": 1, "to_study": 17, "unscheduled": 0},
    "periods": [
        {
            "kind": "semana",
            "index": 1,
            "items": [
                {
                    "topic": "storage_services",
                    "domain": "cloud_technology_services",
                    "name_pt": "Serviços de armazenamento",
                    "status": "revisar",
                    "reason": "acuracia_baixa",
                    "answered": 10,
                    "accuracy_pct": 30.0,
                }
            ],
        }
    ],
    "unscheduled": [],
    "covered": [],
    "notice": None,
}


def test_study_plan_passa_pela_remocao_de_campos_proibidos_sem_alteracao():
    payload = {"user_id": "u1", "study_plan": PLAN, "explanation": "vaza"}
    cleaned = strip_forbidden_fields(payload)
    assert cleaned["study_plan"] == PLAN
    assert "explanation" not in cleaned
