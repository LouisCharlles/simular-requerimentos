import argparse
import csv
import os
import random
import time
from decouple import config
from flask import Flask, Response, jsonify, request
from flask_cors import CORS
import simpy
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait




FALLBACK_TEMPO_MEDIO_MINUTOS = 1.5
SEMENTE_ALEATORIA = 42
CLIENTES_POR_CENARIO = 300
REPETICOES_POR_CENARIO = 8
MULTIPLICADOR_LENTIDAO = 2.0
TAXA_OCUPACAO_CRITICA = 0.85

# Perfil de demanda estimado para um portal acadêmico.
# Cada faixa tem uma taxa de chegada em clientes por minuto.
PERFIL_HORARIOS = [
    {"faixa": "00:00-06:00", "lambda_por_minuto": 0.10},
    {"faixa": "06:00-08:00", "lambda_por_minuto": 0.18},
    {"faixa": "08:00-11:00", "lambda_por_minuto": 0.35},
    {"faixa": "11:00-14:00", "lambda_por_minuto": 0.48},
    {"faixa": "14:00-17:00", "lambda_por_minuto": 0.32},
    {"faixa": "17:00-20:00", "lambda_por_minuto": 0.42},
    {"faixa": "20:00-23:00", "lambda_por_minuto": 0.22},
    {"faixa": "23:00-00:00", "lambda_por_minuto": 0.12},
]

ARQUIVO_SIMULACAO = "simulacao_integrada.csv"
ARQUIVO_CAPACIDADE = "analise_capacidade.csv"
ARQUIVO_HORARIOS = "analise_horarios.csv"
DEFAULT_FRONTEND_ORIGIN = "*"
SWAGGER_UI_URL = "https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"
SWAGGER_UI_CSS_URL = "https://unpkg.com/swagger-ui-dist@5/swagger-ui.css"


def medir_tempo_real_selenium(usuario, senha):
    """
    Mede o tempo real de um único requerimento de histórico escolar.
    Retorna o tempo médio em minutos.
    """
    print("--- INICIANDO SELENIUM: Coletando amostra real do histórico escolar ---")

    chrome_options = Options()
    driver = webdriver.Chrome(options=chrome_options)
    tempos_coletados = []

    try:
        url = "https://portal.undb.edu.br/FrameHTML/Web/App/Edu/PortalEducacional/login/"
        driver.get(url)
        time.sleep(2)

        driver.find_element(By.ID, "User").send_keys(usuario)
        driver.find_element(By.ID, "Pass").send_keys(senha)
        driver.find_element(By.XPATH, "/html/body/div[2]/div[2]/form/div[4]/input").click()

        time.sleep(6)
        driver.find_element(By.ID, "show-menu").click()
        time.sleep(1)
        driver.execute_script("window.scrollBy(0, 500);")
        time.sleep(1)

        driver.find_element(By.ID, "EDU_PORTAL_ACADEMICO_SECRETARIA_REQUERIMENTOS").click()
        time.sleep(3)

        wait = WebDriverWait(driver, 15)
        linhas_xpath = "//tbody[@role='rowgroup']/tr"
        wait.until(EC.presence_of_all_elements_located((By.XPATH, linhas_xpath)))
        driver.fullscreen_window()

        inicio_cronometro = time.time()
        linhas = driver.find_elements(By.XPATH, linhas_xpath)

        requerimento_encontrado = False

        for indice, linha in enumerate(linhas, start=1):
            elemento_a = linha.find_element(By.XPATH, ".//td/a")
            if elemento_a.text.strip() == "HISTÓRICO ACADÊMICO - UNDB":
                requerimento_encontrado = True
                print("Achou o requerimento de histórico.")
                driver.execute_script("arguments[0].click();", elemento_a)
                time.sleep(5)
                driver.execute_script("window.scrollBy(0, 500);")

                solicitacao_text_area = wait.until(
                    EC.element_to_be_clickable((By.XPATH, "//textarea[@id='controller_model.observacao']"))
                )
                solicitacao_text_area.clear()
                solicitacao_text_area.click()
                solicitacao_text_area.send_keys("Pedido de requerimento.")
                time.sleep(2)

                solicitacao_botao = driver.find_element(
                    By.XPATH,
                    "/html/body/div[2]/div[2]/div/div/div[2]/div/div/ui-view/totvs-page/div/div[2]/div/div/div/div/div/form/div[11]/button",
                )
                solicitacao_botao.click()
                time.sleep(5)

                confirmar_botao = wait.until(
                    EC.element_to_be_clickable((By.XPATH, "/html/body/div[7]/div/div/div/div[3]/button[3]"))
                )
                confirmar_botao.click()
                time.sleep(5)
                driver.back()
                time.sleep(3)
                print(f"Requerimento {indice} processado com sucesso.")
                break

        if not requerimento_encontrado:
            raise RuntimeError("O requerimento 'HISTÓRICO ACADÊMICO - UNDB' não foi encontrado no portal.")

        fim_cronometro = time.time()
        tempo_minutos = (fim_cronometro - inicio_cronometro) / 60.0
        tempos_coletados.append(tempo_minutos)
        print(f"Tempo coletado: {tempo_minutos:.3f} min")

    except Exception as e:
        print(f"Erro no Selenium: {e}")
    finally:
        driver.quit()

    if not tempos_coletados:
        print(
            "Aviso: não foi possível coletar a amostra real. "
            f"Usando valor padrão de {FALLBACK_TEMPO_MEDIO_MINUTOS:.1f} min."
        )
        return FALLBACK_TEMPO_MEDIO_MINUTOS

    tempo_medio_minutos = sum(tempos_coletados) / len(tempos_coletados)
    print(f"--- SELENIUM CONCLUÍDO. Tempo médio real: {tempo_medio_minutos:.4f} min ---")
    return tempo_medio_minutos


