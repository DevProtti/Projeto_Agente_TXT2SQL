import os
import psycopg2
import random
from datetime import datetime, timedelta
from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv())


DB_URI = os.environ.get("DB_URI_COMERCIAL_SCHEMA", "")


def get_connection():
    """Estabelece a conexão com o banco de dados PostgreSQL."""
    try:
        return psycopg2.connect(DB_URI)
    except psycopg2.Error as e:
        print(f"Erro ao conectar ao PostgreSQL: {e}")
        return None

def populate_db(conn):
    """Cria a tabela e popula com dados se estiver vazia."""
    cursor = conn.cursor()
    # Cria a tabela 'produtos' se ela não existir
    
    print("📊 Criando tabela `produtos`...")
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS produtos (
        produto_id INTEGER PRIMARY KEY,
        nome TEXT NOT NULL,
        preco DOUBLE PRECISION NOT NULL
    )
    ''')

    # Cria a tabela 'filiais' se ela não existir
    print("📊 Criando tabela `filiais`...")
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS filiais (
        filial_id INTEGER PRIMARY KEY,
        nome TEXT NOT NULL,
        localizacao TEXT NOT NULL
    )
    ''')

    # Cria a tabela 'vendas' se ela não existir
    print("📊 Criando tabela `vendas`...")
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS vendas (
        venda_id INTEGER PRIMARY KEY,
        produto_id INTEGER,
        filial_id INTEGER,
        quantidade_vendida INTEGER NOT NULL,
        data_venda DATE NOT NULL,
        FOREIGN KEY (produto_id) REFERENCES produtos (produto_id),
        FOREIGN KEY (filial_id) REFERENCES filiais (filial_id)
    )
    ''')
    
    print("✅ Tabelas criadas.\n")
    print("📊 Criando dados de exemplo...")
    produtos = [
        (1, 'Notebook', 3500.00),
        (2, 'Smartphone', 2000.00),
        (3, 'Tablet', 1500.00),
        (4, 'Monitor', 800.00),
        (5, 'Teclado', 150.00)
    ]

    # Em PostgreSQL, utilize %s como placeholder e ON CONFLICT DO NOTHING para ignorar duplicados
    insert_produtos = '''
    INSERT INTO produtos (produto_id, nome, preco) VALUES (%s, %s, %s)
    ON CONFLICT (produto_id) DO NOTHING
    '''
    cursor.executemany(insert_produtos, produtos)

    filiais = [
        (1, 'Filial Centro', 'São Paulo'),
        (2, 'Filial Norte', 'Rio de Janeiro'),
        (3, 'Filial Sul', 'Porto Alegre')
    ]

    insert_filiais = '''
    INSERT INTO filiais (filial_id, nome, localizacao) VALUES (%s, %s, %s)
    ON CONFLICT (filial_id) DO NOTHING
    '''
    cursor.executemany(insert_filiais, filiais)

    vendas = [
        (1, 1, 1, 10, '2023-01-15'),
        (2, 2, 1, 5, '2023-01-16'),
        (3, 3, 2, 7, '2023-01-17'),
        (4, 1, 2, 3, '2023-01-18'),
        (5, 4, 3, 4, '2023-01-19'),
        (6, 5, 3, 20, '2023-01-20'),
        (7, 2, 1, 6, '2023-01-21'),
        (8, 3, 2, 8, '2023-01-22'),
        (9, 4, 3, 2, '2023-01-23'),
        (10, 5, 1, 15, '2023-01-24')
    ]

    insert_vendas = '''
    INSERT INTO vendas (venda_id, produto_id, filial_id, quantidade_vendida, data_venda)
    VALUES (%s, %s, %s, %s, %s)
    ON CONFLICT (venda_id) DO NOTHING
    '''
    cursor.executemany(insert_vendas, vendas)

    conn.commit()

    print("✅ Dados inseridos ou ignorados se já existentes.")



if __name__ == "__main__":
    conn = get_connection()

    if conn:
        print("\nConexão Aberta.\n")
        populate_db(conn)
        conn.close()
        print("\nConexão fechada.")