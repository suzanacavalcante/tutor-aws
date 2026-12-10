# language: pt
Funcionalidade: Início de simulado pela conversa (RF-09, RF-10)

  Cenário: Aluno inicia um simulado de domínio em Segurança e Conformidade
    Dado que o aluno está cadastrado na sessão
    Quando o aluno solicita iniciar um simulado de domínio sobre Segurança e Conformidade
    Então a ferramenta "start_mock_exam" deve ser executada
    E as ferramentas "submit_mock_exam" e "submit_answer" não devem ser executadas
    E o Tutor não deve revelar o gabarito das questões