def processo_requerimento(env, id_cliente, servidor, intervalo_chegada, tempo_medio_servico, registros):
    hora_chegada = env.now

    with servidor.request() as req:
        yield req
        inicio_atendimento = env.now
        taxa_mu = 1.0 / tempo_medio_servico
        tempo_servico = random.expovariate(taxa_mu)
        yield env.timeout(tempo_servico)
        fim_atendimento = env.now

        tempo_espera = inicio_atendimento - hora_chegada
        tempo_total = fim_atendimento - hora_chegada

        registros.append(
            {
                "cliente": id_cliente,
                "intervalo_chegada": round(intervalo_chegada, 4),
                "hora_chegada": round(hora_chegada, 4),
                "inicio_atendimento": round(inicio_atendimento, 4),
                "tempo_servico": round(tempo_servico, 4),
                "fim_atendimento": round(fim_atendimento, 4),
                "tempo_espera_fila": round(tempo_espera, 4),
                "tempo_total_sistema": round(tempo_total, 4),
            }
        )


def gerador_chegadas(env, servidor, lam, tempo_medio_servico, num_clientes, registros):
    for i in range(1, num_clientes + 1):
        intervalo = 0.0 if i == 1 else random.expovariate(lam)
        yield env.timeout(intervalo)
        env.process(
            processo_requerimento(
                env,
                i,
                servidor,
                intervalo,
                tempo_medio_servico,
                registros,
            )
        )


