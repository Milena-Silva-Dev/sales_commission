# 💼 Gestão de Comissões de Vendas — Odoo 19 Community

![Odoo Version](https://img.shields.io/badge/Odoo-19.0%20Community-875A7B?style=for-the-badge&logo=odoo&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Localization](https://img.shields.io/badge/Localização-Brasil%20(l10n__br)-009C3B?style=for-the-badge)
![License](https://img.shields.io/badge/License-LGPL--3-blue?style=for-the-badge)

Módulo completo de **Gestão, Aprovação Executiva e Fechamento Financeiro de Comissões de Vendas** desenvolvido para **Odoo 19 Community**, com suporte multi-empresa, herança por equipes de vendas, metas progressivas, trava comercial de desconto e integração nativa com o **Contas a Pagar (`account.move`)** na localização brasileira.

---

## ✨ Principais Funcionalidades

### 🎯 Motor de Cálculo & Regras Comerciais
* **Herança por Equipe de Vendas (`crm.team`) e Vendedor:** Vincule planos a equipes inteiras para atribuição automática ou defina planos individuais com prioridade.
* **4 Gatilhos de Elegibilidade:**
  1. Na criação da cotação/pedido (`on_create`)
  2. Na confirmação do Pedido de Venda (`on_order_confirm`)
  3. Na emissão/validação da Fatura do Cliente (`on_invoice_posted`) — com cálculo proporcional ao valor faturado
  4. Na liquidação/pagamento da Fatura do Cliente (`on_invoice_paid`) — com cálculo proporcional ao valor recebido
* **Faixas Progressivas (Meta Mensal):** Acelerador de comissão baseado no faturamento mensal acumulado do vendedor (isolado por empresa).
* **Exceções por Produto ou Categoria:** Regras específicas por item ou hierarquia de categorias (`parent_path`) que sobrepõem a faixa mensal.
* **Trava Comercial de Desconto:** Redutor automático de percentual quando o desconto concedido no item ultrapassa o teto permitido pelo plano.
* **Recálculo Automático via Cron:** Agendador diário que atualiza metas mensais e elegibilidade de comissões em aberto.

### 📊 Painel Executivo — Aprovação da Diretoria
* **4 Cards de KPIs Consolidados:** *Aguardando Aprovação*, *Aprovado (A Pagar)*, *Pago no Mês Atual* e *Faturamento Elegível (Mês)*.
* **Filtros Rápidos e Agrupamento:** Filtros instantâneos por status, **Equipe de Vendas**, **Vendedor** e ordenação agrupada por vendedor.
* **Aprovação em Lote ou Individual:** Aprovação rápida com um clique e estorno controlado antes do fechamento financeiro.

### 💰 Fechamento Mensal (Lote) & Integração Contas a Pagar
* **Pagamento Centralizado por Lote:** Elimina baixas individuais avulsas nos pedidos; toda liquidação passa pelo fechamento mensal consolidado por vendedor e período.
* **Geração Automática de Conta a Pagar (`in_invoice`):** Cria e valida o título no Diário de Compras do Financeiro, preenchendo automaticamente os campos fiscais brasileiros (`l10n_br_document_number` / `l10n_latam_document_number`), dados bancários/PIX do vendedor e anexando o comprovante.
* **Sincronização Real com Baixa Bancária:** O fechamento permanece em **`Fatura Gerada (Aguardando Pgto)`** e os pedidos em **`Aprovada`** até que o Financeiro efetive a baixa no Contas a Pagar — mudando ambos automaticamente para **`Pago`** apenas após a quitação real.
* **Recibo Consolidado em PDF:** Relatório QWeb pronto para impressão e assinatura.

### 🔒 Segurança, Auditoria & Multi-Empresa
* **Multi-Company Isolation:** Regras de registro (`ir.rule`) isolando planos, pedidos e fechamentos por empresa.
* **Bloqueio Pós-Aprovação:** Impede alteração de vendedor, cliente, data, produtos, quantidades, preços ou descontos em pedidos com comissão aprovada ou paga.
* **Trava de Estorno:** Bloqueia cancelamento ou exclusão de lotes vinculados a títulos já conciliados/pagos no Financeiro.

---

## 🔄 Fluxo Operacional

```text
[Pedido de Venda] ──▶ Elegível conforme Gatilho & Meta Mensal (Status: Em Aberto)
        │
        ▼
[Aprovação da Diretoria] ──▶ Conferência no Dashboard Executivo (Status: Aprovada)
        │
        ▼
[Fechamento Mensal (Lote)] ──▶ Gera Conta a Pagar no Financeiro (Status: Fatura Gerada)
        │
        ▼
[Baixa no Contas a Pagar] ──▶ Quitação bancária sincroniza Lote e Pedidos (Status: Pago)
```

---

## 📁 Estrutura do Módulo

```text
sales_commission/
├── __init__.py
├── __manifest__.py
├── data/
│   └── ir_cron_data.xml                # Agendador de recálculo mensal de metas
├── models/
│   ├── __init__.py
│   ├── account_move.py                 # Sincronização de baixa no Contas a Pagar
│   ├── commission_batch.py             # Fechamento Mensal em Lote e geração de Fatura
│   ├── commission_plan.py              # Planos, faixas progressivas e regras por item
│   ├── director_dashboard.py           # Painel Executivo da Diretoria (TransientModel)
│   ├── res_users.py                    # Chave PIX e dados bancários no cadastro do usuário
│   └── sale_order.py                   # Motor de cálculo, travas e KPIs no Pedido de Venda
├── report/
│   └── commission_batch_report.xml     # Recibo PDF consolidado do Fechamento Mensal
├── security/
│   ├── ir.model.access.csv             # Permissões ACL por perfil
│   └── security.xml                    # Regras Multi-Company e controle de acesso
└── views/
    ├── commission_batch_views.xml      # Interface de Fechamento Mensal (Lote)
    ├── commission_views.xml            # Interface de Planos de Comissão
    ├── director_dashboard_views.xml    # Interface do Painel Executivo da Diretoria
    ├── res_users_views.xml             # Aba de Dados Bancários/PIX no Usuário
    └── sale_order_views.xml            # Aba de Comissão no Pedido e Relatórios Pivot/Gráfico
```

---

## 🚀 Instalação e Configuração

1. **Copie a pasta do módulo** `sales_commission` para o diretório de `addons` da sua instância Odoo 19.
2. **Reinicie o serviço** do Odoo (`odoo-server-19.0`).
3. Ative o **Modo de Desenvolvedor** em *Configurações*, acesse **Aplicativos > Atualizar Lista de Aplicativos**, busque por `sales_commission` e clique em **Instalar**.
4. **Configuração Inicial:**
   * **Dados Bancários:** Em *Configurações > Usuários*, preencha a **Chave PIX** e os dados bancários dos vendedores.
   * **Planos de Comissão:** Em *Vendas > Comissões > Planos de Comissão*, crie os planos vinculando **Equipes de Vendas** ou **Vendedores**, definindo o gatilho, trava de desconto e faixas de meta.
   * **Diário de Compras:** Certifique-se de que há um Diário do tipo *Compras* ativo no módulo Financeiro para emissão automática das Contas a Pagar.

---

## 🛠️ Requisitos e Dependências

* **Odoo:** `19.0`
* **Módulos Nativos Necessários:** `base`, `sale_management`, `sales_team`, `account`, `mail`

---

## 📄 Licença

Distribuído sob a licença **LGPL-3**.

---

## 📸 Capturas de Tela

### Painel Executivo — Aprovação da Diretoria
![Painel Executivo da Diretoria](docs/images/dashboard_diretoria.png)

### Fechamento Mensal (Lote) & Integração Contas a Pagar
![Fechamento Mensal em Lote](docs/images/fechamento_lote.png)

### Cálculo de Comissão no Pedido de Venda
![Aba de Comissão no Pedido](docs/images/pedido_comissao.png)

### Configuração de Planos e Faixas Progressivas
![Plano de Comissão](docs/images/plano_comissao.png)
