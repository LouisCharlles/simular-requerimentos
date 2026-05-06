**Visão Geral**

Este projeto simula a capacidade de uma plataforma acadêmica para um único tipo de requerimento: `Histórico Acadêmico - UNDB`.

A análise combina:
- medição real do tempo de atendimento com Selenium;
- simulação de fila com `SimPy`;
- estimativa de capacidade máxima antes de degradação;
- comparação entre faixas de horário para identificar os melhores momentos de acesso.

O modelo de fila utilizado atualmente é `M/M/1`:
- chegadas aleatórias com distribuição exponencial;
- tempo de serviço aleatório com distribuição exponencial;
- um único servidor de atendimento.

**Instalação**

Crie e ative um ambiente virtual local:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Instale as dependências do projeto:

```bash
pip install -r requirements.txt
```

**Configuração**

Crie um arquivo `.env` na raiz do projeto com as credenciais do portal:

```env
usuario=seu_usuario
senha=sua_senha
```

Essas credenciais são usadas pelo Selenium para acessar o portal e medir o tempo real do requerimento.

**Execução**

Com a `venv` ativada, execute:

```bash
python simulacao.py
```

Se preferir garantir o interpretador da virtualenv:

```bash
./.venv/bin/python simulacao.py
```

Para subir a API HTTP e expor os resultados em JSON:

```bash
python simulacao.py --modo api
```

O endpoint ficará disponível em:

```text
GET /api/simulacao
```

Por padrão, a API usa o fallback da simulação e não abre o Selenium. Se quiser forçar a medição real no endpoint:

```text
GET /api/simulacao?usar_selenium=true
```

Também há um endpoint simples de verificação:

```text
GET /health
```

Documentação Swagger/OpenAPI disponível em:

```text
GET /docs
GET /openapi.json
```

**Deploy no Render**

O projeto já está preparado para deploy no Render com o arquivo `render.yaml`.

Passos:

1. Suba este repositório para o GitHub.
2. No Render, escolha `New +` > `Blueprint`.
3. Conecte o repositório.
4. O Render vai ler o arquivo `render.yaml` e criar o serviço web.
5. Depois do deploy, sua API ficará pública em uma URL como:

```text
https://seu-servico.onrender.com/api/simulacao
```

Variáveis de ambiente importantes no Render:

- `FRONTEND_ORIGIN`
  Defina o domínio do seu frontend, por exemplo `https://meu-frontend.vercel.app`.
  Durante testes, `*` permite qualquer origem.

Observação importante:

- O deploy foi preparado para a API de simulação usando o fallback padrão.
- A rota com `?usar_selenium=true` pode não funcionar no Render sem configuração adicional de navegador/driver no ambiente.

**O que o script faz**

1. Lê `usuario` e `senha` a partir do `.env`.
2. Acessa o portal com Selenium e tenta executar o fluxo do requerimento de histórico escolar.
3. Mede o tempo real desse atendimento.
4. Usa esse tempo como base para simular cenários de fila com `SimPy`.
5. Calcula a capacidade da plataforma antes de começar a degradar.
6. Compara diferentes faixas de horário com base em um perfil estimado de demanda.
7. Gera relatórios em CSV com os resultados.
8. Opcionalmente expõe esses mesmos resultados como JSON via API Flask.

**Estrutura da simulação**

- `medir_tempo_real_selenium`
  Mede o tempo real do requerimento no portal.

- `processo_requerimento`
  Representa o atendimento de um cliente dentro da simulação.

- `gerador_chegadas`
  Gera a chegada dos clientes ao sistema ao longo do tempo.

- `simular_cenario`
  Executa um cenário de fila com uma taxa de chegada específica.

- `analisar_capacidade`
  Testa vários níveis de carga para encontrar o último cenário saudável e o primeiro cenário crítico.

- `analisar_melhor_horario`
  Compara faixas de horário usando o perfil de demanda definido no código.

**Métricas geradas**

- tempo médio de atendimento;
- tempo médio de espera em fila;
- tempo médio total no sistema;
- utilização estimada do servidor;
- clientes por hora;
- clientes simultâneos estimados;
- maior espera observada;
- melhor horário e pior horário de acesso.

**Arquivos gerados**

- `simulacao_integrada.csv`
  Detalhamento do último cenário saudável. Se nenhum cenário saudável existir, o arquivo registra o primeiro cenário crítico.

- `analise_capacidade.csv`
  Consolidação dos cenários testados para identificar o ponto em que o sistema começa a ficar lento.

- `analise_horarios.csv`
  Comparação entre as faixas de horário simuladas.

**Formato da API**

O endpoint `/api/simulacao` retorna um JSON com:

- `parametros`
  Configurações usadas na simulação.

- `resumo`
  Principais conclusões para exibição no frontend.

- `metricas`
  Cenário saudável, cenário crítico, melhor faixa e pior faixa.

- `csv`
  Os dados finais equivalentes aos CSVs gerados, já serializados como listas JSON.

**Documentação dos endpoints**

- `/docs`
  Abre a interface Swagger UI no navegador.

- `/openapi.json`
  Retorna a especificação OpenAPI 3.0 da API para o frontend, Postman ou outras ferramentas.

**Regras importantes**

- Se o Selenium falhar durante a medição real, o script usa um fallback de `1.5` minuto para continuar a análise.
- Se o requerimento `HISTÓRICO ACADÊMICO - UNDB` não for encontrado no portal, a operação de medição real é abortada para evitar gerar métricas inválidas dessa etapa.
- O perfil de horários é estimado manualmente e pode ser ajustado no código para refletir dados reais de uso.
- O projeto considera apenas um tipo de requerimento e um único servidor de atendimento.
