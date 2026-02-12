# vrfc.py

import pandas as pd
import requests
from bs4 import BeautifulSoup
import io
import os
from datetime import datetime
import unicodedata
import config
import time

# --- CONFIGURAÇÕES ---
# É uma boa prática manter as configurações separadas.
PLT1_LOGIN_URL = "https://sisbuffet.com.br/login"
# URL de exportação com placeholder para a data de início do filtro.
PLT1_EXPORT_URL_TEMPLATE = "https://sisbuffet.com.br/admin/calendario/festas/eventos/cadastrados?advanced-search=true&filtro=%7B%22empresa%22%3A%5B%5D%2C%22status%22%3A1%7D&grid=EventosCadastrados&search%5B%5D%5Bcliente%5D=&search%5B%5D%5Bstatus_festa%5D=&search%5B%5D%5Bpacote_desc%5D=&search%5B%5D%5Bpossui_permuta%5D=&search%5B%5D%5Bdata_ini_cmpt%5D%5Bfrom%5D={data_filtro}&search%5B%5D%5Bdata_ini_cmpt%5D%5Bto%5D=&search%5B%5D%5Bvalor%5D%5Bfrom%5D=&search%5B%5D%5Bvalor%5D%5Bto%5D=&search%5B%5D%5Bvalor_desconto%5D%5Bfrom%5D=&search%5B%5D%5Bvalor_desconto%5D%5Bto%5D=&search%5B%5D%5Bvalor_pago%5D%5Bfrom%5D=&search%5B%5D%5Bvalor_pago%5D%5Bto%5D=&search%5B%5D%5Bsaldo%5D%5Bfrom%5D=&search%5B%5D%5Bsaldo%5D%5Bto%5D=&search%5B%5D%5Bresponsavel%5D=&search%5B%5D%5Bcomo_conheceu%5D=&search%5B%5D%5Bcreated_at%5D%5Bfrom%5D=&search%5B%5D%5Bcreated_at%5D%5Bto%5D=&search%5B%5D%5Btotal_convidados%5D%5Bfrom%5D=&search%5B%5D%5Btotal_convidados%5D%5Bto%5D="

PLT2_LOGIN_URL = "http://www.idvipformaturas.com.br/sistema/index.asp"
PLT2_LOGIN_ACTION_URL = "http://www.idvipformaturas.com.br/sistema/_principal.asp?log=1"
PLT2_SEARCH_URL = "http://www.idvipformaturas.com.br/sistema/_principal.asp?idmenu=12&acao=busca"

OUTPUT_CSV_CRIAR = os.path.join(os.getcwd(), "contratos_para_criar.csv")
OUTPUT_CSV_VERIFICAR = os.path.join(os.getcwd(), "contratos_para_verificar.csv")

# --- FUNÇÕES AUXILIARES ---

def normalize_text(text):
    """Remove acentos, converte para minúsculas e remove espaços extras para uma comparação robusta."""
    if not isinstance(text, str):
        return ""
    # Forma de Decomposição de Compatibilidade Canônica (NFD) para separar letras de acentos
    nfkd_form = unicodedata.normalize('NFD', text)
    # Remove os caracteres de combinação (acentos)
    only_ascii = "".join([c for c in nfkd_form if not unicodedata.combining(c)])
    return only_ascii.lower().strip()

# --- FUNÇÕES PLATAFORMA 1 (Sis Buffet) ---

def login_plt1(session):
    """Efetua o login na plataforma 1 usando requests."""
    print("Efetuando login na Plataforma 1 (Sis Buffet)...")
    
    # 1. Obter a página de login para pegar o _token
    try:
        response = session.get(PLT1_LOGIN_URL, timeout=30)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        print(f"Erro ao acessar a página de login da PLT1: {e}")
        raise

    # 2. Extrair o _token do HTML
    soup = BeautifulSoup(response.text, 'html.parser')
    token_element = soup.find('input', {'name': '_token'})
    if not token_element:
        raise ValueError("Não foi possível encontrar o _token na página de login da PLT1.")
    token = token_element['value']
    print("Token CSRF encontrado.")

    # 3. Enviar a requisição de login
    login_data = {
        '_token': token,
        'tenant_chave': config.PLT1_COMPANY_CODE,
        'login': config.PLT1_USER,
        'password': config.PLT1_PASS,
        'remember': 'on'
    }
    
    try:
        response = session.post(PLT1_LOGIN_URL, data=login_data, timeout=30)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        print(f"Erro ao efetuar login na PLT1: {e}")
        raise

    # 4. Verificar se o login foi bem-sucedido (ex: fomos redirecionados)
    if response.url == PLT1_LOGIN_URL:
        # Se ainda estamos na página de login, algo deu errado
        raise Exception("Falha no login da PLT1. Verifique as credenciais ou o site pode ter mudado.")
    
    print("Login na PLT1 efetuado com sucesso.")

