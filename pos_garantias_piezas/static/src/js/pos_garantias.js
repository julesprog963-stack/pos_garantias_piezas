/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dialog } from "@web/core/dialog/dialog";
import { patch } from "@web/core/utils/patch";
import { Component, useState } from "@odoo/owl";
import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { PosOrder } from "@point_of_sale/app/models/pos_order";
import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";

function showWarrantyError(component, body) {
    component.dialog.add(AlertDialog, {
        title: _t("Garantías"),
        body: body || _t("No se pudo completar la operación."),
    });
}

function getErrorMessage(error) {
    return error?.data?.message || error?.message || _t("No se pudo completar la operación.");
}

function decodePayload(payload) {
    if (!payload) {
        return null;
    }
    if (typeof payload !== "string") {
        return payload;
    }
    try {
        return JSON.parse(payload);
    } catch {
        return null;
    }
}

class WarrantyClaimPopup extends Component {
    static template = "pos_garantias_piezas.WarrantyClaimPopup";
    static components = { Dialog };
    static props = {
        close: Function,
        getPayload: Function,
        warranty: Object,
        title: { type: String, optional: true },
        confirmText: { type: String, optional: true },
        cancelText: { type: String, optional: true },
    };
    static defaultProps = {
        title: _t("Registrar reclamación"),
        confirmText: _t("Registrar"),
        cancelText: _t("Cancelar"),
    };

    setup() {
        this.state = useState({
            quantity: String(this.props.warranty?.remaining_quantity || 1),
            issueDescription: "",
            diagnosis: "",
            resolution: "replacement",
        });
    }

    confirm() {
        this.props.getPayload({
            quantity: Number(this.state.quantity || 0),
            issue_description: this.state.issueDescription.trim(),
            diagnosis: this.state.diagnosis.trim(),
            resolution: this.state.resolution,
        });
        this.props.close();
    }

    cancel() {
        this.props.close();
    }
}

class WarrantyProductPopup extends Component {
    static template = "pos_garantias_piezas.WarrantyProductPopup";
    static components = { Dialog };
    static props = {
        close: Function,
        getPayload: Function,
        products: Array,
        searchProducts: Function,
        title: { type: String, optional: true },
        cancelText: { type: String, optional: true },
    };
    static defaultProps = {
        title: _t("Seleccionar pieza sustituta"),
        cancelText: _t("Cancelar"),
    };

    setup() {
        this.state = useState({
            search: "",
            products: this.props.products || [],
            loading: false,
            searched: false,
        });
        this.search();
    }

    get filteredProducts() {
        const term = this.state.search.trim().toLowerCase();
        return (this.state.products || [])
            .filter((product) => {
                if (!term) {
                    return true;
                }
                return [product.display_name, product.default_code, product.barcode]
                    .filter(Boolean)
                    .some((value) => String(value).toLowerCase().includes(term));
            })
            .sort((left, right) =>
                (left.display_name || "").localeCompare(right.display_name || "")
            )
            .slice(0, 60);
    }

    async search() {
        if (this.state.loading) {
            return;
        }
        this.state.loading = true;
        try {
            this.state.products = await this.props.searchProducts(this.state.search.trim());
            this.state.searched = true;
        } finally {
            this.state.loading = false;
        }
    }

    async onKeyup(event) {
        if (event.key === "Enter") {
            await this.search();
        }
    }

    scheduleSearch() {
        clearTimeout(this.searchTimer);
        this.searchTimer = setTimeout(() => this.search(), 250);
    }

    select(product) {
        this.props.getPayload(product);
        this.props.close();
    }

    cancel() {
        this.props.close();
    }
}

class WarrantySearchPopup extends Component {
    static template = "pos_garantias_piezas.WarrantySearchPopup";
    static components = { Dialog };
    static props = {
        close: Function,
        getPayload: Function,
        searchWarranties: Function,
        title: { type: String, optional: true },
        cancelText: { type: String, optional: true },
    };
    static defaultProps = {
        title: _t("Garantías en Punto de Venta"),
        cancelText: _t("Cerrar"),
    };

