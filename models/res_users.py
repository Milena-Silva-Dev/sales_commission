from odoo import models, fields

class ResUsers(models.Model):
    _inherit = 'res.users'

    commission_pix_type = fields.Selection([
        ('cpf_cnpj', 'CPF / CNPJ'),
        ('email', 'E-mail'),
        ('phone', 'Telefone / Celular'),
        ('random', 'Chave Aleatória (EVP)'),
    ], string='Tipo de Chave PIX')
    commission_pix_key = fields.Char(string='Chave PIX')
    commission_bank_details = fields.Text(
        string='Dados Bancários (Banco / Agência / Conta)',
        help='Dados para transferência bancária caso não utilize PIX.'
    )

    def _get_commission_payment_summary(self):
        self.ensure_one()
        lines = []
        if self.commission_pix_key:
            pix_label = dict(self._fields['commission_pix_type'].selection).get(self.commission_pix_type, 'PIX')
            lines.append(f"Chave PIX ({pix_label}): {self.commission_pix_key}")
        if self.commission_bank_details:
            lines.append(f"Dados Bancários: {self.commission_bank_details}")
        return "\n".join(lines)