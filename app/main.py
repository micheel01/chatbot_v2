import pandas as pd
from dotenv import load_dotenv
import os
from playwright.sync_api import sync_playwright
import time
from typing import Optional

load_dotenv()

ARQUIVO_EXCEL = os.getenv("ARQUIVO_EXCEL")
DIRETORIO_SESSAO = os.getenv("DIRETORIO_SESSAO")
NUMERO_BOT = os.getenv("NUMERO_BOT")
ARQUIVO_SAIDA = os.getenv("ARQUIVO_SAIDA", "data/resultados.xlsx")
TEMPO_ESPERA_OI = int(os.getenv("TEMPO_ESPERA_OI", "30"))
TEMPO_ESPERA_CNPJ = int(os.getenv("TEMPO_ESPERA_CNPJ", "60"))
TEMPO_ENTRE_CLIENTES = int(os.getenv("TEMPO_ENTRE_CLIENTES", "8"))

# Script
def validar_env():
    variaveis = {
        "ARQUIVO_EXCEL": ARQUIVO_EXCEL,
        "DIRETORIO_SESSAO": DIRETORIO_SESSAO,
        "NUMERO_BOT": NUMERO_BOT
    }

    for nome, valor in variaveis.items():
        if not valor:
            raise ValueError(f"Variável de ambiente {nome} não definida.")

    # Garante que tipo não seja `None` para a API do Playwright
    if DIRETORIO_SESSAO is None:
        raise ValueError("DIRETORIO_SESSAO não definida (None).")

    # Normaliza o caminho para ser sempre string
    if not isinstance(DIRETORIO_SESSAO, str):
        raise TypeError("DIRETORIO_SESSAO deve ser uma string de caminho.")

    if not DIRETORIO_SESSAO.strip():
        raise ValueError("DIRETORIO_SESSAO não pode ser vazia.")

def limpar_cnpj(valor) -> Optional[str]:
    if pd.isna(valor):
        return None

    cnpj = str(valor).strip()
    if not cnpj or cnpj.lower() == "nan":
        return None

    # Mantém apenas dígitos (evita .0, espaços e pontuação)
    apenas_digitos = "".join(ch for ch in cnpj if ch.isdigit())
    return apenas_digitos if apenas_digitos else None

def obter_ultimo_texto(mensagens_recebidas) -> str:
    try:
        textos = mensagens_recebidas.all_inner_texts()
        return textos[-1].strip() if len(textos) > 0 else ""
    except:
        return ""

def esperar_nova_resposta(mensagens_recebidas, ultimo_texto_antes: str, timeout_s: int) -> Optional[str]:
    inicio = time.time()

    while time.time() - inicio < timeout_s:
        try:
            textos = mensagens_recebidas.all_inner_texts()
            ultimo_texto_agora = textos[-1].strip() if len(textos) > 0 else ""

            if ultimo_texto_agora and ultimo_texto_agora != ultimo_texto_antes:
                return ultimo_texto_agora
        except:
            pass

        time.sleep(1)

    return None