    setup() {
        this.state = useState({ term: "", records: [], loading: false, searched: false, error: "" });
        this.search();
    }

    async search() {
        if (this.state.loading) {
            return;
        }
        this.state.loading = true;
        this.state.error = "";
        try {
            this.state.records = await this.props.searchWarranties(this.state.term.trim());
            this.state.searched = true;
        } catch (error) {
            this.state.records = [];
            this.state.searched = true;
            this.state.error = getErrorMessage(error);
        } finally {
            this.state.loading = false;
        }
    }

    async onKeyup(event) {
        if (event.key === "Enter") {
            await this.search();
        }
    }

    activeClaim(warranty) {
        return (warranty.claims || []).find((claim) =>
            ["received", "approved"].includes(claim.state)
        );
    }

    stateLabel(state) {
        return {
            received: _t("Recibida"),
            approved: _t("Aprobada"),
            rejected: _t("Rechazada"),
            replaced: _t("Reemplazada"),
            closed: _t("Cerrada"),
        }[state] || state;
    }

    coverageLabel(status) {
        return {
            active: _t("Vigente"),
            expired: _t("Vencida"),
            exhausted: _t("Agotada"),
            cancelled: _t("Cancelada"),
            replaced: _t("Reemplazada"),
        }[status] || status;
    }

    select(warranty, action, claim = null) {
        this.props.getPayload({ warranty, action, claim });
        this.props.close();
    }

    cancel() {
        this.props.close();
    }
}

class ConfirmationPopup extends Component {
    static template = "pos_garantias_piezas.ConfirmationPopup";
    static components = { Dialog };
    static props = {
        close: Function,
        getPayload: Function,
        title: String,
        body: String,
        confirmText: String,
        cancelText: String,
    };

    confirm() {
        this.props.getPayload(true);
        this.props.close();
    }

    cancel() {
        this.props.getPayload(false);
        this.props.close();
    }
}

patch(PosOrderline.prototype, {
    setup(vals) {
        super.setup(...arguments);
        this.warranty_replacement = Boolean(vals?.warranty_replacement);
    },
});

