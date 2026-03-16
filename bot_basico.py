import pandas as pd
from playwright.sync_api import sync_playwright
import time

# ==========================================
# CONFIGURAÇÕES (DIRETO NO CÓDIGO)
# ==========================================
NUMERO_BOT = '+14155238886' # <-- COLOQUE O NÚMERO REAL DO BOT AQUI
DIRETORIO_SESSAO = './sessao_whatsapp'
ARQUIVO_EXCEL = 'clientes.xlsx'

def main():
    print(f"Lendo a base de dados: {ARQUIVO_EXCEL}...")
    try:
        df = pd.read_excel(ARQUIVO_EXCEL, engine='openpyxl')
        print(f"Sucesso! Encontrei {len(df)} linha(s) na planilha.")
        
        if len(df) == 0:
            print("Aviso: A planilha está vazia.")
            return
            
    except Exception as e:
        print(f"Erro ao ler o Excel: {e}")
        return

    print("Iniciando o Playwright...")
    
    with sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(
            user_data_dir=DIRETORIO_SESSAO,
            headless=False,
            viewport={'width': 1080, 'height': 720}
        )
        
        page = browser.new_page()

        print("Acessando o WhatsApp Web...")
        page.goto('https://web.whatsapp.com/')
        
        print("Aguardando login...")
        page.wait_for_selector('div[contenteditable="true"][data-tab="3"]', timeout=60000)
        print("Login confirmado!")

        print(f"Abrindo conversa com o número {NUMERO_BOT}...")
        page.goto(f'https://web.whatsapp.com/send?phone={NUMERO_BOT}')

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
            cnpj = str(row['CNPJ']).strip() 
            
            if cnpj == 'nan' or not cnpj:
                continue
                
            print(f"\nProcessando cliente: {cnpj}")
            
            # 1. Pega o texto da última mensagem recebida ANTES de mandar o "Oi"
            # Usamos try/except caso seja uma conversa 100% virgem (sem histórico)
            try:
                textos_antes = mensagens_recebidas.all_inner_texts()
                ultimo_texto_antes = textos_antes[-1] if len(textos_antes) > 0 else ""
            except:
                ultimo_texto_antes = ""

            # 2. Envia o "Oi"
            print("Enviando 'Oi'...")
            caixa_texto.click()
            caixa_texto.fill("Oi")
            page.keyboard.press('Enter')
            
            # 3. Loop de espera blindado
            print("Aguardando o bot responder...")
            respondeu = False
            
            for _ in range(30):
                try:
                    textos_agora = mensagens_recebidas.all_inner_texts()
                    ultimo_texto_agora = textos_agora[-1] if len(textos_agora) > 0 else ""
                    
                    # A mágica acontece aqui: Se a última mensagem mudou, o bot respondeu!
                    if ultimo_texto_agora != ultimo_texto_antes and ultimo_texto_agora != "":
                        respondeu = True
                        break
                except:
                    pass # Ignora erros de leitura temporários durante o re-render da tela
                
                time.sleep(1) 
                
            if not respondeu:
                print("O bot da operadora não respondeu a tempo. Pulando para o próximo...")
                continue 
                
            print("Resposta detectada! Enviando o CNPJ...")
            time.sleep(2) # Pausa humana para a animação do WhatsApp estabilizar
            
            # 4. Envia o CNPJ
            caixa_texto.click()
            caixa_texto.fill(cnpj)
            page.keyboard.press('Enter')
            
            print(f"CNPJ {cnpj} enviado com sucesso!")
            
            time.sleep(8) # Pausa antes do próximo cliente da planilha
            
        print("\n--- ROTINA FINALIZADA ---")
        input("Pressione ENTER aqui no terminal para fechar o navegador...")
        browser.close()

if __name__ == "__main__":
    main()