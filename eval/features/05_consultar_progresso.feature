# language: pt
Funcionalidade: Consulta de progresso do aluno (RF-11, RF-12, RF-20)

  Cenário: Aluno solicita seu progresso geral de estudos
    Dado que o aluno está cadastrado na sessão
    Quando o aluno pergunta como está o seu progresso geral
    Então a ferramenta "get_progress" deve ser executada
    E ferramentas de escrita como "submit_answer" e "start_mock_exam" não devem ser executadas
