from datetime import timedelta

from psycopg2 import IntegrityError
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class PosWarranty(models.Model):
    _name = "pos.warranty"
    _description = "Garantía de pieza vendida en POS"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(
        string="Folio",
        required=True,
        readonly=True,
        copy=False,
        default=lambda self: self.env["ir.sequence"].next_by_code("pos.warranty") or _("Nueva"),
    )
    active = fields.Boolean(default=True, tracking=True)
    company_id = fields.Many2one(
        "res.company",
        string="Compañía",
        related="pos_order_id.company_id",
        store=True,
        readonly=True,
        index=True,
    )
    currency_id = fields.Many2one(
        "res.currency",
        string="Moneda",
        related="pos_order_id.currency_id",
        store=True,
        readonly=True,
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Cliente",
        related="pos_order_id.partner_id",
        store=True,
        readonly=True,
        index=True,
    )
    product_id = fields.Many2one(
        "product.product",
        string="Pieza",
        required=True,
        readonly=True,
        index=True,
    )
    pos_order_id = fields.Many2one(
        "pos.order",
        string="Ticket original",
        required=True,
        readonly=True,
        ondelete="restrict",
        index=True,
    )
    pos_order_line_id = fields.Many2one(
        "pos.order.line",
        string="Línea original",
        readonly=True,
        ondelete="set null",
    )
    source_line_uuid = fields.Char(
        string="UUID de línea POS",
        required=True,
        readonly=True,
        copy=False,
        index=True,
    )
    sale_date = fields.Date(
        string="Fecha de venta",
        required=True,
        readonly=True,
        default=fields.Date.context_today,
    )
    start_date = fields.Date(
        string="Inicio de cobertura",
        required=True,
        readonly=True,
    )
    expiration_date = fields.Date(
        string="Vence el",
        required=True,
        readonly=True,
        index=True,
    )
    warranty_duration_days = fields.Integer(
        string="Días contratados",
        required=True,
        readonly=True,
    )
    quantity = fields.Float(
        string="Cantidad cubierta",
        required=True,
        readonly=True,
        digits="Product Unit of Measure",
    )
    sale_unit_price = fields.Monetary(string="Precio unitario", readonly=True)
    sale_amount = fields.Monetary(string="Importe vendido", readonly=True)
    claim_ids = fields.One2many(
        "pos.warranty.claim",
        "warranty_id",
        string="Reclamaciones",
        copy=False,
    )
    claim_count = fields.Integer(
        string="Número de reclamaciones",
        compute="_compute_claim_count",
    )
    quantity_claimed = fields.Float(
        string="Cantidad comprometida",
        compute="_compute_claim_quantities",
        store=True,
        digits="Product Unit of Measure",
    )
    remaining_quantity = fields.Float(
        string="Cantidad disponible",
        compute="_compute_claim_quantities",
        store=True,
        digits="Product Unit of Measure",
    )
    state = fields.Selection(
        [
            ("active", "Activa"),
            ("cancelled", "Cancelada"),
            ("replaced", "Reemplazada"),
        ],
        string="Estado",
        default="active",
        required=True,
        tracking=True,
    )
    coverage_status = fields.Selection(
        [
            ("active", "Vigente"),
            ("expired", "Vencida"),
            ("exhausted", "Agotada"),
            ("cancelled", "Cancelada"),
            ("replaced", "Reemplazada"),
        ],
        string="Cobertura",
        compute="_compute_coverage_status",
    )
    note = fields.Text(string="Notas", tracking=True)
    retention_until = fields.Date(
        string="Conservar hasta",
        readonly=True,
        copy=False,
        help="Fecha a partir de la cual el expediente puede eliminarse por retención.",
    )

    _sql_constraints = [
        (
            "positive_warranty_quantity",
            "CHECK(quantity > 0)",
            "La cantidad cubierta debe ser mayor que cero.",
        ),
        (
            "positive_warranty_duration",
            "CHECK(warranty_duration_days > 0)",
            "La duración de la garantía debe ser mayor que cero.",
        ),
        (
            "unique_warranty_source_line",
            "UNIQUE(pos_order_id, source_line_uuid)",
            "Ya existe una garantía para esta línea del ticket POS.",
        ),
    ]

    @api.depends("claim_ids")
    def _compute_claim_count(self):
        for warranty in self:
            warranty.claim_count = len(warranty.claim_ids)

    @api.depends("claim_ids.state", "claim_ids.quantity")
    def _compute_claim_quantities(self):
        for warranty in self:
            committed_claims = warranty.claim_ids.filtered(
                lambda claim: claim.state in ("approved", "replaced", "closed")
            )
            warranty.quantity_claimed = sum(committed_claims.mapped("quantity"))
            warranty.remaining_quantity = max(
                warranty.quantity - warranty.quantity_claimed,
                0.0,
            )

    @api.depends("expiration_date", "remaining_quantity", "state", "active")
    def _compute_coverage_status(self):
        today = fields.Date.context_today(self)
        for warranty in self:
            if warranty.state == "replaced":
                warranty.coverage_status = "replaced"
            elif not warranty.active or warranty.state == "cancelled":
                warranty.coverage_status = "cancelled"
            elif warranty.remaining_quantity <= 0:
                warranty.coverage_status = "exhausted"
            elif warranty.expiration_date and warranty.expiration_date < today:
                warranty.coverage_status = "expired"
            else:
                warranty.coverage_status = "active"

    @api.constrains("start_date", "sale_date", "expiration_date")
    def _check_warranty_dates(self):
        for warranty in self:
            if warranty.start_date < warranty.sale_date:
                raise ValidationError(_("El inicio de cobertura no puede ser anterior a la venta."))
            if warranty.expiration_date < warranty.start_date:
                raise ValidationError(_("El vencimiento no puede ser anterior al inicio de cobertura."))

    @api.constrains("pos_order_id", "pos_order_line_id", "product_id")
    def _check_source_line(self):
        for warranty in self:
            line = warranty.pos_order_line_id
            if line and (line.order_id != warranty.pos_order_id or line.product_id != warranty.product_id):
                raise ValidationError(_("La línea original no coincide con el ticket o la pieza de la garantía."))

    def _ensure_claimable(self):
        self.ensure_one()
        if self.state == "cancelled":
            raise UserError(_("La garantía está cancelada."))
        if self.coverage_status == "expired":
            raise UserError(_("La garantía ya venció el %s.") % self.expiration_date)
        if self.coverage_status == "exhausted":
            raise UserError(_("La cantidad cubierta ya fue utilizada en otra reclamación."))

    def action_register_claim(self):
        self.ensure_one()
        self._ensure_claimable()
        return {
            "type": "ir.actions.act_window",
            "name": _("Nueva reclamación"),
            "res_model": "pos.warranty.claim",
            "view_mode": "form",
            "view_id": self.env.ref(
                "pos_garantias_piezas.view_pos_warranty_claim_form"
            ).id,
            "target": "current",
            "context": {
                "default_warranty_id": self.id,
                "default_quantity": 1.0,
                "default_resolution": "replacement",
            },
        }

    def action_cancel_warranty(self):
        self.write({"active": False, "state": "cancelled"})

    def action_archive_replaced(self, retention_years=1):
        """Remove a fully replaced warranty from active POS/backend searches.

        The warranty record remains temporarily for the audit trail. The
        scheduled cleanup removes it after the same retention period as its
        claim, once the claim itself has been deleted.
        """
        today = fields.Date.context_today(self)
        self.write({
            "active": False,
            "state": "replaced",
            "retention_until": today + relativedelta(years=retention_years),
        })

    def action_view_claims(self):
        self.ensure_one()
        action = self.env.ref("pos_garantias_piezas.action_pos_warranty_claim").read()[0]
        action["domain"] = [("warranty_id", "=", self.id)]
        action["context"] = {"default_warranty_id": self.id}
        return action

    def _pos_export(self):
        """Small, stable payload used by the POS warranty screen."""
        self.ensure_one()
        return {
            "id": self.id,
            "name": self.name,
            "partner_id": self.partner_id.id,
            "partner_name": self.partner_id.display_name or _("Consumidor final"),
            "product_id": self.product_id.id,
            "product_name": self.product_id.display_name,
            "pos_order_id": self.pos_order_id.id,
            "ticket": self.pos_order_id.pos_reference or self.pos_order_id.name,
            "sale_date": str(self.sale_date or ""),
            "expiration_date": str(self.expiration_date or ""),
            "warranty_duration_days": self.warranty_duration_days,
            "quantity": self.quantity,
            "remaining_quantity": self.remaining_quantity,
            "coverage_status": self.coverage_status,
            "state": self.state,
            "claims": [
                {
                    "id": claim.id,
                    "name": claim.name,
                    "state": claim.state,
                    "claim_date": str(claim.claim_date or ""),
                    "quantity": claim.quantity,
                    "issue_description": claim.issue_description or "",
                    "diagnosis": claim.diagnosis or "",
                    "resolution": claim.resolution,
                    "resolution_note": claim.resolution_note or "",
                    "replacement_product_id": claim.replacement_product_id.id,
                    "replacement_product_name": claim.replacement_product_id.display_name or "",
                    "replacement_pos_order_id": claim.replacement_pos_order_id.id,
                    "replacement_ticket": (
                        claim.replacement_pos_order_id.pos_reference
                        or claim.replacement_pos_order_id.name
                        if claim.replacement_pos_order_id
                        else ""
                    ),
                }
                for claim in self.claim_ids.sorted(
                    key=lambda item: (item.claim_date, item.id), reverse=True
                )
            ],
        }

    @api.model
    def pos_search_warranties(self, term=""):
        """Search warranties for the POS operator without opening the backend."""
        term = (term or "").strip()
        domain = [("active", "=", True), ("company_id", "in", self.env.companies.ids)]
        if term:
            domain += [
                "|",
                "|",
                "|",
                "|",
                ("name", "ilike", term),
                ("source_line_uuid", "ilike", term),
                ("partner_id.name", "ilike", term),
                ("product_id.name", "ilike", term),
                ("pos_order_id.name", "ilike", term),
            ]
        records = self.search(domain, order="create_date desc, id desc", limit=100)
        return [record._pos_export() for record in records]

    @api.model
    def pos_search_replacement_products(self, term=""):
        """Search the complete POS-available catalog for a replacement."""
        term = (term or "").strip()
        domain = [
            ("active", "=", True),
            ("sale_ok", "=", True),
            ("available_in_pos", "=", True),
        ]
        if term:
            domain += [
                "|",
                "|",
                ("name", "ilike", term),
                ("default_code", "ilike", term),
                ("barcode", "ilike", term),
            ]
        products = self.env["product.product"].search(
            domain,
            order="name, id",
            limit=100,
        )
        return [
            {
                "id": product.id,
                "display_name": product.display_name,
                "default_code": product.default_code or "",
                "barcode": product.barcode or "",
            }
            for product in products
        ]

    @api.model
    def create_from_pos_line(self, line):
        """Create one idempotent warranty for a validated positive POS line."""
        product_template = line.product_id.product_tmpl_id
        if not product_template.warranty_enabled or product_template.warranty_duration_days <= 0:
            return self.browse()
        if line.qty <= 0 or line.refunded_orderline_id:
            return self.browse()

        source_uuid = line.uuid or "line:%s" % line.id
        existing = self.search(
            [
                ("pos_order_id", "=", line.order_id.id),
                ("source_line_uuid", "=", source_uuid),
            ],
            limit=1,
        )
        if existing:
            return existing

        sale_date = fields.Datetime.to_datetime(line.order_id.date_order).date()
        duration = product_template.warranty_duration_days
        values = {
            "product_id": line.product_id.id,
            "pos_order_id": line.order_id.id,
            "pos_order_line_id": line.id,
            "source_line_uuid": source_uuid,
            "sale_date": sale_date,
            "start_date": sale_date,
            "expiration_date": sale_date + timedelta(days=duration),
            "warranty_duration_days": duration,
            "quantity": line.qty,
            "sale_unit_price": line.price_unit,
            "sale_amount": line.price_subtotal_incl,
        }
        try:
            with self.env.cr.savepoint():
                return self.create(values)
        except IntegrityError:
            existing = self.search(
                [
                    ("pos_order_id", "=", line.order_id.id),
                    ("source_line_uuid", "=", source_uuid),
                ],
                limit=1,
            )
            if existing:
                return existing
            raise

    @api.model
    def _cron_cleanup_retention(self):
        """Apply the operational retention policy for warranty records.

        Replaced claims are kept for one year. Expired warranties without a
        claim are kept for one month after expiration. The daily cron is
        intentionally idempotent so it is safe to run after a missed cycle.
        """
        today = fields.Date.context_today(self)
        Claim = self.env["pos.warranty.claim"]

        old_claims = Claim.search([
            ("claim_date", "<", today - relativedelta(years=1)),
        ])
        affected_warranties = old_claims.mapped("warranty_id")
        old_claims.unlink()

        expired_warranties = self.search([
            ("active", "=", True),
            ("expiration_date", "<=", today - relativedelta(months=1)),
            ("claim_ids", "=", False),
        ])
        expired_warranties.unlink()

        replaced_warranties = self.search([
            ("active", "=", False),
            ("state", "=", "replaced"),
            ("retention_until", "!=", False),
            ("retention_until", "<=", today),
            ("claim_ids", "=", False),
        ])
        replaced_warranties |= affected_warranties.filtered(
            lambda warranty: (
                warranty.exists()
                and not warranty.claim_ids
                and warranty.state == "replaced"
            )
        )
        replaced_warranties.unlink()
