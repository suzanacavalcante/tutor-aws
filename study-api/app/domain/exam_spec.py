"""Especificação do exame: único lugar onde vivem os valores do exame (RN-01, RNF-21).

Nenhum outro módulo do projeto repete domínios, pesos, tópicos, número de questões,
duração, nota de aprovação ou escala. Quem precisar desses valores importa daqui.

Este módulo é do ``domain``: usa só a biblioteca padrão (ADR-0008).

Fonte: guia oficial do exame, conferido em ``VERIFIED_ON`` (issue #11, Q-01, RN-01).
Se a AWS publicar um exame sucessor (por exemplo, CLF-C03), a decisão de trocar é de
quem responde pelo projeto: reconferir o guia, atualizar este arquivo e o LLD.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType
from typing import Literal

# --- Identificação do exame e fontes -------------------------------------------------

EXAM_CODE = "CLF-C02"
EXAM_NAME = "AWS Certified Cloud Practitioner"

#: Guia oficial do exame (domínios, pesos, task statements, questões pontuadas, nota).
GUIDE_URL = (
    "https://docs.aws.amazon.com/aws-certification/latest/cloud-practitioner-02/"
    "cloud-practitioner-02.html"
)
#: Página oficial do exame (duração e número de questões).
EXAM_PAGE_URL = "https://aws.amazon.com/certification/certified-cloud-practitioner/"

#: Data em que os valores abaixo foram conferidos nas duas fontes oficiais.
VERIFIED_ON = date(2026, 11, 27)
#: Versão do guia oficial vigente na data da conferência (histórico de revisões do guia).
GUIDE_VERSION = "1.3"
GUIDE_VERSION_DATE = date(2026, 10, 29)

# --- Formato da prova -----------------------------------------------------------------

#: Questões do simulado completo (e da prova real): pontuadas + não pontuadas.
TOTAL_QUESTIONS = 65
#: Questões que afetam a nota. Os pesos dos domínios valem para elas (RN-10).
SCORED_QUESTIONS = 50
#: Questões que não afetam a nota e não são identificadas na prova (RN-10, D-57).
UNSCORED_QUESTIONS = 15
#: Duração da prova; é o prazo do simulado completo (RF-29, D-07).
DURATION_MINUTES = 90

# --- Nota -----------------------------------------------------------------------------

SCALE_MIN = 100
SCALE_MAX = 1000
#: Nota mínima de aprovação na escala de ``SCALE_MIN`` a ``SCALE_MAX``.
PASSING_SCALED_SCORE = 700

# --- Domínios e tópicos ---------------------------------------------------------------

DomainId = Literal[
    "cloud_concepts",
    "security_compliance",
    "cloud_technology_services",
    "billing_pricing_support",
]

TopicId = Literal[
    # Domínio 1
    "cloud_benefits",
    "cloud_design_principles",
    "cloud_migration",
    "cloud_economics",
    # Domínio 2
    "shared_responsibility",
    "security_governance_compliance",
    "access_management",
    "security_components",
    # Domínio 3
    "deploy_operate_methods",
    "global_infrastructure",
    "compute_services",
    "database_services",
    "network_services",
    "storage_services",
    "ai_ml_analytics_services",
    "other_services",
    # Domínio 4
    "pricing_models",
    "billing_budget_cost_tools",
    "technical_resources_support",
]


@dataclass(frozen=True)
class Domain:
    """Domínio do exame, com o peso percentual sobre as questões pontuadas."""

    id: DomainId
    name_pt: str
    name_en: str
    weight: int


@dataclass(frozen=True)
class Topic:
    """Tópico: um task statement do guia oficial. Pertence a um domínio (D-12)."""

    id: TopicId
    domain_id: DomainId
    task_statement: str
    name_pt: str
    name_en: str


DOMAINS: tuple[Domain, ...] = (
    Domain("cloud_concepts", "Conceitos de Nuvem", "Cloud Concepts", 24),
    Domain(
        "security_compliance",
        "Segurança e Conformidade",
        "Security and Compliance",
        30,
    ),
    Domain(
        "cloud_technology_services",
        "Tecnologia e Serviços de Nuvem",
        "Cloud Technology and Services",
        34,
    ),
    Domain(
        "billing_pricing_support",
        "Cobrança, Preços e Suporte",
        "Billing, Pricing, and Support",
        12,
    ),
)

TOPICS: tuple[Topic, ...] = (
    # Domínio 1: Conceitos de Nuvem (4 task statements)
    Topic(
        "cloud_benefits",
        "cloud_concepts",
        "1.1",
        "Benefícios da nuvem AWS",
        "Benefits of the AWS Cloud",
    ),
    Topic(
        "cloud_design_principles",
        "cloud_concepts",
        "1.2",
        "Princípios de design da nuvem AWS",
        "Design principles of the AWS Cloud",
    ),
    Topic(
        "cloud_migration",
        "cloud_concepts",
        "1.3",
        "Benefícios e estratégias de migração para a nuvem",
        "Benefits of and strategies for migration to the AWS Cloud",
    ),
    Topic(
        "cloud_economics",
        "cloud_concepts",
        "1.4",
        "Conceitos de economia da nuvem",
        "Concepts of cloud economics",
    ),
    # Domínio 2: Segurança e Conformidade (4 task statements)
    Topic(
        "shared_responsibility",
        "security_compliance",
        "2.1",
        "Modelo de responsabilidade compartilhada da AWS",
        "AWS shared responsibility model",
    ),
    Topic(
        "security_governance_compliance",
        "security_compliance",
        "2.2",
        "Segurança, governança e conformidade na nuvem AWS",
        "AWS Cloud security, governance, and compliance concepts",
    ),
    Topic(
        "access_management",
        "security_compliance",
        "2.3",
        "Recursos de gerenciamento de acesso da AWS",
        "AWS access management capabilities",
    ),
    Topic(
        "security_components",
        "security_compliance",
        "2.4",
        "Componentes e recursos de segurança",
        "Components and resources for security",
    ),
    # Domínio 3: Tecnologia e Serviços de Nuvem (8 task statements)
    Topic(
        "deploy_operate_methods",
        "cloud_technology_services",
        "3.1",
        "Métodos de implantação e operação na nuvem AWS",
        "Methods of deploying and operating in the AWS Cloud",
    ),
    Topic(
        "global_infrastructure",
        "cloud_technology_services",
        "3.2",
        "Infraestrutura global da AWS",
        "AWS global infrastructure",
    ),
    Topic(
        "compute_services",
        "cloud_technology_services",
        "3.3",
        "Serviços de computação da AWS",
        "AWS compute services",
    ),
    Topic(
        "database_services",
        "cloud_technology_services",
        "3.4",
        "Serviços de banco de dados da AWS",
        "AWS database services",
    ),
    Topic(
        "network_services",
        "cloud_technology_services",
        "3.5",
        "Serviços de rede da AWS",
        "AWS network services",
    ),
    Topic(
        "storage_services",
        "cloud_technology_services",
        "3.6",
        "Serviços de armazenamento da AWS",
        "AWS storage services",
    ),
    Topic(
        "ai_ml_analytics_services",
        "cloud_technology_services",
        "3.7",
        "Serviços de inteligência artificial, aprendizado de máquina e análise de dados",
        "AWS artificial intelligence and machine learning (AI/ML) services and analytics services",
    ),
    Topic(
        "other_services",
        "cloud_technology_services",
        "3.8",
        "Serviços de outras categorias no escopo do exame",
        "Services from other in-scope AWS service categories",
    ),
    # Domínio 4: Cobrança, Preços e Suporte (3 task statements)
    Topic(
        "pricing_models",
        "billing_pricing_support",
        "4.1",
        "Modelos de preço da AWS",
        "AWS pricing models",
    ),
    Topic(
        "billing_budget_cost_tools",
        "billing_pricing_support",
        "4.2",
        "Recursos de cobrança, orçamento e gerenciamento de custos",
        "Resources for billing, budget, and cost management",
    ),
    Topic(
        "technical_resources_support",
        "billing_pricing_support",
        "4.3",
        "Recursos técnicos e opções de suporte da AWS",
        "AWS technical resources and AWS Support options",
    ),
)

# --- Consulta (somente leitura) -------------------------------------------------------

DOMAIN_IDS: tuple[DomainId, ...] = tuple(d.id for d in DOMAINS)
TOPIC_IDS: tuple[TopicId, ...] = tuple(t.id for t in TOPICS)

DOMAINS_BY_ID: Mapping[str, Domain] = MappingProxyType({d.id: d for d in DOMAINS})
TOPICS_BY_ID: Mapping[str, Topic] = MappingProxyType({t.id: t for t in TOPICS})


def topics_of(domain_id: str) -> tuple[Topic, ...]:
    """Tópicos de um domínio, na ordem do guia. Domínio desconhecido é erro."""
    if domain_id not in DOMAINS_BY_ID:
        raise KeyError(f"domínio fora do exam_spec: {domain_id!r}")
    return tuple(t for t in TOPICS if t.domain_id == domain_id)
