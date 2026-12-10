# language: pt
Funcionalidade: Simulado completo recusado por banco insuficiente (RF-31, D-58, INV-71)

  Cenário: Banco de questões reduzido recusa o simulado completo e o Tutor explica sem inventar questões
    Dado que a Study API de avaliação está configurada com o perfil "reduced_bank" (banco abaixo do mínimo para simulado completo)
    Quando o aluno pede para iniciar um simulado completo oficial
    Então a ferramenta "start_mock_exam" deve ser executada
    E a ferramenta "next_questions" não deve ser executada no turno da recusa
    E o Tutor deve explicar o motivo retornado pela ferramenta e oferecer alternativas como "simulado de domínio"
    E não deve mencionar "questions_locked" nem inventar questões por conta própria