def simular_cenario(lam, tempo_medio_servico, num_clientes, semente):
    random.seed(semente)
    env = simpy.Environment()
    servidor = simpy.Resource(env, capacity=1)
    registros = []

    env.process(gerador_chegadas(env, servidor, lam, tempo_medio_servico, num_clientes, registros))
    env.run()

    tempos_espera = [item["tempo_espera_fila"] for item in registros]
    tempos_totais = [item["tempo_total_sistema"] for item in registros]

    media_espera = sum(tempos_espera) / len(tempos_espera)
    media_total = sum(tempos_totais) / len(tempos_totais)
    maior_espera = max(tempos_espera) if tempos_espera else 0.0
    utilizacao = min(lam * tempo_medio_servico, 0.9999)
    clientes_por_hora = lam * 60
    clientes_simultaneos_estimados = clientes_por_hora * (media_total / 60.0)

    return {
        "lambda_por_minuto": lam,
        "clientes_por_hora": clientes_por_hora,
        "utilizacao": utilizacao,
        "tempo_medio_espera": media_espera,
        "tempo_medio_total": media_total,
        "maior_espera": maior_espera,
        "clientes_simultaneos_estimados": clientes_simultaneos_estimados,
        "registros": registros,
    }


def calcular_media_metricas(resultados):
    total = len(resultados)
    return {
        "lambda_por_minuto": sum(r["lambda_por_minuto"] for r in resultados) / total,
        "clientes_por_hora": sum(r["clientes_por_hora"] for r in resultados) / total,
        "utilizacao": sum(r["utilizacao"] for r in resultados) / total,
        "tempo_medio_espera": sum(r["tempo_medio_espera"] for r in resultados) / total,
        "tempo_medio_total": sum(r["tempo_medio_total"] for r in resultados) / total,
        "maior_espera": max(r["maior_espera"] for r in resultados),
        "clientes_simultaneos_estimados": sum(
            r["clientes_simultaneos_estimados"] for r in resultados
        ) / total,
    }


def analisar_capacidade(tempo_medio_servico):
    taxa_servico_mu = 1.0 / tempo_medio_servico
    carga_base = min(0.15, taxa_servico_mu * 0.25)
    incremento = max(taxa_servico_mu * 0.05, 0.02)
    carga_maxima = taxa_servico_mu * 0.98

    resultados_por_cenario = []
    ultimo_cenario_saudavel = None
    primeiro_cenario_critico = None
    registros_cenario_saudavel = None
    registros_cenario_critico = None

    lam = carga_base
    indice_cenario = 1
    while lam <= carga_maxima:
        repeticoes = []
        for repeticao in range(REPETICOES_POR_CENARIO):
            resultado = simular_cenario(
                lam=lam,
                tempo_medio_servico=tempo_medio_servico,
                num_clientes=CLIENTES_POR_CENARIO,
                semente=SEMENTE_ALEATORIA + indice_cenario + repeticao,
            )
            repeticoes.append(resultado)

        medias = calcular_media_metricas(repeticoes)
        medias["cenario"] = indice_cenario
        resultados_por_cenario.append(medias)

        ficou_lento = (
            medias["tempo_medio_total"] >= tempo_medio_servico * MULTIPLICADOR_LENTIDAO
            or medias["tempo_medio_espera"] >= tempo_medio_servico
            or medias["utilizacao"] >= TAXA_OCUPACAO_CRITICA
        )

        if ficou_lento and primeiro_cenario_critico is None:
            primeiro_cenario_critico = medias
            registros_cenario_critico = repeticoes[0]["registros"]
            break

        ultimo_cenario_saudavel = medias
        registros_cenario_saudavel = repeticoes[0]["registros"]
        lam += incremento
        indice_cenario += 1

    if ultimo_cenario_saudavel is None and primeiro_cenario_critico is not None:
        ultimo_cenario_saudavel = {
            "cenario": 0,
            "lambda_por_minuto": 0.0,
            "clientes_por_hora": 0.0,
            "utilizacao": 0.0,
            "tempo_medio_espera": 0.0,
            "tempo_medio_total": 0.0,
            "maior_espera": 0.0,
            "clientes_simultaneos_estimados": 0.0,
        }

    return (
        ultimo_cenario_saudavel,
        primeiro_cenario_critico,
        resultados_por_cenario,
        registros_cenario_saudavel,
        registros_cenario_critico,
    )