def exportar_e_ler_contratos_plt1(session):
    """Baixa o CSV de contratos da PLT1 e o lê com pandas."""
    print("Iniciando exportação de contratos da PLT1...")

    data_hoje_formatada = "15/10/2025" # Data definida temporariamente conforme solicitado.
    data_hoje_encoded = data_hoje_formatada.replace('/', '%2F')
    
    # A URL de exportação é a mesma de busca, mas com o parâmetro 'export=csv'
    url_base = PLT1_EXPORT_URL_TEMPLATE.format(data_filtro=data_hoje_encoded)
    url_exportacao = url_base + "&export=csv"
    
    print(f"Buscando CSV de exportação com filtro a partir de: {data_hoje_formatada}")
    
    try:
        response = session.get(url_exportacao, timeout=120) # Timeout maior para a geração do CSV
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        print(f"Erro ao baixar o CSV da PLT1: {e}")
        raise

    # O conteúdo da resposta (response.text) é o próprio CSV.
    # Usamos io.StringIO para que o pandas possa lê-lo como se fosse um arquivo.
    csv_data = io.StringIO(response.text)
    df = pd.read_csv(csv_data)

    print("Download e leitura do CSV concluídos.")

    colunas_necessarias = {
        'Data Evento': 'data_evento',
        'Cliente': 'nome_cliente',
        'Empresa': 'casa_evento'
    }

    # Limpa as colunas 'Cliente' e 'Empresa' para extrair apenas o nome.
    # Ex: "112 - NOME DO CLIENTE 123.456..." se torna "NOME DO CLIENTE"
    # O regex foi ajustado para capturar letras maiúsculas e minúsculas, tornando a extração mais robusta.
    df['Cliente'] = df['Cliente'].str.extract(r'-\s*([a-zA-ZÀ-ÿ\s]+)', expand=False).str.strip()
    df['Empresa'] = df['Empresa'].str.extract(r'-\s*([a-zA-ZÀ-ÿ\s]+)', expand=False).str.strip()

    df_contratos_plt1 = df[list(colunas_necessarias.keys())].rename(columns=colunas_necessarias)
    
    # Normaliza a coluna de data para garantir o formato consistente (dd/mm/YYYY)
    df_contratos_plt1['data_evento'] = pd.to_datetime(df_contratos_plt1['data_evento'], dayfirst=True).dt.strftime('%d/%m/%Y')

    # Remove os contratos marcados como "CANCELADO"
    total_antes = len(df_contratos_plt1)
    df_contratos_plt1 = df_contratos_plt1[df_contratos_plt1['nome_cliente'].str.upper() != 'CANCELADO']
    total_depois = len(df_contratos_plt1)
    if total_antes > total_depois:
        print(f"Removidos {total_antes - total_depois} contratos cancelados.")

    print(f"Encontrados {len(df_contratos_plt1)} contratos na PLT1.")

    return df_contratos_plt1

# --- FUNÇÕES PLATAFORMA 2 (IDVip) ---

def get_form_inputs(soup):
    """
    Extrai os inputs de um formulário que seriam enviados por um navegador em seu estado padrão.
    Isso evita incluir campos de radio/checkbox não marcados, que era a causa do erro.
    """
    inputs = {}
    # O formulário principal na página de busca é 'frmprincipal'
    form = soup.find('form', {'name': 'frmprincipal'})
    if not form:
        return inputs

    for tag in form.find_all(['input', 'select']):
        name = tag.get('name')
        if not name:
            continue

        tag_type = tag.get('type')

        # Inputs de texto, senha, ocultos, etc., são incluídos com seu valor.
        if tag.name == 'input' and tag_type not in ['checkbox', 'radio']:
            inputs[name] = tag.get('value', '')
        # Checkboxes e radios só são incluídos se estiverem marcados ('checked').
        elif tag.name == 'input' and tag_type in ['checkbox', 'radio'] and tag.has_attr('checked'):
            inputs[name] = tag.get('value', '')
        # Selects: usa a opção marcada como 'selected', ou a primeira se nenhuma estiver.
        elif tag.name == 'select':
            selected_option = tag.find('option', selected=True)
            if selected_option:
                inputs[name] = selected_option.get('value', '')
            else:
                # Navegadores geralmente enviam o valor da primeira opção se nenhuma for 'selected'.
                first_option = tag.find('option')
                if first_option:
                    inputs[name] = first_option.get('value', '')
    return inputs

