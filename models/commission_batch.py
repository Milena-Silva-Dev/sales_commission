import calendar
from odoo import models, fields, api
from odoo.exceptions import UserError

class SalesCommissionBatch(models.Model):
    _name = 'sales.commission.batch'
    _description = 'Fechamento Mensal de Comissões'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_from desc, id desc'

    name = fields.Char(
        string='Referência do Fechamento',
        required=True,
        copy=False,
        default=lambda self: f"Fechamento {fields.Date.context_today(self).strftime('%m/%Y')}",
        tracking=True
    )
    user_id = fields.Many2one(
        'res.users',
        string='Vendedor Beneficiário',
        required=True,
        tracking=True
    )
    date_from = fields.Date(
        string='Data Inicial',
        required=True,
        default=lambda self: fields.Date.context_today(self).replace(day=1),
        tracking=True
    )
    date_to = fields.Date(
        string='Data Final',
        required=True,
        default=lambda self: self._default_date_to(),
        tracking=True
    )
    currency_id = fields.Many2one(
        'res.currency',
        default=lambda self: self.env.company.currency_id,
        required=True
    )
    order_ids = fields.Many2many(
        'sale.order',
        'sales_commission_batch_order_rel',
        'batch_id',
        'order_id',
        string='Pedidos Incluídos no Lote'
    )
    order_count = fields.Integer(
        string='Qtd. Pedidos',
        compute='_compute_totals',
        store=True
    )
    total_sales_amount = fields.Monetary(
        string='Total Vendido no Período',
        compute='_compute_totals',
        store=True
    )
    total_commission_amount = fields.Monetary(
        string='Total de Comissões a Pagar',
        compute='_compute_totals',
        store=True,
        tracking=True
    )
    state = fields.Selection([
        ('draft', 'Rascunho'),
        ('invoiced', 'Fatura Gerada (Aguardando Pgto)'),
        ('paid', 'Pago'),
        ('cancel', 'Cancelado'),
    ], string='Status', default='draft', tracking=True)

    payment_date = fields.Date(
        string='Data Prevista / Pagamento',
        default=fields.Date.context_today,
        tracking=True
    )
    payment_method = fields.Selection([
        ('pix', 'PIX'),
        ('ted', 'Transferência Bancária (TED/DOC)'),
        ('cash', 'Dinheiro / Caixa'),
        ('other', 'Outro'),
    ], string='Forma de Pagamento', default='pix', tracking=True)
    receipt_file = fields.Binary(
        string='Comprovante Único do Lote',
        attachment=True
    )
    receipt_filename = fields.Char(string='Nome do Arquivo')
    notes = fields.Text(string='Dados Bancários / Chave PIX / Observações')

    vendor_bill_id = fields.Many2one(
        'account.move',
        string='Conta a Pagar (Fatura Fornecedor)',
        readonly=True,
        copy=False
    )
    company_id = fields.Many2one(
        'res.company',
        string='Empresa',
        default=lambda self: self.env.company,
        required=True,
        tracking=True
    )

    @api.model
    def _default_date_to(self):
        today = fields.Date.context_today(self)
        last_day = calendar.monthrange(today.year, today.month)[1]
        return today.replace(day=last_day)

    @api.onchange('user_id', 'date_from')
    def _onchange_user_or_date(self):
        if self.user_id:
            if self.date_from:
                self.name = f"Fechamento {self.date_from.strftime('%m/%Y')} - {self.user_id.name}"
            if hasattr(self.user_id, '_get_commission_payment_summary'):
                payment_info = self.user_id._get_commission_payment_summary()
                if payment_info:
                    self.notes = payment_info

    @api.depends('order_ids', 'order_ids.amount_untaxed', 'order_ids.commission_amount')
    def _compute_totals(self):
        for batch in self:
            batch.order_count = len(batch.order_ids)
            batch.total_sales_amount = sum(batch.order_ids.mapped('amount_untaxed'))
            batch.total_commission_amount = sum(batch.order_ids.mapped('commission_amount'))

    def action_fetch_approved_orders(self):
        for batch in self:
            if batch.state != 'draft':
                raise UserError('Só é possível buscar pedidos enquanto o fechamento estiver em Rascunho.')

            dt_start = fields.Datetime.to_datetime(batch.date_from)
            dt_end = fields.Datetime.to_datetime(batch.date_to).replace(hour=23, minute=59, second=59)

            orders = self.env['sale.order'].search([
                ('user_id', '=', batch.user_id.id),
                ('company_id', '=', batch.company_id.id),
                ('commission_state', '=', 'approved'),
                ('commission_batch_id', '=', False),
                ('date_order', '>=', dt_start),
                ('date_order', '<=', dt_end),
            ])
            if not orders:
                raise UserError(
                    f'Nenhuma comissão Aprovada (e ainda não vinculada a outro lote) foi encontrada para '
                    f'{batch.user_id.name} entre {batch.date_from.strftime("%d/%m/%Y")} e {batch.date_to.strftime("%d/%m/%Y")}.'
                )
            batch.order_ids = [(6, 0, orders.ids)]

    def _create_vendor_bill(self):
        self.ensure_one()
        partner = self.user_id.partner_id
        if not partner:
            raise UserError(f'O vendedor {self.user_id.name} não possui um Contato vinculado.')

        purchase_journal = self.env['account.journal'].search([
            ('type', '=', 'purchase'),
            ('company_id', '=', self.company_id.id),
        ], limit=1)

        if not purchase_journal:
            raise UserError('Nenhum Diário de Compras encontrado no módulo Financeiro/Contabilidade para gerar a Conta a Pagar.')

        pay_date = self.payment_date or fields.Date.context_today(self)
        pedidos_nomes = ', '.join(self.order_ids.mapped('name'))
        doc_number = f"COM-{self.id or fields.Date.context_today(self).strftime('%Y%m%d')}"

        bill_vals = {
            'move_type': 'in_invoice',
            'partner_id': partner.id,
            'journal_id': purchase_journal.id,
            'company_id': self.company_id.id,
            'invoice_date': pay_date,
            'invoice_date_due': pay_date,
            'ref': self.name,
            'narration': f"{self.notes or ''}\nPedidos incluídos: {pedidos_nomes}".strip(),
            'invoice_line_ids': [(0, 0, {
                'name': f"Comissão de Vendas - {self.name} ({self.order_count} pedido(s))",
                'quantity': 1.0,
                'price_unit': self.total_commission_amount,
            })],
        }

        MoveModel = self.env['account.move']
        if 'l10n_br_document_number' in MoveModel._fields:
            bill_vals['l10n_br_document_number'] = doc_number
        if 'l10n_latam_document_number' in MoveModel._fields:
            bill_vals['l10n_latam_document_number'] = doc_number

        bill = MoveModel.create(bill_vals)

        if bill.name in ('/', False, ''):
            bill.name = doc_number

        bill.action_post()

        if self.receipt_file:
            self.env['ir.attachment'].create({
                'name': self.receipt_filename or f"Comprovante_{self.name}.pdf",
                'datas': self.receipt_file,
                'res_model': 'account.move',
                'res_id': bill.id,
            })

        return bill

    def action_confirm_batch_payment(self):
        """Gera a Conta a Pagar no Financeiro. Os pedidos permanecem como 'approved'
        e só mudam para 'paid' quando a fatura for quitada no Contas a Pagar."""
        today = fields.Date.context_today(self)
        for batch in self:
            if batch.state != 'draft':
                raise UserError('Apenas lotes em Rascunho podem gerar Conta a Pagar.')
            if not batch.order_ids:
                raise UserError('Adicione ao menos um pedido aprovado antes de gerar a Conta a Pagar.')
            if batch.total_commission_amount <= 0:
                raise UserError('O valor total de comissões do lote deve ser maior que zero.')

            # Garante que nenhum pedido do lote já esteja vinculado a outro lote ativo
            already_batched = batch.order_ids.filtered(lambda o: o.commission_batch_id and o.commission_batch_id != batch)
            if already_batched:
                raise UserError(
                    f'Os pedidos {", ".join(already_batched.mapped("name"))} já pertencem a outro fechamento.'
                )

            pay_date = batch.payment_date or today

            bill = batch.vendor_bill_id
            if not bill or bill.state == 'cancel':
                bill = batch._create_vendor_bill()

            order_vals = {
                'commission_payment_method': batch.payment_method,
                'commission_payment_notes': batch.notes,
                'commission_batch_id': batch.id,
            }
            if batch.receipt_file:
                order_vals.update({
                    'commission_receipt': batch.receipt_file,
                    'commission_receipt_filename': batch.receipt_filename,
                })

            batch.order_ids.write(order_vals)

            if bill.payment_state in ('paid', 'in_payment'):
                batch.write({
                    'vendor_bill_id': bill.id,
                    'payment_date': pay_date,
                })
                batch._mark_batch_as_paid(pay_date)
            else:
                batch.write({
                    'state': 'invoiced',
                    'payment_date': pay_date,
                    'vendor_bill_id': bill.id,
                })

    def action_view_vendor_bill(self):
        self.ensure_one()
        if not self.vendor_bill_id:
            return
        return {
            'name': 'Conta a Pagar (Comissão)',
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.vendor_bill_id.id,
        }

    def action_cancel_batch(self):
        for batch in self:
            if batch.state == 'paid':
                raise UserError('Não é possível cancelar um fechamento que já está Pago.')
            if batch.vendor_bill_id:
                if batch.vendor_bill_id.payment_state in ('paid', 'in_payment', 'partial'):
                    raise UserError(
                        f'Não é possível estornar este fechamento porque a Conta a Pagar '
                        f'{batch.vendor_bill_id.name} já possui pagamento conciliado no Financeiro.'
                    )
                if batch.vendor_bill_id.state == 'posted':
                    batch.vendor_bill_id.button_draft()
                if batch.vendor_bill_id.state == 'draft':
                    batch.vendor_bill_id.button_cancel()

            if batch.order_ids:
                batch.order_ids.write({
                    'commission_state': 'approved',
                    'commission_payment_date': False,
                    'commission_batch_id': False,
                })
            batch.write({
                'state': 'cancel',
                'vendor_bill_id': False,
            })

    def action_reset_to_draft(self):
        for batch in self:
            if batch.state != 'cancel':
                raise UserError('Apenas lotes cancelados podem voltar para Rascunho.')
            batch.state = 'draft'

    def action_print_batch_receipt(self):
        return self.env.ref('sales_commission.action_report_sales_commission_batch').report_action(self)

    def write(self, vals):
        if any(k in vals for k in ('user_id', 'company_id', 'date_from', 'date_to', 'order_ids', 'total_commission_amount')):
            for batch in self:
                if batch.state in ('invoiced', 'paid'):
                    raise UserError(
                        f'O fechamento {batch.name} já possui Conta a Pagar gerada ou está Pago e não pode ser modificado. Estorne o lote antes de editar.'
                    )
        return super().write(vals)

    def unlink(self):
        for batch in self:
            if batch.state in ('invoiced', 'paid'):
                raise UserError(
                    f'Não é permitido excluir o fechamento {batch.name} porque ele está com fatura gerada ou pago.'
                )
        return super().unlink()

    def _mark_batch_as_paid(self, payment_date=None):
        pay_date = payment_date or fields.Date.context_today(self)
        for batch in self:
            if batch.state != 'paid':
                batch.write({
                    'state': 'paid',
                    'payment_date': pay_date,
                })
            approved_orders = batch.order_ids.filtered(lambda o: o.commission_state == 'approved')
            if approved_orders:
                approved_orders.write({
                    'commission_state': 'paid',
                    'commission_payment_date': pay_date,
                })