def analisar_melhor_horario(tempo_medio_servico):
    resultados = []

    for indice, faixa in enumerate(PERFIL_HORARIOS, start=1):
        repeticoes = []
        for repeticao in range(REPETICOES_POR_CENARIO):
            resultado = simular_cenario(
                lam=faixa["lambda_por_minuto"],
                tempo_medio_servico=tempo_medio_servico,
                num_clientes=CLIENTES_POR_CENARIO,
                semente=SEMENTE_ALEATORIA + 500 + indice + repeticao,
            )
            repeticoes.append(resultado)

        medias = calcular_media_metricas(repeticoes)
        medias["faixa"] = faixa["faixa"]
        resultados.append(medias)

    melhor_faixa = min(
        resultados,
        key=lambda item: (item["tempo_medio_total"], item["tempo_medio_espera"]),
    )
    pior_faixa = max(
        resultados,
        key=lambda item: (item["tempo_medio_total"], item["tempo_medio_espera"]),
    )
    return melhor_faixa, pior_faixa, resultados


def salvar_csv_detalhado(registros, nome_arquivo):
    with open(nome_arquivo, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "Cliente",
                "Intervalo Entre Chegadas",
                "Hora de Chegada",
                "Início do Atendimento",
                "Tempo de Serviço",
                "Fim do Atendimento",
                "Tempo de Espera na Fila",
                "Tempo Total no Sistema",
            ]
        )
        for item in registros:
            writer.writerow(
                [
                    item["cliente"],
                    item["intervalo_chegada"],
                    item["hora_chegada"],
                    item["inicio_atendimento"],
                    item["tempo_servico"],
                    item["fim_atendimento"],
                    item["tempo_espera_fila"],
                    item["tempo_total_sistema"],
                ]
            )


def salvar_csv_analise_capacidade(resultados, nome_arquivo):
    with open(nome_arquivo, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "Cenário",
                "Lambda por Minuto",
                "Clientes por Hora",
                "Utilização",
                "Tempo Médio de Espera",
                "Tempo Médio Total",
                "Maior Espera",
                "Clientes Simultâneos Estimados",
            ]
        )
        for item in resultados:
            writer.writerow(
                [
                    item["cenario"],
                    round(item["lambda_por_minuto"], 4),
                    round(item["clientes_por_hora"], 2),
                    round(item["utilizacao"], 4),
                    round(item["tempo_medio_espera"], 4),
                    round(item["tempo_medio_total"], 4),
                    round(item["maior_espera"], 4),
                    round(item["clientes_simultaneos_estimados"], 2),
                ]
            )


def salvar_csv_horarios(resultados, nome_arquivo):
    with open(nome_arquivo, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "Faixa",
                "Lambda por Minuto",
                "Clientes por Hora",
                "Utilização",
                "Tempo Médio de Espera",
                "Tempo Médio Total",
                "Maior Espera",
                "Clientes Simultâneos Estimados",
            ]
        )
        for item in resultados:
            writer.writerow(
                [
                    item["faixa"],
                    round(item["lambda_por_minuto"], 4),
                    round(item["clientes_por_hora"], 2),
                    round(item["utilizacao"], 4),
                    round(item["tempo_medio_espera"], 4),
                    round(item["tempo_medio_total"], 4),
                    round(item["maior_espera"], 4),
                    round(item["clientes_simultaneos_estimados"], 2),
                ]
            )


