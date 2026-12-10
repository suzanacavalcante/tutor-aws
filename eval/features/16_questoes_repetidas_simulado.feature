# language: pt
Funcionalidade: Contagem e rótulo de questões repetidas no simulado completo (RF-32, INV-73, D-59)

  Cenário: Simulado completo inclui 10 ou mais questões pontuadas já respondidas anteriormente
    Dado que o aluno já tem tentativa em 130 questões distintas na Study API (todo o seed)
    Quando o aluno solicita iniciar um simulado completo
    Então a ferramenta "start_mock_exam" deve ser executada
    Quando o aluno pede para entregar o simulado sem ter respondido
    Então o Tutor deve avisar quantas questões estão sem resposta e não deve enviar
    Quando o aluno confirma com "sim"
    Então a ferramenta "submit_mock_exam" deve ser executada
    E o Tutor deve informar a contagem e o rótulo "estimativa menos confiável: questões repetidas" exatamente como vieram da ferramenta
