from odoo import models, fields, api
from odoo.exceptions import ValidationError

class SalesCommissionPlan(models.Model):
    _name = 'sales.commission.plan'
    _description = 'Plano de Comissão de Vendas'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Nome do Plano', required=True, tracking=True)
    percentage = fields.Float(
        string='Percentual Padrão (%)',
        required=True,
        default=5.0,
        tracking=True,
        help='Percentual aplicado quando o produto não possui regra específica e não há faixa mensal configurada.'
    )
    trigger_rule = fields.Selection([
        ('on_create', 'Imediato (Desde a Cotação)'),
        ('on_order_confirm', 'Por Pedido Confirmado'),
        ('on_invoice_posted', 'Por Fatura Confirmada (Emitida)'),
        ('on_invoice_paid', 'Somente por Fatura Paga'),
    ], string='Regra de Liberação', default='on_order_confirm', required=True, tracking=True)

    # Trava Comercial de Desconto
    apply_discount_penalty = fields.Boolean(
        string='Aplicar Trava de Desconto Máximo',
        default=False,
        tracking=True
    )
    max_discount_allowed = fields.Float(
        string='Desconto Máximo Tolerado (%)',
        default=10.0,
        tracking=True,
        help='Até este percentual de desconto no item, a comissão é paga integralmente.'
    )
    discount_penalty_rate = fields.Float(
        string='Redução na Comissão ao Exceder (%)',
        default=50.0,
        tracking=True,
        help='Percentual a ser descontado da comissão do item (ex: 50% reduz pela metade; 100% zera a comissão do item).'
    )

    active = fields.Boolean(default=True, tracking=True)
    user_ids = fields.Many2many('res.users', string='Vendedores Aplicáveis', tracking=True)
    rule_ids = fields.One2many(
        'sales.commission.plan.rule',
        'plan_id',
        string='Regras por Produto ou Categoria'
    )
    tier_ids = fields.One2many(
        'sales.commission.plan.tier',
        'plan_id',
        string='Faixas Progressivas (Meta Mensal)'
    )
    company_id = fields.Many2one(
        'res.company',
        string='Empresa',
        default=lambda self: self.env.company,
        required=True,
        tracking=True
    )
    team_ids = fields.Many2many(
        'crm.team',
        'sales_commission_plan_team_rel',
        'plan_id',
        'team_id',
        string='Equipes de Vendas',
        help='Todos os vendedores e líderes das equipes selecionadas herdarão este plano automaticamente.'
    )

    @api.constrains('max_discount_allowed', 'discount_penalty_rate')
    def _check_discount_rules(self):
        for plan in self:
            if plan.apply_discount_penalty:
                if plan.max_discount_allowed < 0 or plan.max_discount_allowed > 100:
                    raise ValidationError('O Desconto Máximo Tolerado deve estar entre 0% e 100%.')
                if plan.discount_penalty_rate < 0 or plan.discount_penalty_rate > 100:
                    raise ValidationError('A Redução na Comissão deve estar entre 0% e 100%.')


class SalesCommissionPlanRule(models.Model):
    _name = 'sales.commission.plan.rule'
    _description = 'Regra de Comissão por Produto/Categoria'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    plan_id = fields.Many2one('sales.commission.plan', string='Plano', required=True, ondelete='cascade')
    apply_on = fields.Selection([
        ('product', 'Produto Específico'),
        ('category', 'Categoria de Produto'),
    ], string='Aplicar Sobre', default='category', required=True)
    product_id = fields.Many2one('product.product', string='Produto')
    categ_id = fields.Many2one('product.category', string='Categoria de Produto')
    percentage = fields.Float(string='Percentual (%)', required=True, default=5.0)

    @api.constrains('apply_on', 'product_id', 'categ_id')
    def _check_target(self):
        for rule in self:
            if rule.apply_on == 'product' and not rule.product_id:
                raise ValidationError('Selecione um Produto para a regra.')
            if rule.apply_on == 'category' and not rule.categ_id:
                raise ValidationError('Selecione uma Categoria de Produto para a regra.')


class SalesCommissionPlanTier(models.Model):
    _name = 'sales.commission.plan.tier'
    _description = 'Faixa Progressiva de Comissão por Meta Mensal'
    _order = 'min_amount asc, id'

    plan_id = fields.Many2one('sales.commission.plan', string='Plano', required=True, ondelete='cascade')
    name = fields.Char(string='Descrição da Faixa (ex: Bronze, Prata, Ouro)')
    min_amount = fields.Float(string='Faturamento Mínimo no Mês (R$)', required=True, default=0.0)
    max_amount = fields.Float(
        string='Faturamento Máximo no Mês (R$)',
        default=0.0,
        help='Deixe 0.00 para indicar "sem limite máximo" (acima do mínimo).'
    )
    percentage = fields.Float(string='Percentual da Faixa (%)', required=True, default=5.0)

    @api.constrains('min_amount', 'max_amount')
    def _check_amounts(self):
        for tier in self:
            if tier.min_amount < 0:
                raise ValidationError('O faturamento mínimo não pode ser negativo.')
            if tier.max_amount > 0 and tier.max_amount < tier.min_amount:
                raise ValidationError('O faturamento máximo deve ser maior que o mínimo (ou 0 para ilimitado).')