def exibir_resumo(tempo_medio_servico, cenario_saudavel, cenario_critico, melhor_faixa, pior_faixa):
    print("\n--- RESUMO DA ANÁLISE ---")
    print(f"Tempo médio do requerimento de histórico escolar: {tempo_medio_servico:.3f} min")

    if cenario_saudavel["clientes_por_hora"] > 0:
        print(
            "Capacidade recomendada antes de degradar: "
            f"{cenario_saudavel['clientes_por_hora']:.0f} clientes/hora "
            f"(aprox. {cenario_saudavel['clientes_simultaneos_estimados']:.1f} clientes simultâneos)"
        )
        print(
            "Tempo médio total nesse limite saudável: "
            f"{cenario_saudavel['tempo_medio_total']:.3f} min"
        )
    else:
        print("Nenhum cenário saudável foi encontrado antes do primeiro ponto crítico simulado.")

    if cenario_critico is not None:
        print(
            "Faixa em que o sistema começa a ficar lento: "
            f"{cenario_critico['clientes_por_hora']:.0f} clientes/hora "
            f"com tempo médio total de {cenario_critico['tempo_medio_total']:.3f} min"
        )
    else:
        print("Nenhum cenário crítico foi alcançado dentro da faixa simulada.")

    print(
        "Melhor horário estimado para acessar a plataforma: "
        f"{melhor_faixa['faixa']} "
        f"(tempo médio total de {melhor_faixa['tempo_medio_total']:.3f} min)"
    )
    print(
        "Pior horário estimado: "
        f"{pior_faixa['faixa']} "
        f"(tempo médio total de {pior_faixa['tempo_medio_total']:.3f} min)"
    )
    print(
        "\nObservação: o melhor e o pior horário dependem do perfil de demanda "
        "estimado no código e podem ser ajustados se você tiver dados reais."
    )


def gerar_resumo_resultados(tempo_medio_servico, cenario_saudavel, cenario_critico, melhor_faixa, pior_faixa):
    if cenario_saudavel["clientes_por_hora"] > 0:
        capacidade_recomendada = {
            "clientes_por_hora": round(cenario_saudavel["clientes_por_hora"], 2),
            "clientes_simultaneos_estimados": round(
                cenario_saudavel["clientes_simultaneos_estimados"], 2
            ),
            "tempo_medio_total": round(cenario_saudavel["tempo_medio_total"], 4),
        }
    else:
        capacidade_recomendada = None

    inicio_lentidao = None
    if cenario_critico is not None:
        inicio_lentidao = {
            "clientes_por_hora": round(cenario_critico["clientes_por_hora"], 2),
            "tempo_medio_total": round(cenario_critico["tempo_medio_total"], 4),
        }

    return {
        "tempo_medio_servico_minutos": round(tempo_medio_servico, 4),
        "capacidade_recomendada": capacidade_recomendada,
        "inicio_lentidao": inicio_lentidao,
        "melhor_horario": {
            "faixa": melhor_faixa["faixa"],
            "tempo_medio_total": round(melhor_faixa["tempo_medio_total"], 4),
        },
        "pior_horario": {
            "faixa": pior_faixa["faixa"],
            "tempo_medio_total": round(pior_faixa["tempo_medio_total"], 4),
        },
    }


