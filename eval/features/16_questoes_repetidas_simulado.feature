# language: pt
Funcionalidade: Contagem e rótulo de questões repetidas no simulado completo (RF-32, INV-73, D-59)

  Cenário: Simulado completo inclui 10 ou mais questões pontuadas já respondidas anteriormente
    Dado que o aluno já possui 15 tentativas prévias registradas na Study API
    Quando o aluno solicita iniciar um simulado completo
    Então a ferramenta "start_mock_exam" deve ser executada
    E o Tutor deve informar a contagem e o rótulo de questões repetidas exatamente como vieram da ferramenta
