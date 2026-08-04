import json

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class PosOrder(models.Model):
    _inherit = "pos.order"

    warranty_ids = fields.One2many(
        "pos.warranty",
        "pos_order_id",
        string="Garantías generadas",
        readonly=True,
    )
    warranty_count = fields.Integer(string="Garantías", compute="_compute_warranty_count")
    pos_warranty_replacement_payload_json = fields.Text(
        string="Payload de reemplazo de garantía POS",
        copy=False,
    )

    @api.depends("warranty_ids")
    def _compute_warranty_count(self):
        for order in self:
            order.warranty_count = len(order.warranty_ids)

    def _create_warranties_from_order(self):
        Warranty = self.env["pos.warranty"]
        for order in self:
            if order.state not in ("paid", "done", "invoiced"):
                continue
            for line in order.lines:
                Warranty.create_from_pos_line(line)

    def action_view_warranties(self):
        action = self.env.ref("pos_garantias_piezas.action_pos_warranty").read()[0]
        action["domain"] = [("pos_order_id", "in", self.ids)]
        action["context"] = {}
        return action

    @staticmethod
    def _loads_warranty_payload(value):
        if not value:
            return False
        if isinstance(value, dict):
            return value
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return False

    def _order_fields(self, ui_order):
        values = super()._order_fields(ui_order)
        payload = ui_order.get("pos_warranty_replacement_payload")
        if payload:
            values["pos_warranty_replacement_payload_json"] = json.dumps(payload, sort_keys=True)
        return values

    def _apply_warranty_replacement_from_paid_order(self, payload):
        self.ensure_one()
        claim = self.env["pos.warranty.claim"].browse(payload.get("claim_id")).exists()
        replacement_product = self.env["product.product"].browse(
            payload.get("replacement_product_id")
        ).exists()
        if not claim or not replacement_product:
            raise UserError(_("No se encontró la reclamación o la pieza sustituta."))
        if claim.state in ("replaced", "closed") and claim.replacement_pos_order_id == self:
            return
        if claim.state != "approved":
            raise UserError(_("La reclamación debe estar aprobada antes de entregar el reemplazo."))
        if claim.resolution != "replacement":
            raise UserError(_("La reclamación no tiene resolución de reemplazo."))
        if not replacement_product.sale_ok:
            raise UserError(_("La pieza sustituta no está disponible para venta."))
        replacement_template = replacement_product.product_tmpl_id
        if (
            not replacement_template.warranty_enabled
            or replacement_template.warranty_duration_days <= 0
        ):
            raise UserError(
                _("La pieza sustituta debe tener una garantía configurada antes de entregarse.")
            )
        if not self.lines.filtered(
            lambda line: line.product_id == replacement_product and line.qty > 0
        ):
            raise UserError(_("El ticket POS no contiene la pieza sustituta seleccionada."))
        claim.write({"replacement_product_id": replacement_product.id, "replacement_pos_order_id": self.id})
        claim.action_mark_replaced()

    def _export_for_ui(self, order):
        result = super()._export_for_ui(order)
        payload = self._loads_warranty_payload(order.pos_warranty_replacement_payload_json)
        if payload:
            result["pos_warranty_replacement_payload"] = payload
        return result

    @api.model
    def _process_order(self, order, draft, existing_order):
        ui_order = order.get("data", {})
        pos_order_id = super()._process_order(order, draft, existing_order)
        if not draft:
            pos_order = self.browse(pos_order_id).exists()
            if pos_order:
                replacement_payload = ui_order.get(
                    "pos_warranty_replacement_payload"
                ) or self._loads_warranty_payload(
                    pos_order.pos_warranty_replacement_payload_json
                )
                if replacement_payload:
                    pos_order._apply_warranty_replacement_from_paid_order(replacement_payload)
                    # A replacement is a new sale event for warranty purposes:
                    # the delivered piece starts a fresh warranty period.
                    pos_order._create_warranties_from_order()
                else:
                    pos_order._create_warranties_from_order()
        return pos_order_id