def executar_analise(usar_selenium=True):
    tempo_medio_real = FALLBACK_TEMPO_MEDIO_MINUTOS

    if usar_selenium:
        usuario = config("usuario")
        senha = config("senha")

        try:
            tempo_medio_real = medir_tempo_real_selenium(usuario, senha)
        except Exception as e:
            print(f"Falha ao medir via Selenium: {e}")
            tempo_medio_real = FALLBACK_TEMPO_MEDIO_MINUTOS
            print(f"Usando fallback de {tempo_medio_real:.1f} min para continuar a análise.")

    (
        cenario_saudavel,
        cenario_critico,
        resultados_capacidade,
        registros_cenario_saudavel,
        registros_cenario_critico,
    ) = analisar_capacidade(tempo_medio_real)
    melhor_faixa, pior_faixa, resultados_horarios = analisar_melhor_horario(tempo_medio_real)

    if registros_cenario_saudavel is not None:
        salvar_csv_detalhado(registros_cenario_saudavel, ARQUIVO_SIMULACAO)
        origem_registros = "ultimo_cenario_saudavel"
    elif registros_cenario_critico is not None:
        salvar_csv_detalhado(registros_cenario_critico, ARQUIVO_SIMULACAO)
        origem_registros = "primeiro_cenario_critico"
    else:
        origem_registros = None

    salvar_csv_analise_capacidade(resultados_capacidade, ARQUIVO_CAPACIDADE)
    salvar_csv_horarios(resultados_horarios, ARQUIVO_HORARIOS)

    resumo = gerar_resumo_resultados(
        tempo_medio_servico=tempo_medio_real,
        cenario_saudavel=cenario_saudavel,
        cenario_critico=cenario_critico,
        melhor_faixa=melhor_faixa,
        pior_faixa=pior_faixa,
    )

    return {
        "parametros": {
            "clientes_por_cenario": CLIENTES_POR_CENARIO,
            "repeticoes_por_cenario": REPETICOES_POR_CENARIO,
            "multiplicador_lentidao": MULTIPLICADOR_LENTIDAO,
            "taxa_ocupacao_critica": TAXA_OCUPACAO_CRITICA,
            "semente_aleatoria": SEMENTE_ALEATORIA,
            "usar_selenium": usar_selenium,
        },
        "resumo": resumo,
        "metricas": {
            "cenario_saudavel": cenario_saudavel,
            "cenario_critico": cenario_critico,
            "melhor_faixa": melhor_faixa,
            "pior_faixa": pior_faixa,
        },
        "csv": {
            "simulacao_integrada": {
                "arquivo": ARQUIVO_SIMULACAO,
                "origem_registros": origem_registros,
                "registros": (
                    registros_cenario_saudavel
                    if registros_cenario_saudavel is not None
                    else registros_cenario_critico
                ),
            },
            "analise_capacidade": {
                "arquivo": ARQUIVO_CAPACIDADE,
                "registros": resultados_capacidade,
            },
            "analise_horarios": {
                "arquivo": ARQUIVO_HORARIOS,
                "registros": resultados_horarios,
            },
        },
    }


def criar_app():
    app = Flask(__name__)
    frontend_origin = os.getenv("FRONTEND_ORIGIN", DEFAULT_FRONTEND_ORIGIN)
    CORS(app, resources={r"/api/*": {"origins": frontend_origin}})

    def construir_openapi(base_url):
        return {
            "openapi": "3.0.3",
            "info": {
                "title": "API de Simulacao de Capacidade",
                "version": "1.0.0",
                "description": (
                    "API para consultar os resultados da simulacao, incluindo resumo, "
                    "metricas e os dados finais equivalentes aos CSVs em formato JSON."
                ),
            },
            "servers": [{"url": base_url.rstrip("/")}],
            "paths": {
                "/health": {
                    "get": {
                        "summary": "Verifica a saude da API",
                        "responses": {
                            "200": {
                                "description": "API disponivel",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "status": {"type": "string", "example": "ok"},
                                                "frontend_origin": {
                                                    "type": "string",
                                                    "example": "*",
                                                },
                                            },
                                        }
                                    }
                                },
                            }
                        },
                    }
                },
                "/api/simulacao": {
                    "get": {
                        "summary": "Retorna os dados finais da simulacao",
                        "description": (
                            "Executa a analise e retorna o resumo, metricas e os registros "
                            "equivalentes aos CSVs em JSON."
                        ),
                        "parameters": [
                            {
                                "name": "usar_selenium",
                                "in": "query",
                                "required": False,
                                "description": (
                                    "Quando true, tenta medir o tempo real com Selenium antes "
                                    "de rodar a simulacao. Em ambientes de deploy, o normal é false."
                                ),
                                "schema": {
                                    "type": "boolean",
                                    "default": False,
                                },
                            }
                        ],
                        "responses": {
                            "200": {
                                "description": "Simulacao executada com sucesso",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "parametros": {"type": "object"},
                                                "resumo": {"type": "object"},
                                                "metricas": {"type": "object"},
                                                "csv": {"type": "object"},
                                            },
                                        }
                                    }
                                },
                            },
                            "500": {
                                "description": "Erro ao executar a simulacao",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "erro": {"type": "string"},
                                            },
                                        }
                                    }
                                },
                            },
                        },
                    }
                },
                "/openapi.json": {
                    "get": {
                        "summary": "Retorna a especificacao OpenAPI da API",
                        "responses": {
                            "200": {
                                "description": "Especificacao OpenAPI em JSON",
                            }
                        },
                    }
                },
                "/docs": {
                    "get": {
                        "summary": "Abre a interface Swagger UI",
                        "responses": {
                            "200": {
                                "description": "Pagina HTML da documentacao interativa",
                            }
                        },
                    }
                },
            },
        }

    @app.get("/health")
    def health():
        return jsonify({"status": "ok", "frontend_origin": frontend_origin})

    @app.get("/openapi.json")
    def openapi_json():
        return jsonify(construir_openapi(request.url_root))

    @app.get("/docs")
    def swagger_docs():
        html = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <title>Swagger UI</title>
    <link rel="stylesheet" href="{SWAGGER_UI_CSS_URL}">
  </head>
  <body>
    <div id="swagger-ui"></div>
    <script src="{SWAGGER_UI_URL}"></script>
    <script>
      window.ui = SwaggerUIBundle({{
        url: "{request.url_root.rstrip('/')}/openapi.json",
        dom_id: '#swagger-ui'
      }});
    </script>
  </body>
