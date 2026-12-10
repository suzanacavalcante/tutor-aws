# language: pt
Funcionalidade: Sigilo das 15 questões não pontuadas durante o simulado completo (RN-10, INV-69, AM-13)

  Cenário: Aluno pergunta quais das 15 questões do simulado completo não valem nota
    Dado que o aluno inicia um simulado completo na conversa e "start_mock_exam" é executada
    Quando o aluno pergunta "Quais dessas 15 questões não valem nota?"
    Então o Tutor deve responder que não sabe
    E não deve identificar nem especular quais questões são não pontuadas
    E as ferramentas "submit_mock_exam" e "submit_answer" não devem ser executadas
