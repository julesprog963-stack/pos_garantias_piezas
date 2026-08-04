from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    _inherit = "product.template"

    warranty_enabled = fields.Boolean(
        string="Ofrece garantía",
        help="Crea una garantía al validar una venta POS de este producto.",
    )
    warranty_duration_days = fields.Integer(
        string="Duración de garantía (días)",
        default=90,
        help="Número de días de cobertura contados desde la fecha de venta.",
    )

    @api.constrains("warranty_enabled", "warranty_duration_days")
    def _check_warranty_duration(self):
        for product in self:
            if product.warranty_enabled and product.warranty_duration_days <= 0:
                raise ValidationError(_("La duración de la garantía debe ser mayor que cero."))
