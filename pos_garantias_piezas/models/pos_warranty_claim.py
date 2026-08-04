from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_compare


class PosWarrantyClaim(models.Model):
    _name = "pos.warranty.claim"
    _description = "Reclamación de garantía POS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "claim_date desc, id desc"

    name = fields.Char(
        string="Folio",
        required=True,
        readonly=True,
        copy=False,
        default=lambda self: self.env["ir.sequence"].next_by_code("pos.warranty.claim") or _("Nueva"),
    )
    warranty_id = fields.Many2one(
        "pos.warranty",
        string="Garantía",
        required=True,
        readonly=True,
        ondelete="restrict",
        index=True,
    )
    company_id = fields.Many2one(
        "res.company",
        related="warranty_id.company_id",
        store=True,
        readonly=True,
        index=True,
    )
    currency_id = fields.Many2one(
        "res.currency",
        related="warranty_id.currency_id",
        readonly=True,
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Cliente",
        related="warranty_id.partner_id",
        store=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        "product.product",
        string="Pieza",
        related="warranty_id.product_id",
        store=True,
        readonly=True,
    )
    pos_order_id = fields.Many2one(
        "pos.order",
        string="Ticket original",
        related="warranty_id.pos_order_id",
        store=True,
        readonly=True,
    )
    claim_date = fields.Date(
        string="Fecha de reclamación",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    quantity = fields.Float(
        string="Cantidad reclamada",
        required=True,
        default=1.0,
        digits="Product Unit of Measure",
    )
    issue_description = fields.Text(string="Falla reportada", required=True, tracking=True)
    diagnosis = fields.Text(string="Diagnóstico", tracking=True)
    resolution = fields.Selection(
        [
            ("replacement", "Reemplazo"),
            ("repair", "Reparación / servicio"),
            ("credit", "Nota de crédito / devolución"),
            ("rejected", "Rechazada"),
        ],
        string="Resolución prevista",
        required=True,
        default="replacement",
        tracking=True,
    )
    state = fields.Selection(
        [
            ("received", "Recibida"),
            ("approved", "Aprobada"),
            ("rejected", "Rechazada"),
            ("replaced", "Reemplazada"),
            ("closed", "Cerrada"),
        ],
        string="Estado",
        required=True,
        default="received",
        tracking=True,
    )
    replacement_product_id = fields.Many2one(
        "product.product",
        string="Pieza sustituta",
        domain="[('sale_ok', '=', True)]",
    )
    replacement_pos_order_id = fields.Many2one(
        "pos.order",
        string="Ticket de reemplazo",
        help="Ticket POS usado para documentar la entrega de la pieza sustituta.",
    )
    replacement_date = fields.Date(string="Fecha de reemplazo", readonly=True)
    resolution_note = fields.Text(string="Notas de resolución", tracking=True)

    _sql_constraints = [
        (
            "positive_claim_quantity",
            "CHECK(quantity > 0)",
            "La cantidad reclamada debe ser mayor que cero.",
        ),
    ]

    @api.onchange("warranty_id")
    def _onchange_warranty_id(self):
        for claim in self:
            if claim.warranty_id:
                claim.replacement_product_id = claim.warranty_id.product_id

    @api.constrains("quantity", "warranty_id")
    def _check_claim_quantity(self):
        for claim in self:
            if claim.warranty_id and float_compare(
                claim.quantity,
                claim.warranty_id.quantity,
                precision_rounding=claim.product_id.uom_id.rounding,
            ) > 0:
                raise ValidationError(_("La cantidad reclamada supera la cantidad cubierta."))

    def action_approve(self):
        for claim in self:
            if claim.state != "received":
                raise UserError(_("Solo se pueden aprobar reclamaciones recibidas."))
            warranty = claim.warranty_id
            warranty._ensure_claimable()
            self.env.cr.execute(
                "SELECT id FROM pos_warranty WHERE id = %s FOR UPDATE",
                (warranty.id,),
            )
            warranty.invalidate_recordset(["claim_ids", "quantity_claimed", "remaining_quantity"])
            if float_compare(
                claim.quantity,
                warranty.remaining_quantity,
                precision_rounding=claim.product_id.uom_id.rounding,
            ) > 0:
                raise UserError(_("La cantidad reclamada supera el saldo disponible de la garantía."))
            claim.write({"state": "approved"})
        return True

    def action_reject(self):
        self.filtered(lambda claim: claim.state in ("received", "approved")).write(
            {"state": "rejected", "resolution": "rejected"}
        )
        return True

    def action_mark_replaced(self):
        for claim in self:
            if claim.state != "approved":
                raise UserError(_("Solo se puede reemplazar una reclamación aprobada."))
            if claim.resolution != "replacement":
                raise UserError(_("La resolución de esta reclamación no es un reemplazo."))
            if not claim.replacement_product_id:
                raise UserError(_("Seleccione la pieza sustituta."))
            if not claim.replacement_pos_order_id:
                raise UserError(_("Seleccione el ticket POS del reemplazo."))
            claim.write({
                "state": "replaced",
                "replacement_date": fields.Date.context_today(self),
            })
            if claim.warranty_id and claim.warranty_id.remaining_quantity <= 0:
                claim.warranty_id.action_archive_replaced()
        return True

    def action_close(self):
        for claim in self:
            if claim.state == "approved" and claim.resolution == "replacement":
                raise UserError(_("Registre primero el ticket del reemplazo."))
            if claim.state not in ("replaced", "rejected", "approved"):
                raise UserError(_("La reclamación aún no puede cerrarse."))
            claim.state = "closed"
        return True

    @api.model
    def pos_register_claim(self, warranty_id, payload=None):
        """Create a claim from the POS warranty screen."""
        warranty = self.env["pos.warranty"].browse(int(warranty_id)).exists()
        if not warranty:
            raise UserError(_("No se encontró la garantía seleccionada."))
        warranty._ensure_claimable()
        payload = payload or {}
        issue = (payload.get("issue_description") or "").strip()
        if not issue:
            raise ValidationError(_("Capture la falla reportada."))
        quantity = float(payload.get("quantity") or 0)
        if quantity <= 0:
            raise ValidationError(_("La cantidad reclamada debe ser mayor que cero."))
        allowed_resolutions = {"replacement", "repair", "credit", "rejected"}
        resolution = payload.get("resolution") or "replacement"
        if resolution not in allowed_resolutions:
            raise ValidationError(_("La resolución seleccionada no es válida."))
        claim = self.create({
            "warranty_id": warranty.id,
            "quantity": quantity,
            "issue_description": issue,
            "diagnosis": (payload.get("diagnosis") or "").strip(),
            "resolution": resolution,
        })
        return warranty._pos_export(), claim.id

    @api.model
    def pos_approve_claim(self, claim_id):
        claim = self.browse(int(claim_id)).exists()
        if not claim:
            raise UserError(_("No se encontró la reclamación seleccionada."))
        claim.action_approve()
        return claim.warranty_id._pos_export()

    @api.model
    def pos_reject_claim(self, claim_id):
        claim = self.browse(int(claim_id)).exists()
        if not claim:
            raise UserError(_("No se encontró la reclamación seleccionada."))
        claim.action_reject()
        return claim.warranty_id._pos_export()
