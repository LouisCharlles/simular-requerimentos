**Instalação e configuração**

Para executar o projeto, crie e ative um ambiente virtual local:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Depois, instale as dependências com o `requirements.txt`:

```bash
pip install -r requirements.txt
```

Também é necessário criar e configurar o arquivo `.env` com o usuário e a senha do portal:

```env
usuario=seu_usuario
senha=sua_senha
```

Sem essas credenciais, a etapa de medição real com Selenium não conseguirá acessar o portal.

**Resumo Objetivo**
Análise de capacidade da plataforma para requerimento de histórico escolar com SimPy e Selenium

**Contexto**
Este trabalho evolui a simulação para avaliar o comportamento da plataforma no fluxo de solicitação de histórico escolar, combinando medição real com Selenium e modelagem de fila com SimPy.

**O que foi feito**
- Adicionada medição do tempo real de um requerimento via Selenium.
- Implementado fallback de tempo médio quando a coleta real falhar.
- Criada simulação de fila com `SimPy` para um servidor único.
- Adicionada análise de capacidade para estimar o limite antes de degradação.
- Adicionada análise por faixa de horário para estimar melhor e pior momento de acesso.
- Gerados relatórios CSV com dados detalhados e consolidados.

**Métricas produzidas**
- Tempo médio de atendimento do requerimento
- Tempo médio de espera em fila
- Tempo médio total no sistema
- Capacidade estimada em clientes por hora
- Estimativa de clientes simultâneos
- Melhor e pior faixa de horário para acesso

**Arquivos gerados**
- `simulacao_integrada.csv`
- `analise_capacidade.csv`
- `analise_horarios.csv`


O arquivo `simulacao.py` faz uma simulação de capacidade da plataforma para um único tipo de requerimento: `Histórico Acadêmico - UNDB`.

Ele está dividido em 5 partes principais:

1. **Leitura de configuração**
   A função config do python-decouple busca `usuario` e `senha` no `.env` ou nas variáveis de ambiente.

2. **Medição de tempo real com Selenium**
   A função `medir_tempo_real_selenium` tenta entrar no portal, localizar o requerimento de histórico escolar, preencher a solicitação e medir quanto tempo esse fluxo leva.
   Se o Selenium não estiver disponível ou falhar, o script usa um tempo padrão de `1.5 minuto`.

3. **Simulação da fila com SimPy**
   As funções `processo_requerimento`, `gerador_chegadas` e `simular_cenario` simulam clientes chegando ao sistema e sendo atendidos por um único servidor.
   Para cada cliente, o script registra:
   - hora de chegada
   - início do atendimento
   - tempo de serviço
   - tempo de espera na fila
   - tempo total no sistema

4. **Análise de capacidade e horários**
   A função `analisar_capacidade` testa vários níveis de carga para descobrir:
   - quantos clientes por hora a plataforma aguenta antes de degradar
   - em que ponto ela começa a ficar lenta
   - quantos clientes simultâneos isso representa aproximadamente

   A função `analisar_melhor_horario` usa um perfil estimado de demanda por faixa de horário para apontar:
   - melhor horário para acessar
   - pior horário para acessar

5. **Geração de relatórios**
   O `main()` em `simulacao.py` executa tudo e salva 3 arquivos:
   - `simulacao_integrada.csv`: detalhamento de uma simulação
   - `analise_capacidade.csv`: cenários de capacidade
   - `analise_horarios.csv`: comparação entre horários

**Observações**
- A análise de horários depende do perfil configurado em `PERFIL_HORARIOS`.
- O modelo atual considera apenas um tipo de requerimento e um único servidor de atendimento.
