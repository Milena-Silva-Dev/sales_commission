import calendar
from datetime import timezone
from odoo import models, fields, api
from odoo.exceptions import UserError

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    commission_plan_id = fields.Many2one(
        'sales.commission.plan',
        string='Plano de Comissão',
        compute='_compute_commission_plan',
        store=True,
        readonly=False
    )
    commission_trigger_rule = fields.Selection(
        related='commission_plan_id.trigger_rule',
        string='Regra Aplicada',
        readonly=True
    )
    commission_monthly_sales = fields.Monetary(
        string='Vendas do Vendedor no Mês',
        compute='_compute_monthly_tier',
        store=True
    )
    commission_tier_percentage = fields.Float(
        string='% Faixa Mensal Atingida',
        compute='_compute_monthly_tier',
        store=True
    )
    commission_eligible = fields.Boolean(
        string='Elegível (Regra Atingida)',
        compute='_compute_commission_amount',
        store=True
    )
    commission_amount = fields.Monetary(
        string='Valor da Comissão',
        compute='_compute_commission_amount',
        store=True
    )
    commission_state = fields.Selection([
        ('pending', 'Aguardando Regra'),
        ('open', 'Em Aberto (Aprovar)'),
        ('approved', 'Aprovada (Aguardando Lote/Pgto)'),
        ('paid', 'Paga'),
    ], string='Status da Comissão', default='pending', tracking=True)

    # Campos preenchidos automaticamente pelo Fechamento Mensal (Lote)
    commission_batch_id = fields.Many2one(
        'sales.commission.batch',
        string='Lote de Fechamento',
        readonly=True,
        copy=False
    )
    commission_payment_date = fields.Date(
        string='Data de Pagamento',
        readonly=True,
        copy=False,
        tracking=True
    )
    commission_payment_method = fields.Selection([
        ('pix', 'PIX'),
        ('ted', 'Transferência Bancária (TED/DOC)'),
        ('cash', 'Dinheiro / Caixa'),
        ('other', 'Outro'),
    ], string='Forma de Pagamento', readonly=True, copy=False, tracking=True)
    commission_receipt = fields.Binary(
        string='Comprovante de Pagamento',
        attachment=True,
        readonly=True,
        copy=False
    )
    commission_receipt_filename = fields.Char(
        string='Nome do Arquivo do Comprovante',
        readonly=True,
        copy=False
    )
    commission_payment_notes = fields.Text(
        string='Observações do Fechamento / Financeiro',
        readonly=True,
        copy=False
    )

    commission_user_pix_key = fields.Char(
        related='user_id.commission_pix_key',
        string='Chave PIX do Vendedor',
        readonly=True
    )
    commission_user_bank_details = fields.Text(
        related='user_id.commission_bank_details',
        string='Dados Bancários do Vendedor',
        readonly=True
    )
    commission_next_tier_missing = fields.Monetary(
        string='Falta p/ Próxima Faixa',
        compute='_compute_commission_kpis'
    )
    commission_next_tier_percentage = fields.Float(
        string='% Próxima Faixa',
        compute='_compute_commission_kpis'
    )
    commission_user_open_total = fields.Monetary(
        string='Total Em Aberto (Vendedor)',
        compute='_compute_commission_kpis'
    )
    commission_user_paid_year = fields.Monetary(
        string='Total Pago no Ano',
        compute='_compute_commission_kpis'
    )

    @api.depends('user_id', 'company_id', 'commission_plan_id', 'commission_monthly_sales', 'date_order')
    def _compute_commission_kpis(self):
        today = fields.Date.context_today(self)
        year_start = f"{today.year}-01-01"
        for order in self:
            order.commission_next_tier_missing = 0.0
            order.commission_next_tier_percentage = 0.0
            order.commission_user_open_total = 0.0
            order.commission_user_paid_year = 0.0

            if not order.user_id:
                continue

            plan = order.commission_plan_id
            if plan and plan.tier_ids:
                higher_tiers = plan.tier_ids.filtered(
                    lambda t: t.min_amount > order.commission_monthly_sales
                ).sorted('min_amount')
                if higher_tiers:
                    next_tier = higher_tiers[0]
                    order.commission_next_tier_missing = next_tier.min_amount - order.commission_monthly_sales
                    order.commission_next_tier_percentage = next_tier.percentage

            open_orders = self.env['sale.order'].search([
                ('user_id', '=', order.user_id.id),
                ('company_id', '=', order.company_id.id),
                ('commission_state', 'in', ('open', 'approved')),
                ('state', '!=', 'cancel'),
            ])
            order.commission_user_open_total = sum(open_orders.mapped('commission_amount'))

            paid_orders = self.env['sale.order'].search([
                ('user_id', '=', order.user_id.id),
                ('company_id', '=', order.company_id.id),
                ('commission_state', '=', 'paid'),
                ('commission_payment_date', '>=', year_start),
            ])
            order.commission_user_paid_year = sum(paid_orders.mapped('commission_amount'))

    @api.depends('user_id', 'team_id', 'company_id', 'date_order')
    def _compute_commission_plan(self):
        Plan = self.env['sales.commission.plan']
        Team = self.env['crm.team']
        for order in self:
            if order.commission_state in ('approved', 'paid'):
                continue

            order.commission_plan_id = False
            if not order.user_id:
                continue

            base_domain = [
                ('company_id', '=', order.company_id.id),
                ('active', '=', True),
            ]

            # 1. Prioridade: Plano vinculado diretamente ao Vendedor
            plan = Plan.search(base_domain + [('user_ids', 'in', order.user_id.id)], limit=1)

            # 2. Herança por Equipe de Vendas (equipe do pedido ou equipes do vendedor)
            if not plan:
                user_teams = Team.search([
                    '|',
                    ('user_id', '=', order.user_id.id),
                    ('member_ids', 'in', order.user_id.id),
                ])
                all_candidate_teams = (order.team_id | user_teams)
                if all_candidate_teams:
                    plan = Plan.search(base_domain + [('team_ids', 'in', all_candidate_teams.ids)], limit=1)

            order.commission_plan_id = plan

    @api.depends(
        'user_id',
        'company_id',
        'date_order',
        'state',
        'amount_untaxed',
        'commission_plan_id',
        'commission_plan_id.percentage',
        'commission_plan_id.tier_ids.min_amount',
        'commission_plan_id.tier_ids.max_amount',
        'commission_plan_id.tier_ids.percentage',
    )
    def _compute_monthly_tier(self):
        for order in self:
            if order.commission_state in ('approved', 'paid'):
                continue

            plan = order.commission_plan_id
            if not plan or not order.user_id or not order.date_order:
                order.commission_monthly_sales = 0.0
                order.commission_tier_percentage = plan.percentage if plan else 0.0
                continue

            dt = fields.Datetime.context_timestamp(order, order.date_order)
            last_day = calendar.monthrange(dt.year, dt.month)[1]
            start_dt = dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            end_dt = dt.replace(day=last_day, hour=23, minute=59, second=59, microsecond=999999)

            monthly_orders = self.env['sale.order'].search([
                ('user_id', '=', order.user_id.id),
                ('company_id', '=', order.company_id.id),
                ('state', 'in', ('sale', 'done')),
                ('date_order', '>=', fields.Datetime.to_string(start_dt.astimezone(timezone.utc).replace(tzinfo=None))),
                ('date_order', '<=', fields.Datetime.to_string(end_dt.astimezone(timezone.utc).replace(tzinfo=None))),
            ])
            total_month = sum(monthly_orders.mapped('amount_untaxed'))

            if order.state not in ('sale', 'done', 'cancel'):
                total_month += order.amount_untaxed

            order.commission_monthly_sales = total_month

            matched_pct = plan.percentage
            if plan.tier_ids:
                for tier in plan.tier_ids.sorted(key=lambda t: t.min_amount):
                    in_min = total_month >= tier.min_amount
                    in_max = (tier.max_amount == 0.0) or (total_month <= tier.max_amount)
                    if in_min and in_max:
                        matched_pct = tier.percentage

            order.commission_tier_percentage = matched_pct

    @api.depends(
        'amount_untaxed',
        'state',
        'order_line.commission_amount',
        'commission_plan_id',
        'commission_tier_percentage',
        'commission_plan_id.trigger_rule',
        'invoice_ids.state',
        'invoice_ids.payment_state',
        'invoice_ids.amount_untaxed_signed',
    )
    def _compute_commission_amount(self):
        for order in self:
            if order.commission_state in ('approved', 'paid'):
                continue

            plan = order.commission_plan_id
            if not plan:
                order.commission_eligible = False
                order.commission_amount = 0.0
                continue

            raw_lines_commission = sum(order.order_line.mapped('commission_amount'))
            order_total = order.amount_untaxed

            rule = plan.trigger_rule
            eligible = False
            final_commission = 0.0

            if rule == 'on_create':
                eligible = order.state != 'cancel'
                final_commission = raw_lines_commission

            elif rule == 'on_order_confirm':
                eligible = order.state in ('sale', 'done')
                final_commission = raw_lines_commission

            elif rule == 'on_invoice_posted':
                invoices = order.invoice_ids.filtered(
                    lambda inv: inv.move_type in ('out_invoice', 'out_refund') and inv.state == 'posted'
                )
                eligible = bool(invoices.filtered(lambda i: i.move_type == 'out_invoice'))
                invoiced_amount = sum(invoices.mapped('amount_untaxed_signed'))
                ratio = (invoiced_amount / order_total) if order_total else 0.0
                final_commission = raw_lines_commission * ratio

            elif rule == 'on_invoice_paid':
                paid_invoices = order.invoice_ids.filtered(
                    lambda inv: inv.move_type in ('out_invoice', 'out_refund')
                    and inv.state == 'posted'
                    and inv.payment_state in ('paid', 'in_payment')
                )
                eligible = bool(paid_invoices.filtered(lambda i: i.move_type == 'out_invoice'))
                paid_amount = sum(paid_invoices.mapped('amount_untaxed_signed'))
                ratio = (paid_amount / order_total) if order_total else 0.0
                final_commission = raw_lines_commission * ratio

            order.commission_eligible = eligible
            order.commission_amount = max(0.0, final_commission) if eligible else 0.0

            if eligible and order.commission_state == 'pending':
                order.commission_state = 'open'
            elif not eligible and order.commission_state == 'open':
                order.commission_state = 'pending'

    def action_recalculate_commissions(self):
        users = self.mapped('user_id')
        all_open_orders = self.env['sale.order'].search([
            ('user_id', 'in', users.ids),
            ('commission_state', 'in', ('pending', 'open')),
        ])
        target_orders = self | all_open_orders
        target_orders._compute_commission_plan()
        target_orders._compute_monthly_tier()
        target_orders.order_line._compute_line_commission()
        target_orders._compute_commission_amount()

    def action_approve_commission(self):
        for order in self:
            if order.commission_eligible and order.commission_state in ('pending', 'open'):
                order.commission_state = 'approved'

    def action_reset_commission(self):
        for order in self:
            if order.commission_state == 'paid':
                raise UserError(
                    f'A comissão do pedido {order.name} já está Paga e não pode ser estornada diretamente.'
                )
            if order.commission_batch_id and order.commission_batch_id.state != 'cancel':
                raise UserError(
                    f'O pedido {order.name} está vinculado ao Fechamento Mensal "{order.commission_batch_id.name}". '
                    f'Estorne ou cancele o lote antes de estornar a aprovação deste pedido.'
                )
            order.write({
                'commission_state': 'open' if order.commission_eligible else 'pending',
            })

    @api.model
    def _cron_recalculate_open_commissions(self):
        """Agendador noturno: recalcula elegibilidade e faixas mensais de todos os pedidos não aprovados/pagos."""
        open_orders = self.search([
            ('commission_state', 'in', ('pending', 'open')),
            ('state', '!=', 'cancel'),
            ('user_id', '!=', False),
        ])
        if open_orders:
            open_orders._compute_commission_plan()
            open_orders._compute_monthly_tier()
            open_orders.order_line._compute_line_commission()
            open_orders._compute_commission_amount()

    def write(self, vals):
        protected_fields = {
            'user_id',
            'commission_plan_id',
            'order_line',
            'date_order',
            'partner_id',
        }
        if protected_fields.intersection(vals.keys()):
            for order in self:
                if order.commission_state in ('approved', 'paid'):
                    raise UserError(
                        f'O pedido {order.name} possui comissão com status "{dict(self._fields["commission_state"].selection).get(order.commission_state)}" '
                        f'e não pode ter vendedor, cliente, data ou itens alterados. Solicite o estorno da comissão antes de editar.'
                    )
        return super().write(vals)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    commission_percentage = fields.Float(
        string='% Comissão',
        compute='_compute_line_commission',
        store=True
    )
    commission_discount_penalized = fields.Boolean(
        string='Redutor Desconto',
        compute='_compute_line_commission',
        store=True
    )
    commission_amount = fields.Monetary(
        string='Comissão Item',
        compute='_compute_line_commission',
        store=True
    )

    @api.depends(
        'price_subtotal',
        'discount',
        'product_id',
        'product_id.categ_id',
        'order_id.commission_plan_id',
        'order_id.commission_tier_percentage',
        'order_id.commission_plan_id.apply_discount_penalty',
        'order_id.commission_plan_id.max_discount_allowed',
        'order_id.commission_plan_id.discount_penalty_rate',
        'order_id.commission_plan_id.rule_ids.apply_on',
        'order_id.commission_plan_id.rule_ids.product_id',
        'order_id.commission_plan_id.rule_ids.categ_id',
        'order_id.commission_plan_id.rule_ids.percentage',
    )
    def _compute_line_commission(self):
        for line in self:
            plan = line.order_id.commission_plan_id
            if not plan or line.display_type:
                line.commission_percentage = 0.0
                line.commission_discount_penalized = False
                line.commission_amount = 0.0
                continue

            pct = line.order_id.commission_tier_percentage or plan.percentage

            if line.product_id:
                product_rule = plan.rule_ids.filtered(
                    lambda r: r.apply_on == 'product' and r.product_id == line.product_id
                )[:1]

                if product_rule:
                    pct = product_rule.percentage
                elif line.product_id.categ_id:
                    categ_rules = plan.rule_ids.filtered(
                        lambda r: r.apply_on == 'category' and r.categ_id
                    )
                    matched_categ_rule = categ_rules.filtered(
                        lambda r: line.product_id.categ_id.parent_path
                        and str(r.categ_id.id) in line.product_id.categ_id.parent_path.split('/')
                    )[:1]
                    if matched_categ_rule:
                        pct = matched_categ_rule.percentage

            penalized = False
            if plan.apply_discount_penalty and (line.discount or 0.0) > plan.max_discount_allowed:
                penalized = True
                factor = max(0.0, 1.0 - (plan.discount_penalty_rate / 100.0))
                pct = pct * factor

            line.commission_percentage = pct
            line.commission_discount_penalized = penalized
            line.commission_amount = line.price_subtotal * (pct / 100.0)

    def write(self, vals):
        protected_line_fields = {'product_id', 'product_uom_qty', 'price_unit', 'discount', 'tax_id'}
        if protected_line_fields.intersection(vals.keys()):
            for line in self:
                if line.order_id.commission_state in ('approved', 'paid'):
                    raise UserError(
                        f'Não é permitido alterar itens, preços ou descontos do pedido {line.order_id.name} '
                        f'porque a comissão já está Aprovada ou Paga.'
                    )
        return super().write(vals)

    def unlink(self):
        for line in self:
            if line.order_id.commission_state in ('approved', 'paid'):
                raise UserError(
                    f'Não é permitido excluir itens do pedido {line.order_id.name} '
                    f'porque a comissão já está Aprovada ou Paga.'
                )
        return super().unlink()