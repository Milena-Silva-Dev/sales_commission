import calendar
from odoo import models, fields, api

class SalesCommissionDirectorDashboard(models.TransientModel):
    _name = 'sales.commission.director.dashboard'
    _description = 'Painel Executivo - Aprovação da Diretoria'

    name = fields.Char(default='Aprovação da Diretoria', readonly=True)
    company_id = fields.Many2one(
        'res.company',
        string='Empresa',
        default=lambda self: self.env.company,
        readonly=True
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True
    )

    # Filtros Interativos do Painel
    status_filter = fields.Selection([
        ('all', 'Todos os Status'),
        ('open', 'Aguardando Aprovação'),
        ('approved', 'Aprovados (A Pagar)'),
        ('paid', 'Pagos'),
    ], string='Filtro de Status', default='all')
    user_filter_id = fields.Many2one('res.users', string='Vendedor')
    team_filter_id = fields.Many2one('crm.team', string='Equipe de Vendas')
    group_by_user = fields.Boolean(string='Agrupar por Vendedor', default=False)

    # 4 KPIs Totais Consolidados
    total_open_amount = fields.Monetary(string='Aguardando Aprovação', compute='_compute_dashboard_data')
    total_open_count = fields.Integer(string='Qtd. Aguardando Aprovação', compute='_compute_dashboard_data')
    total_approved_amount = fields.Monetary(string='Aprovado (A Pagar)', compute='_compute_dashboard_data')
    total_approved_count = fields.Integer(string='Qtd. Aprovados', compute='_compute_dashboard_data')
    total_paid_month_amount = fields.Monetary(string='Pago no Mês Atual', compute='_compute_dashboard_data')
    total_sales_month_amount = fields.Monetary(string='Vendas Elegíveis (Mês)', compute='_compute_dashboard_data')

    # Lista de pedidos filtrada
    order_ids = fields.Many2many(
        'sale.order',
        string='Comissões para Aprovação e Controle',
        compute='_compute_dashboard_data'
    )

    @api.depends('company_id', 'status_filter', 'user_filter_id', 'team_filter_id', 'group_by_user')
    def _compute_dashboard_data(self):
        today = fields.Date.context_today(self)
        first_day = today.replace(day=1)
        last_day = today.replace(day=calendar.monthrange(today.year, today.month)[1])
        dt_start = fields.Datetime.to_datetime(first_day)
        dt_end = fields.Datetime.to_datetime(last_day).replace(hour=23, minute=59, second=59)

        Order = self.env['sale.order']

        for dash in self:
            base_domain = [
                ('company_id', '=', dash.company_id.id),
                ('commission_plan_id', '!=', False),
                ('state', '!=', 'cancel'),
            ]
            if dash.user_filter_id:
                base_domain.append(('user_id', '=', dash.user_filter_id.id))
            if dash.team_filter_id:
                base_domain.append(('team_id', '=', dash.team_filter_id.id))

            all_orders = Order.search(base_domain, order='date_order desc')

            open_orders = all_orders.filtered(lambda o: o.commission_state == 'open')
            approved_orders = all_orders.filtered(lambda o: o.commission_state == 'approved')
            paid_month_orders = all_orders.filtered(
                lambda o: o.commission_state == 'paid'
                and o.commission_payment_date
                and first_day <= o.commission_payment_date <= last_day
            )
            month_sales_orders = all_orders.filtered(
                lambda o: o.commission_eligible
                and o.date_order
                and dt_start <= o.date_order <= dt_end
            )

            # Aplica o filtro rápido de Status na tabela
            if dash.status_filter == 'open':
                filtered_orders = open_orders
            elif dash.status_filter == 'approved':
                filtered_orders = approved_orders
            elif dash.status_filter == 'paid':
                filtered_orders = all_orders.filtered(lambda o: o.commission_state == 'paid')
            else:
                filtered_orders = all_orders.filtered(lambda o: o.commission_state in ('open', 'approved', 'paid'))

            # Ordena agrupado por Vendedor se o botão estiver ativo
            if dash.group_by_user:
                filtered_orders = filtered_orders.sorted(key=lambda o: (o.user_id.name or '', o.date_order or ''))

            dash.order_ids = filtered_orders
            dash.total_open_count = len(open_orders)
            dash.total_open_amount = sum(open_orders.mapped('commission_amount'))
            dash.total_approved_count = len(approved_orders)
            dash.total_approved_amount = sum(approved_orders.mapped('commission_amount'))
            dash.total_paid_month_amount = sum(paid_month_orders.mapped('commission_amount'))
            dash.total_sales_month_amount = sum(month_sales_orders.mapped('amount_untaxed'))

    # Ações dos Botões de Filtro Rápido
    def action_filter_all(self):
        self.status_filter = 'all'

    def action_filter_open(self):
        self.status_filter = 'open'

    def action_filter_approved(self):
        self.status_filter = 'approved'

    def action_filter_paid(self):
        self.status_filter = 'paid'

    def action_toggle_group_user(self):
        self.group_by_user = not self.group_by_user

    def action_clear_filters(self):
        self.status_filter = 'all'
        self.user_filter_id = False
        self.team_filter_id = False
        self.group_by_user = False

    def action_approve_all_open(self):
        self.ensure_one()
        open_orders = self.order_ids.filtered(lambda o: o.commission_state == 'open')
        if open_orders:
            open_orders.action_approve_commission()
        return self.action_refresh()

    def action_refresh(self):
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sales.commission.director.dashboard',
            'view_mode': 'form',
            'target': 'current',
        }