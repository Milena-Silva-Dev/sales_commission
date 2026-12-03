from odoo import models, fields

class AccountMove(models.Model):
    _inherit = 'account.move'

    def _sync_commission_batches(self):
        Batch = self.env['sales.commission.batch'].sudo()
        for move in self.filtered(lambda m: m.move_type == 'in_invoice' and isinstance(m.id, int)):
            batches = Batch.search([('vendor_bill_id', '=', move.id)])
            if not batches:
                continue

            if move.payment_state in ('paid', 'in_payment'):
                batches._mark_batch_as_paid(fields.Date.context_today(self))
            elif move.payment_state in ('not_paid', 'partial', 'reversed'):
                for batch in batches.filtered(lambda b: b.state == 'paid'):
                    batch.write({'state': 'invoiced', 'payment_date': False})
                    paid_orders = batch.order_ids.filtered(lambda o: o.commission_state == 'paid')
                    if paid_orders:
                        paid_orders.write({
                            'commission_state': 'approved',
                            'commission_payment_date': False,
                        })

    def write(self, vals):
        res = super().write(vals)
        if 'payment_state' in vals:
            self._sync_commission_batches()
        return res

    def _compute_payment_state(self):
        res = super()._compute_payment_state()
        self._sync_commission_batches()
        return res