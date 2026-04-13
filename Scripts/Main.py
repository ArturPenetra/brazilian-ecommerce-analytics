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

        plt.savefig('../Output/ranking_dias_atraso_absoluto.png')
        plt.show()
        projeto.rankingAtrasoEntregaPercent()

    def rankingAtrasoEntregaPercent(self):
        query = """
                SELECT 
                c.customer_state AS state,
                SUM(CASE 
                    WHEN JULIANDAY(o.order_delivered_customer_date) - JULIANDAY(o.order_estimated_delivery_date) > 0 
                    THEN 1
                    ELSE 0 
                END) AS late,
                COUNT(o.order_id) AS amount
                FROM orders AS o
                JOIN customers AS c 
                    ON o.customer_id = c.customer_id
                WHERE o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL
                GROUP BY state
                ORDER BY late DESC;
                """
        df = pd.read_sql(query, self.conn)
        df['percent'] = (100*df['late'])/df['amount']
        df = df.sort_values('percent', ascending=False)

        sns.set_theme(style="whitegrid")
        plt.figure(figsize=(16, 6))

        ax = sns.barplot(data=df, x='state', y='percent', palette='Reds_r', hue='state', legend=False)

        plt.title('Percentual de Pedidos com Atraso na Entrega por Estado', fontsize=20, fontweight='bold', loc='left', pad=25)
        plt.xlabel('Estado (UF)', fontsize=12)
        plt.ylabel('Percentual de Atraso (%)', fontsize=12)

        for p in ax.patches:
            ax.annotate(f'{p.get_height():.1f}%', 
                        (p.get_x() + p.get_width() / 2., p.get_height()), 
                        ha='center', va='center', 
                        xytext=(0, 8), 
                        textcoords='offset points',
                        fontsize=10, color='#333333')

        sns.despine(left=True)
        plt.savefig('../Output/ranking_dias_atraso_percentual.png')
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

        total_categorias = df['category'].count()
        df['percent_quant'] = (1/total_categorias)*100

        top_10 = df.head(17).copy()
        o_resto = df.iloc[17:].copy()
                
        linha_outros = pd.DataFrame({
            'category': ['Outros'],
            'revenue': [o_resto['revenue'].sum()],
            'percent_quant' : ((total_categorias-17)/total_categorias)*100
        })
        df = pd.concat([top_10, linha_outros], ignore_index=True)

        total_geral = df['revenue'].sum()
        df['percent_cum'] = (df['revenue'].cumsum() / total_geral) * 100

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