patch(ControlButtons.prototype, {
    async clickWarranty() {
        let result;
        try {
            result = await makeAwaitable(this.dialog, WarrantySearchPopup, {
                searchWarranties: (term) =>
                    this.pos.data.call("pos.warranty", "pos_search_warranties", [term]),
            });
        } catch (error) {
            return showWarrantyError(this, getErrorMessage(error));
        }
        if (!result) {
            return;
        }
        const { warranty, action, claim } = result;
        if (action === "claim") {
            return this.registerWarrantyClaim(warranty);
        }
        if (action === "approve") {
            return this.approveWarrantyClaim(claim);
        }
        if (action === "reject") {
            return this.rejectWarrantyClaim(claim);
        }
        if (action === "replacement") {
            return this.prepareWarrantyReplacement(warranty, claim);
        }
    },

    async registerWarrantyClaim(warranty) {
        const payload = await makeAwaitable(this.dialog, WarrantyClaimPopup, { warranty });
        if (!payload) {
            return;
        }
        if (!payload.issue_description || payload.quantity <= 0) {
            return showWarrantyError(this, _t("Capture la falla y una cantidad válida."));
        }
        try {
            const [, claimId] = await this.pos.data.call(
                "pos.warranty.claim",
                "pos_register_claim",
                [warranty.id, payload]
            );
            this.notification.add(_t("Reclamación registrada."), { type: "success" });
            const approval = await this.dialogConfirmation(
                _t("Reclamación recibida"),
                _t("¿Desea aprobarla ahora para continuar con el reemplazo?")
            );
            if (approval) {
                await this.approveWarrantyClaim({ id: claimId });
            }
        } catch (error) {
            showWarrantyError(this, getErrorMessage(error));
        }
    },

    async dialogConfirmation(title, body) {
        return await makeAwaitable(this.dialog, ConfirmationPopup, {
            title,
            body,
            confirmText: _t("Aprobar"),
            cancelText: _t("Dejar recibida"),
        });
    },

    async approveWarrantyClaim(claim) {
        try {
            await this.pos.data.call("pos.warranty.claim", "pos_approve_claim", [claim.id]);
            this.notification.add(_t("Reclamación aprobada."), { type: "success" });
        } catch (error) {
            showWarrantyError(this, getErrorMessage(error));
        }
    },

    async rejectWarrantyClaim(claim) {
        const confirmed = await makeAwaitable(this.dialog, ConfirmationPopup, {
            title: _t("Rechazar reclamación"),
            body: _t("¿Confirma que la garantía no procede?"),
            confirmText: _t("Rechazar"),
            cancelText: _t("Cancelar"),
        });
        if (!confirmed) {
            return;
        }
        try {
            await this.pos.data.call("pos.warranty.claim", "pos_reject_claim", [claim.id]);
            this.notification.add(_t("Reclamación rechazada."), { type: "warning" });
        } catch (error) {
            showWarrantyError(this, getErrorMessage(error));
        }
    },

    async prepareWarrantyReplacement(warranty, claim) {
        const order = this.pos.getOrder();
        if (!order || order.getOrderlines().length || order.pos_warranty_replacement_payload) {
            return showWarrantyError(
                this,
                _t("Inicie una orden nueva y vacía para entregar el reemplazo.")
            );
        }
        const products = this.pos.models["product.product"].getAll();
        const selected = await makeAwaitable(this.dialog, WarrantyProductPopup, {
            products,
            searchProducts: (term) =>
                this.pos.data.call("pos.warranty", "pos_search_replacement_products", [term]),
        });
        if (!selected) {
            return;
        }
        const replacementProduct = this.pos.models["product.product"].get(selected.id);
        if (!replacementProduct) {
            return showWarrantyError(
                this,
                _t("La pieza seleccionada no está disponible en esta sesión POS.")
            );
        }
        const quantity = Number(claim.quantity || 1);
        try {
            const line = await this.pos.addLineToCurrentOrder(
                {
                    product_id: replacementProduct,
                    product_tmpl_id: replacementProduct.product_tmpl_id,
                    price_unit: 0,
                    qty: quantity,
                    warranty_replacement: true,
                },
                {},
                false
            );
            if (line) {
                line.setUnitPrice(0);
                line.warranty_replacement = true;
                line.setCustomerNote(
                    `${_t("REEMPLAZO DE GARANTÍA")} ${warranty.name} · ${claim.name}`
                );
            }
        } catch (error) {
            return showWarrantyError(this, getErrorMessage(error));
        }
        order.pos_warranty_replacement_payload = {
            claim_id: claim.id,
            replacement_product_id: replacementProduct.id,
            operation_uid: order.uuid,
        };
        this.notification.add(
            _t("Pieza agregada sin cargo. Valide la orden para registrar el reemplazo."),
            { type: "info" }
        );
    },
});

patch(PosOrder.prototype, {
    setup(vals) {
        super.setup(...arguments);
        this.pos_warranty_replacement_payload = decodePayload(
            vals?.pos_warranty_replacement_payload
        );
    },

    serialize() {
        const data = super.serialize(...arguments);
        if (this.pos_warranty_replacement_payload) {
            data.pos_warranty_replacement_payload = this.pos_warranty_replacement_payload;
        }
        return data;
    },

    removeOrderline(line) {
        const result = super.removeOrderline(...arguments);
        if (line?.warranty_replacement) {
            this.pos_warranty_replacement_payload = null;
        }
        return result;
    },
});