def main():
    validar_env()

    print(f"Lendo a base de dados: {ARQUIVO_EXCEL}...") # type: ignore
    try:
        df = pd.read_excel(ARQUIVO_EXCEL, engine='openpyxl', dtype={"CNPJ": str})
        print(f"Sucesso! Encontrei {len(df)} linha(s) na planilha.")

        if len(df) == 0:
            print("Aviso: A planilha está vazia.")
            return

    except Exception as e:
        print(f"Erro ao ler o Excel: {e}")
        return

    print("Iniciando o Playwright...")

    with sync_playwright() as p:
        # `validar_env()` já garante que não é None e que não está vazio.
        session_dir = str(DIRETORIO_SESSAO)

        os.makedirs(session_dir, exist_ok=True)

        browser = p.chromium.launch_persistent_context(
            user_data_dir=session_dir,
            headless=False,
            viewport={'width': 1080, 'height': 720}
        )

        page = browser.new_page()

        print("Acessando o WhatsApp Web...")
        page.goto('https://web.whatsapp.com/')

        print("Aguardando login...")
        page.wait_for_selector('div[contenteditable="true"][data-tab="3"]', timeout=60000)
        print("Login confirmado!")

        numero_bot_url = "".join(ch for ch in str(NUMERO_BOT) if ch.isdigit())
        if not numero_bot_url:
            raise ValueError("NUMERO_BOT inválido. Informe apenas dígitos com DDI.")

        print(f"Abrindo conversa com o número {NUMERO_BOT}...")
        page.goto(f'https://web.whatsapp.com/send?phone={numero_bot_url}')

        print("Aguardando a caixa de texto carregar...")
        try:
            caixa_texto = page.wait_for_selector('div[contenteditable="true"][data-tab="10"]', timeout=15000)
        except:
            caixa_texto = page.wait_for_selector('div[title="Digite uma mensagem"]', timeout=15000)

        time.sleep(2)

        print("\n--- INICIANDO FLUXO DE ATENDIMENTO ---")

        # O locator focado APENAS em mensagens recebidas (o Facebook usa 'false_' para isso)
        mensagens_recebidas = page.locator('div[data-id^="false_"]')

        for index, row in df.iterrows():
            cnpj = limpar_cnpj(row.get('CNPJ'))

            if not cnpj:
                continue

            print(f"\nProcessando cliente: {cnpj}")

            # 2. Envia o "Oi"
            ultimo_texto_antes_oi = obter_ultimo_texto(mensagens_recebidas)
            print("Enviando 'Oi'...")
            caixa_texto.click()
            caixa_texto.fill("Oi")
            page.keyboard.press('Enter')

            # 3. Loop de espera blindado
            print("Aguardando o bot responder ao 'Oi'...")
            resposta_oi = esperar_nova_resposta(mensagens_recebidas, ultimo_texto_antes_oi, TEMPO_ESPERA_OI)

            if not resposta_oi:
                print("O bot da operadora não respondeu a tempo. Pulando para o próximo...")
                df.loc[index, "STATUS"] = "SEM_RESPOSTA_OI"
                continue

            print(f"Resposta detectada ao 'Oi': {resposta_oi}")
            df.loc[index, "RESPOSTA_OI"] = resposta_oi

            print("Enviando o CNPJ...")
            time.sleep(2) # Pausa humana para a animação do WhatsApp estabilizar

            # 4. Envia o CNPJ
            ultimo_texto_antes_cnpj = obter_ultimo_texto(mensagens_recebidas)
            caixa_texto.click()
            caixa_texto.fill(cnpj)
            page.keyboard.press('Enter')

            print(f"CNPJ {cnpj} enviado com sucesso!")

            print("Aguardando resposta ao CNPJ...")
            resposta_cnpj = esperar_nova_resposta(mensagens_recebidas, ultimo_texto_antes_cnpj, TEMPO_ESPERA_CNPJ)

            if resposta_cnpj:
                print(f"Resposta do bot para {cnpj}: {resposta_cnpj}")
                df.loc[index, "RESPOSTA_CNPJ"] = resposta_cnpj
                df.loc[index, "STATUS"] = "OK"
            else:
                print("Sem resposta ao CNPJ dentro do tempo limite.")
                df.loc[index, "STATUS"] = "SEM_RESPOSTA_CNPJ"

            time.sleep(TEMPO_ENTRE_CLIENTES) # Pausa antes do próximo cliente da planilha

        print("\n--- ROTINA FINALIZADA ---")
        print(f"Salvando resultados em {ARQUIVO_SAIDA}...")
        try:
            df.to_excel(ARQUIVO_SAIDA, index=False)
            print("Arquivo salvo com sucesso.")
        except Exception as e:
            print(f"Falha ao salvar o arquivo de saída: {e}")

        input("Pressione ENTER aqui no terminal para fechar o navegador...")
        browser.close()

if __name__ == "__main__":
    main()