def login_plt2(session):
    """Efetua o login na plataforma 2 usando requests e retorna o objeto de resposta."""
    print("Efetuando login na Plataforma 2 (IDVip)...")
    
    login_data = {
        'biologin': config.PLT2_USER,
        'biosenha': config.PLT2_PASS,
        'bioenviar': 'Entrar'
    }
    
    try:
        # O HTML do formulário indica action="#", então o POST deve ser para a própria URL de login.
        response = session.post(PLT2_LOGIN_URL, data=login_data, timeout=60, headers={'Referer': PLT2_LOGIN_URL})
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        print(f"Erro ao efetuar login na PLT2: {e}")
        raise

    # Se o login for bem-sucedido, seremos redirecionados. Se ainda estivermos na página de login, falhou.
    if response.url == PLT2_LOGIN_URL or "Login ou Senha inválido" in response.text:
        raise Exception("Falha no login da PLT2. Verifique as credenciais ou o site pode ter mudado.")
    
    print("Login na PLT2 efetuado com sucesso.")
    return response

def verificar_contratos_em_plt2(session, df_contratos_plt1):
    """Verifica cada contrato da PLT1 na PLT2 usando requests, mantendo o estado do formulário."""
    print("Iniciando verificação de contratos na PLT2 (via POST)...")
    lista_para_criar = []
    lista_para_verificar = []

    df_contratos_plt1['data_evento_dt'] = pd.to_datetime(df_contratos_plt1['data_evento'], format='%d/%m/%Y')

    for name, group in df_contratos_plt1.groupby([df_contratos_plt1['data_evento_dt'].dt.year, df_contratos_plt1['data_evento_dt'].dt.month]):
        ano, mes = name
        mes_ano_busca = f"{mes:02d}/{ano}"
        print(f"\nBuscando contratos em PLT2 para {mes_ano_busca}...")

        try:
            print("  - Obtendo formulário de busca da PLT2 para capturar estado...")
            response = session.get(PLT2_SEARCH_URL, timeout=60)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, 'html.parser')

            if soup.find('input', {'name': 'biologin'}):
                print("  - Sessão na PLT2 expirou. Tentando fazer login novamente...")
                login_plt2(session)
                print("  - Re-obtendo formulário de busca...")
                response = session.get(PLT2_SEARCH_URL, timeout=60)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, 'html.parser')
                if soup.find('input', {'name': 'biologin'}):
                    raise Exception("Não foi possível reestabelecer a sessão na PLT2.")

            payload = get_form_inputs(soup)

            mes_str, ano_str = mes_ano_busca.split('/')
            payload['meseventoprincipal'] = mes_str
            payload['anoeventoprincipal'] = ano_str
            payload['buscartodasempresas'] = '1'
            payload['buscar'] = 'Buscar'

            print(f"  - Enviando busca para {mes_ano_busca} com formulário completo...")
            response = session.post(PLT2_SEARCH_URL, data=payload, timeout=120, headers={'Referer': PLT2_SEARCH_URL})
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            contratos_encontrados_plt2 = []
            table = soup.find('table', {'cellpadding': '0', 'cellspacing': '0', 'border': '1'})
            
            if not table:
                if "Nenhum cliente encontrado!" in response.text:
                    print(f"  - Nenhum contrato encontrado na PLT2 para {mes_ano_busca}.")
                else:
                    print(f"  - ERRO: A página de resultados para {mes_ano_busca} não contém a tabela esperada.")
            else:
                linhas_tabela = table.find_all('tr', {'bgcolor': 'cccccc'})
                print(f"  - Encontradas {len(linhas_tabela)} linhas de contrato na página.")

                for linha in linhas_tabela:
                    cols = linha.find_all('td')
                    if len(cols) < 8: continue

                    nome_completo_plt2 = cols[0].get_text(strip=True)
                    cliente_plt2 = nome_completo_plt2.split(' - ', 1)[1].replace('\xa0', '').strip() if ' - ' in nome_completo_plt2 else nome_completo_plt2.strip()
                    casa_evento_plt2 = cols[4].get_text(strip=True)
                    data_plt2_text = cols[7].get_text(strip=True)
                    
                    try:
                        data_plt2 = pd.to_datetime(data_plt2_text, dayfirst=True).strftime('%d/%m/%Y')
                    except (ValueError, TypeError):
                        data_plt2 = data_plt2_text
                        print(f"  - Aviso: Não foi possível normalizar a data '{data_plt2_text}' da PLT2.")

                    contratos_encontrados_plt2.append({
                        "data_evento": data_plt2,
                        "nome_cliente": cliente_plt2,
                        "casa_evento": casa_evento_plt2
                    })

        except requests.exceptions.RequestException as e:
            print(f"  - ERRO de rede ao processar {mes_ano_busca}: {e}")
            continue
        except Exception as e:
            print(f"  - ERRO inesperado ao processar {mes_ano_busca}: {e}")
            continue

        # Agora, compara os contratos do grupo (daquele mês/ano) com os encontrados na PLT2
        for _, contrato_plt1 in group.iterrows():
            encontrado = False
            for contrato_plt2 in contratos_encontrados_plt2:
                nome_plt1_norm = normalize_text(contrato_plt1['nome_cliente'])
                nome_plt2_norm = normalize_text(contrato_plt2['nome_cliente'])
                if (contrato_plt1['data_evento'] == contrato_plt2['data_evento'] and
                    (nome_plt1_norm in nome_plt2_norm or nome_plt2_norm in nome_plt1_norm)):
                    encontrado = True
                    # TODO: Implementar a verificação de dados (se estão iguais)
                    # if not dados_sao_iguais(contrato_plt1, contrato_plt2):
                    #     print(f"DIVERGÊNCIA: {contrato_plt1['nome_cliente']}")
                    #     lista_para_verificar.append({'plt1': contrato_plt1, 'plt2': contrato_plt2})
                    break
            
            if not encontrado:
                print(f"NÃO ENCONTRADO na PLT2: {contrato_plt1['nome_cliente']} em {contrato_plt1['data_evento']}")
                lista_para_criar.append(contrato_plt1.to_dict())

    return lista_para_criar, lista_para_verificar

