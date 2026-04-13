import pandas as pd
import numpy as np
import sqlite3
import os
import matplotlib.pyplot as plt
import seaborn as sns

sns.set_theme(style="whitegrid")

class OlistAnalyticsPipeline:
    def __init__(self, db_name='../Data/olistbr_brazilian-ecommerce.db'):
        self.db_name = db_name
        self.conn = sqlite3.connect(self.db_name)

    def processar_dados(self):
        tables = {
            '../Data/olist_customers_dataset': 'customers',
            '../Data/olist_geolocation_dataset': 'geolocation',
            '../Data/olist_order_items_dataset': 'items',
            '../Data/olist_order_payments_dataset': 'payments',
            '../Data/olist_order_reviews_dataset': 'reviews',
            '../Data/olist_orders_dataset' : 'orders',
            '../Data/olist_products_dataset' : 'products',
            '../Data/olist_sellers_dataset' : 'sellers',
            '../Data/product_category_name_translation' : 'product_name'
        }
        
        for arq, tab in tables.items():
            df = pd.read_csv(f"{arq}.csv")
            df.columns = [c.lower() for c in df.columns]

            valores_preenchimento = {}
            for col in df.columns:
                if df[col].dtype in [np.float64, np.int64]:
                    valores_preenchimento[col] = 0
                else:
                    valores_preenchimento[col] = "N/A"
            df = df.fillna(value=valores_preenchimento)
            
            df.to_sql(tab, self.conn, if_exists='replace', index=False)
        print("Banco de dados atualizado.")
    
    def analiseMesAMes(self):
        query = """
                SELECT STRFTIME('%Y-%m', o.order_purchase_timestamp) AS date,
                    GROUP_CONCAT(DISTINCT o.order_id) AS id,
                    SUM(p.payment_value) AS value
                FROM orders AS o
                JOIN payments AS p
                    ON o.order_id = p.order_id
                GROUP BY date
                ORDER BY date
                """
        df = pd.read_sql(query, self.conn)
        sns.set_theme(style="whitegrid")
        plt.figure(figsize=(18, 7))

        ax = sns.barplot(data=df, x='date', y='value', palette='viridis', hue='date', legend=False)

        plt.title('Evolução do Faturamento Mensal (GMV)', fontsize=22, fontweight='bold', loc='left', pad=30, color='#2C3E50')
        plt.xlabel('Mês de Referência', fontsize=12, fontweight='bold')
        plt.ylabel('Faturamento Total (R$)', fontsize=12, fontweight='bold')

        sns.despine(trim=True, left=True)
        plt.xticks(rotation=45, ha='right')
        
        plt.tight_layout()
        plt.savefig('../Output/faturamento_mensal.png')
        plt.show()

    def rankingAtrasoEntrega(self):
        query = """
                SELECT 
                c.customer_state AS state,
                SUM(CASE 
                    WHEN JULIANDAY(o.order_delivered_customer_date) - JULIANDAY(o.order_estimated_delivery_date) > 0 
                    THEN 1
                    ELSE 0 
                END) AS late
                FROM orders AS o
                JOIN customers AS c 
                    ON o.customer_id = c.customer_id
                WHERE o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL
                GROUP BY state
                ORDER BY late DESC;
                """
        df = pd.read_sql(query, self.conn)

        ranking_atraso = df.groupby('state')['late'].sum().sort_values(ascending=False).reset_index()

        plt.figure(figsize=(12, 8))
        sns.barplot(data=ranking_atraso, x='late', y='state', palette='OrRd_r')


        plt.title('Acúmulo Total de Atrasos por Estado', fontsize=16, fontweight='bold')
        plt.xlabel('Soma de Atrasos (Total Acumulado)', fontsize=12)
        plt.ylabel('Estado (UF)', fontsize=12)
            
        for i, v in enumerate(ranking_atraso['late']):
            plt.text(v + 3, i, str(int(v)), va='center', fontsize=10)

        plt.savefig('../Output/ranking_dias_atraso.png')
        plt.show()

    def analisePrincipioPareto(self):
        query = """
        SELECT 
            COALESCE(p.product_category_name, 'não informado') AS category,
            SUM(i.price + i.freight_value) AS revenue
        FROM products AS p
        JOIN items AS i ON p.product_id = i.product_id
        GROUP BY category
        ORDER BY revenue DESC
        """
        df = pd.read_sql(query, self.conn)


        top_10 = df.head(17).copy()
        o_resto = df.iloc[17:].copy()
        
        linha_outros = pd.DataFrame({
            'category': ['Outros'],
            'revenue': [o_resto['revenue'].sum()]
        })
        
        df = pd.concat([top_10, linha_outros], ignore_index=True)

        total_geral = df['revenue'].sum()
        df['percent_cum'] = (df['revenue'].cumsum() / total_geral) * 100

        fig, ax1 = plt.subplots(figsize=(15, 8))

        cores = sns.color_palette('viridis', 17).as_hex()
        cores.append('#d3d3d3')

        sns.barplot(x='category', y='revenue', data=df, palette=cores, ax=ax1)
        ax1.set_ylabel('Faturamento (R$)', fontsize=12, fontweight='bold')
        ax1.set_xlabel('Categorias', fontsize=12)
        plt.xticks(rotation=45, ha='right')

        ax2 = ax1.twinx()
        ax2.plot(df['category'], df['percent_cum'], color='#e74c3c', marker='o', ms=8, linewidth=2)
        ax2.set_ylabel('Porcentagem Acumulada (%)', fontsize=12, fontweight='bold', color='#e74c3c')
        ax2.tick_params(axis='y', labelcolor='#e74c3c')
        ax2.set_ylim(0, 110)

        ax2.axhline(80, color='#2c3e50', linestyle='--', alpha=0.5)
        ax2.text(0, 82, 'Corte 80%', color='#2c3e50', fontweight='bold')

        plt.title('Pareto de Faturamento', fontsize=18, fontweight='bold', pad=20)
        ax1.grid(axis='y', alpha=0.2)
        
        plt.tight_layout()
        plt.savefig('../Output/pareto_faturamento.png')
        plt.show()

    def densidadeClientes(self):
        query = """
            SELECT 
                c.customer_city AS city,
                COUNT(o.order_id) AS amount
            FROM customers AS c
            JOIN orders AS o ON c.customer_id = o.customer_id
            GROUP BY city
            ORDER BY amount DESC
            LIMIT 15
            """
        df = pd.read_sql(query, self.conn)

        plt.figure(figsize=(12, 8))
        sns.set_theme(style="whitegrid")

        ax = sns.barplot(data=df, x='amount', y='city', palette='flare')

        plt.title('Top 15 Cidades com Maior Volume de Pedidos', fontsize=18, fontweight='bold', pad=20)
        plt.xlabel('Quantidade de Pedidos', fontsize=12)
        plt.ylabel('Cidade', fontsize=12)

        for i in ax.containers:
            ax.bar_label(i, padding=3, fontweight='bold', color='#444444')

        sns.despine(bottom=True, left=True)

        plt.tight_layout()
        plt.savefig('../Output/densidade_cliente_cidade.png')
        plt.show()

    def fechar(self):
        self.conn.close()

if __name__ == "__main__":
    projeto = OlistAnalyticsPipeline()
    try:
        projeto.processar_dados()
        
        projeto.analiseMesAMes()
        projeto.rankingAtrasoEntrega()
        projeto.analisePrincipioPareto()
        projeto.densidadeClientes()
        
    finally:
        projeto.fechar()