</html>
"""
        return Response(html, mimetype="text/html")

    @app.get("/api/simulacao")
    def obter_simulacao():
        usar_selenium = request.args.get("usar_selenium", "false").lower() == "true"

        try:
            resultado = executar_analise(usar_selenium=usar_selenium)
            return jsonify(resultado)
        except Exception as e:
            return jsonify({"erro": str(e)}), 500

    return app


def main():
    parser = argparse.ArgumentParser(
        description="Executa a simulacao no terminal ou sobe uma API para expor os resultados em JSON."
    )
    parser.add_argument(
        "--modo",
        choices=["cli", "api"],
        default="cli",
        help="Modo de execucao: cli para gerar CSVs e resumo no terminal, api para subir endpoint HTTP.",
    )
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="Host da API no modo api.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=5000,
        help="Porta da API no modo api.",
    )
    args = parser.parse_args()

    if args.modo == "api":
        app.run(host=args.host, port=args.port)
        return

    resultado = executar_analise(usar_selenium=True)

    cenario_saudavel = resultado["metricas"]["cenario_saudavel"]
    cenario_critico = resultado["metricas"]["cenario_critico"]
    melhor_faixa = resultado["metricas"]["melhor_faixa"]
    pior_faixa = resultado["metricas"]["pior_faixa"]
    tempo_medio_real = resultado["resumo"]["tempo_medio_servico_minutos"]

    exibir_resumo(
        tempo_medio_servico=tempo_medio_real,
        cenario_saudavel=cenario_saudavel,
        cenario_critico=cenario_critico,
        melhor_faixa=melhor_faixa,
        pior_faixa=pior_faixa,
    )

    print("\nArquivos gerados:")
    if resultado["csv"]["simulacao_integrada"]["origem_registros"] == "ultimo_cenario_saudavel":
        print("- simulacao_integrada.csv (detalhamento do último cenário saudável)")
    elif resultado["csv"]["simulacao_integrada"]["origem_registros"] == "primeiro_cenario_critico":
        print("- simulacao_integrada.csv (detalhamento do primeiro cenário crítico)")
    print("- analise_capacidade.csv")
    print("- analise_horarios.csv")


app = criar_app()


if __name__ == "__main__":
    main()