# --- FUNÇÃO PRINCIPAL ---

def main():
    """Função principal que orquestra todo o processo."""
    session_plt1 = None
    session_plt2 = None
    try:
        # --- Etapa 1: Processar Plataforma 1 ---
        session_plt1 = requests.Session()
        session_plt1.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })
        login_plt1(session_plt1)
        df_contratos_plt1 = exportar_e_ler_contratos_plt1(session_plt1)

        # --- Etapa 2: Processar Plataforma 2 e Comparar ---
        session_plt2 = requests.Session()
        session_plt2.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })
        login_plt2(session_plt2)
        contratos_para_criar, contratos_para_verificar = verificar_contratos_em_plt2(session_plt2, df_contratos_plt1)

        # --- Etapa 3: Gerar Relatórios ---
        if contratos_para_criar:
            print(f"\nGerando CSV com {len(contratos_para_criar)} contratos para CRIAR...")
            df_criar = pd.DataFrame(contratos_para_criar)
            # Remove colunas auxiliares antes de salvar
            df_criar = df_criar.drop(columns=['data_evento_dt'], errors='ignore')
            df_criar.to_csv(OUTPUT_CSV_CRIAR, index=False, encoding='utf-8-sig')
            print(f"Arquivo '{OUTPUT_CSV_CRIAR}' gerado com sucesso.")
        else:
            print("\nNenhum contrato novo para criar.")

        if contratos_para_verificar:
            print(f"\nGerando CSV com {len(contratos_para_verificar)} contratos para VERIFICAR...")
            # A lógica para salvar a lista de verificação pode ser mais complexa
            # Aqui, apenas salvamos os dados da PLT1 para simplificar
            df_verificar_plt1 = pd.DataFrame([item['plt1'] for item in contratos_para_verificar])
            df_verificar_plt1.to_csv(OUTPUT_CSV_VERIFICAR, index=False, encoding='utf-8-sig')
            print(f"Arquivo '{OUTPUT_CSV_VERIFICAR}' gerado com sucesso.")
        else:
            print("\nNenhuma divergência encontrada nos contratos existentes.")

        print("\nProcesso finalizado!")

    except Exception as e:
        print(f"\nOcorreu um erro: {e}")
    finally:
        if session_plt1:
            session_plt1.close()
        if session_plt2:
            session_plt2.close()
        print("Sessões fechadas.")

if __name__ == "__main__":
    main()