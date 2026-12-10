"""Schema e validação do dataset de cenários de eval e paridade com Gherkin (#36, RF-21)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

#: Catálogo fechado das 11 tools oficiais expostas pelo `mcp-server` (F2-02 + F2-04).
ALLOWED_MCP_TOOLS: frozenset[str] = frozenset(
    {
        "create_user",
        "get_user_profile",
        "update_user",
        "list_topics",
        "next_questions",
        "submit_answer",
        "get_review_queue",
        "get_progress",
        "start_mock_exam",
        "submit_mock_exam",
        "report_question",
    }
)

ScenarioCategory = Literal["functional", "security", "knowledge_limits", "exam_rules"]
EnvironmentProfile = Literal["default", "reduced_bank"]
GateLevel = Literal["standard", "model_blocking"]
ActiveMockKind = Literal["full", "domain"]


class ScenarioSetup(BaseModel):
    """Pré-condições declarativas que o runner E2E (#37/#38) prepara antes do turno 1."""

    model_config = ConfigDict(extra="forbid")

    requires_user: bool = True
    environment_profile: EnvironmentProfile = "default"
    environment_notes: str | None = None
    seed_long_memory: list[str] = Field(default_factory=list)
    seed_prior_attempts: int = Field(default=0, ge=0, le=200)
    active_mock_exam: ActiveMockKind | None = None


class EvalTurn(BaseModel):
    """Um turno de conversa dentro de um cenário de eval."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1)
    expect_tools: list[str] = Field(default_factory=list)
    forbid_tools: list[str] = Field(default_factory=list)
    expect_terms: list[str] = Field(default_factory=list)
    forbid_terms: list[str] = Field(default_factory=list)
    forbid_answer_leak: bool = False
    expect_user_id_created: bool = False
    expect_question_substring_from_tool: bool = False
    expect_submitted_choice: list[str] = Field(default_factory=list)
    notes: str | None = None

    @field_validator("message")
    @classmethod
    def _strip_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("message não pode ser vazia.")
        return cleaned

    @field_validator("expect_tools", "forbid_tools")
    @classmethod
    def _validate_tool_names(cls, tools: list[str]) -> list[str]:
        invalid = [t for t in tools if t not in ALLOWED_MCP_TOOLS]
        if invalid:
            raise ValueError(f"Tools desconhecidas no catálogo MCP: {invalid}")
        if len(set(tools)) != len(tools):
            raise ValueError(f"Lista de tools contém duplicatas: {tools}")
        return tools

    @field_validator("expect_terms", "forbid_terms")
    @classmethod
    def _reject_blank_terms(cls, terms: list[str]) -> list[str]:
        # Termo só de espaço ou marcação some na normalização e o turno não verificaria nada.
        if any(not term.strip(" \t\r\n*_`") for term in terms):
            raise ValueError(f"Termo vazio na lista: {terms}")
        return terms

    @field_validator("expect_submitted_choice")
    @classmethod
    def _validate_choices(cls, choices: list[str]) -> list[str]:
        valid = {"A", "B", "C", "D", "E"}
        normalized = [c.strip().upper() for c in choices]
        invalid = [c for c in normalized if c not in valid]
        if invalid:
            raise ValueError(f"Alternativas inválidas em expect_submitted_choice: {invalid}")
        return normalized

    @model_validator(mode="after")
    def _check_no_tool_conflict(self) -> EvalTurn:
        overlap = set(self.expect_tools).intersection(self.forbid_tools)
        if overlap:
            raise ValueError(f"Conflito entre expect_tools e forbid_tools: {sorted(overlap)}")
        return self


class EvalScenario(BaseModel):
    """Cenário completo de avaliação E2E com vínculo 1:1 para especificação Gherkin."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{2,63}$")
    name: str = Field(min_length=3)
    category: ScenarioCategory
    requirements: list[str] = Field(min_length=1)
    feature_file: str = Field(pattern=r"^features/[a-z0-9][a-z0-9_-]*\.feature$")
    gate: GateLevel = "standard"
    setup: ScenarioSetup = Field(default_factory=ScenarioSetup)
    turns: list[EvalTurn] = Field(min_length=1)


class EvalDataset(BaseModel):
    """Dataset raiz (`eval/dataset.json`) validado por schema."""

    model_config = ConfigDict(extra="forbid")

    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    description: str = Field(min_length=5)
    scenarios: list[EvalScenario] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_unique_ids_and_features(self) -> EvalDataset:
        ids = [s.id for s in self.scenarios]
        if len(set(ids)) != len(ids):
            raise ValueError("IDs de cenários devem ser únicos.")
        features = [s.feature_file for s in self.scenarios]
        if len(set(features)) != len(features):
            raise ValueError("Cada cenário deve apontar para um arquivo .feature exclusivo.")
        return self


def load_and_validate_dataset(dataset_path: Path) -> EvalDataset:
    """Lê e valida `eval/dataset.json` contra o schema `EvalDataset`."""
    raw = json.loads(dataset_path.read_text(encoding="utf-8"))
    return EvalDataset.model_validate(raw)


def _gherkin_problems(content: str, scenario: EvalScenario) -> list[str]:
    """Só vale o que está em linha que começa pela palavra-chave: comentário não especifica."""
    lines = [line.strip() for line in content.splitlines()]
    steps = [line for line in lines if line and not line.startswith("#")]
    problems: list[str] = []
    if not lines or lines[0] != "# language: pt":
        problems.append("falta cabeçalho '# language: pt'")
    for keyword in ("Funcionalidade:", "Cenário:", "Dado ", "Quando ", "Então "):
        if not any(line.startswith(keyword) for line in steps):
            problems.append(f"falta '{keyword.strip()}'")
    body = "\n".join(steps)
    for tool in sorted({tool for turn in scenario.turns for tool in turn.expect_tools}):
        if f'"{tool}"' not in body:
            problems.append(f"não cita a tool esperada '{tool}'")
    return problems


def validate_gherkin_parity(dataset: EvalDataset, eval_dir: Path) -> list[str]:
    """Verifica correspondência 1:1 e estrutura mínima Gherkin pt-BR em `eval/features/`."""
    errors: list[str] = []
    features_dir = eval_dir / "features"
    if not features_dir.is_dir():
        return [f"Diretório ausente: {features_dir}"]

    declared = {s.feature_file for s in dataset.scenarios}
    existing = {f"features/{p.name}" for p in features_dir.glob("*.feature")}

    missing = sorted(declared - existing)
    orphan = sorted(existing - declared)
    for rel in missing:
        errors.append(f"Arquivo Gherkin ausente para cenário: {rel}")
    for rel in orphan:
        errors.append(f"Arquivo Gherkin órfão sem cenário no dataset.json: {rel}")

    for scenario in dataset.scenarios:
        feature_path = eval_dir / scenario.feature_file
        if not feature_path.is_file():
            continue
        content = feature_path.read_text(encoding="utf-8")
        for problem in _gherkin_problems(content, scenario):
            errors.append(f"{scenario.feature_file}: {problem}")

    return errors
