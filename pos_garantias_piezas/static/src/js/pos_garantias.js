/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { Component, useState } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { ErrorPopup } from "@point_of_sale/app/errors/popups/error_popup";
import { AbstractAwaitablePopup } from "@point_of_sale/app/popup/abstract_awaitable_popup";
import { ConfirmPopup } from "@point_of_sale/app/utils/confirm_popup/confirm_popup";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { Order } from "@point_of_sale/app/store/models";
import { usePos } from "@point_of_sale/app/store/pos_hook";

function showWarrantyError(component, body) {
    component.popup.add(ErrorPopup, {
        title: _t("Garantías"),
        body: body || _t("No se pudo completar la operación."),
    });
}

function getErrorMessage(error) {
    return error?.data?.message || error?.message || _t("No se pudo completar la operación.");
}

class WarrantyClaimPopup extends AbstractAwaitablePopup {
    static template = "pos_garantias_piezas.WarrantyClaimPopup";
    static defaultProps = {
        title: _t("Registrar reclamación"),
        confirmText: _t("Registrar"),
        cancelText: _t("Cancelar"),
        warranty: null,
    };

    setup() {
        super.setup();
        this.state = useState({
            quantity: String(this.props.warranty?.remaining_quantity || 1),
            issueDescription: "",
            diagnosis: "",
            resolution: "replacement",
        });
    }

    getPayload() {
        return {
            quantity: Number(this.state.quantity || 0),
            issue_description: this.state.issueDescription.trim(),
            diagnosis: this.state.diagnosis.trim(),
            resolution: this.state.resolution,
        };
    }
}

class WarrantyProductPopup extends AbstractAwaitablePopup {
    static template = "pos_garantias_piezas.WarrantyProductPopup";
    static defaultProps = {
        title: _t("Seleccionar pieza sustituta"),
        cancelText: _t("Cancelar"),
        products: [],
        searchProducts: async () => [],
    };

    setup() {
        super.setup();
        this.state = useState({ search: "", products: this.props.products || [], loading: false, searched: false });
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
        this.props.close({ confirmed: true, payload: product });
    }
}

class WarrantySearchPopup extends AbstractAwaitablePopup {
    static template = "pos_garantias_piezas.WarrantySearchPopup";
    static defaultProps = {
        title: _t("Garantías en Punto de Venta"),
        cancelText: _t("Cerrar"),
        searchWarranties: async () => [],
    };

    setup() {
        super.setup();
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
        this.props.close({ confirmed: true, payload: { warranty, action, claim } });
    }
}

class WarrantyButton extends Component {
    static template = "pos_garantias_piezas.WarrantyButton";

    setup() {
        this.pos = usePos();
        this.orm = useService("orm");
        this.popup = useService("popup");
        this.notification = useService("pos_notification");
    }

    async searchWarranties(term) {
        return await this.orm.call("pos.warranty", "pos_search_warranties", [term]);
    }

    async searchReplacementProducts(term) {
        return await this.orm.call(
            "pos.warranty",
            "pos_search_replacement_products",
            [term]
        );
    }

    async click() {
        let result;
        try {
            result = await this.popup.add(WarrantySearchPopup, {
                searchWarranties: (term) => this.searchWarranties(term),
            });
        } catch (error) {
            return showWarrantyError(this, getErrorMessage(error));
        }
        if (!result.confirmed || !result.payload) {
            return;
        }
        const { warranty, action, claim } = result.payload;
        if (action === "claim") {
            return this.registerClaim(warranty);
        }
        if (action === "approve") {
            return this.approveClaim(claim);
        }
        if (action === "reject") {
            return this.rejectClaim(claim);
        }
        if (action === "replacement") {
            return this.prepareReplacement(warranty, claim);
        }
    }

    async registerClaim(warranty) {
        const result = await this.popup.add(WarrantyClaimPopup, { warranty });
        if (!result.confirmed || !result.payload) {
            return;
        }
        const payload = result.payload;
        if (!payload.issue_description || payload.quantity <= 0) {
            return showWarrantyError(this, _t("Capture la falla y una cantidad válida."));
        }
        try {
            const [, claimId] = await this.orm.call(
                "pos.warranty.claim",
                "pos_register_claim",
                [warranty.id, payload]
            );
            this.notification.add(_t("Reclamación registrada."), { type: "success" });
            const approval = await this.popup.add(ConfirmPopup, {
                title: _t("Reclamación recibida"),
                body: _t("¿Desea aprobarla ahora para continuar con el reemplazo?"),
                confirmText: _t("Aprobar"),
                cancelText: _t("Dejar recibida"),
            });
            if (approval.confirmed) {
                await this.approveClaim({ id: claimId });
            }
        } catch (error) {
            showWarrantyError(this, getErrorMessage(error));
        }
    }

    async approveClaim(claim) {
        try {
            await this.orm.call("pos.warranty.claim", "pos_approve_claim", [claim.id]);
            this.notification.add(_t("Reclamación aprobada."), { type: "success" });
        } catch (error) {
            showWarrantyError(this, getErrorMessage(error));
        }
    }

    async rejectClaim(claim) {
        const result = await this.popup.add(ConfirmPopup, {
            title: _t("Rechazar reclamación"),
            body: _t("¿Confirma que la garantía no procede?"),
            confirmText: _t("Rechazar"),
            cancelText: _t("Cancelar"),
        });
        if (!result.confirmed) {
            return;
        }
        try {
            await this.orm.call("pos.warranty.claim", "pos_reject_claim", [claim.id]);
            this.notification.add(_t("Reclamación rechazada."), { type: "warning" });
        } catch (error) {
            showWarrantyError(this, getErrorMessage(error));
        }
    }

    async prepareReplacement(warranty, claim) {
        const order = this.pos.get_order();
        if (!order || order.get_orderlines().length || order.pos_warranty_replacement_payload) {
            return showWarrantyError(
                this,
                _t("Inicie una orden nueva y vacía para entregar el reemplazo.")
            );
        }
        const products = this.pos.db?.get_product_by_category?.(0) || [];
        const result = await this.popup.add(WarrantyProductPopup, {
            products,
            searchProducts: (term) => this.searchReplacementProducts(term),
        });
        if (!result.confirmed || !result.payload) {
            return;
        }
        let replacementProduct;
        try {
            replacementProduct = await this.pos.getProductById(result.payload.id);
        } catch (error) {
            return showWarrantyError(this, getErrorMessage(error));
        }
        if (!replacementProduct) {
            return showWarrantyError(this, _t("La pieza seleccionada no está disponible en esta sesión POS."));
        }
        const quantity = Number(claim.quantity || 1);
        try {
            await order.add_product(replacementProduct, {
                price: 0,
                quantity,
                merge: false,
                extras: { warranty_replacement: true },
            });
        } catch (error) {
            return showWarrantyError(this, getErrorMessage(error));
        }
        const line = order.get_selected_orderline();
        if (line) {
            line.set_unit_price(0);
            line.warranty_replacement = true;
            line.set_customer_note(
                `${_t("REEMPLAZO DE GARANTÍA")} ${warranty.name} · ${claim.name}`
            );
        }
        order.pos_warranty_replacement_payload = {
            claim_id: claim.id,
            replacement_product_id: replacementProduct.id,
            operation_uid: order.uid,
        };
        order.save_to_db();
        this.notification.add(
            _t("Pieza agregada sin cargo. Valide la orden para registrar el reemplazo."),
            { type: "info" }
        );
    }
}

patch(Order.prototype, {
    init_from_JSON(json) {
        super.init_from_JSON(...arguments);
        this.pos_warranty_replacement_payload = json.pos_warranty_replacement_payload || null;
    },

    export_as_JSON() {
        const json = super.export_as_JSON(...arguments);
        if (this.pos_warranty_replacement_payload) {
            json.pos_warranty_replacement_payload = this.pos_warranty_replacement_payload;
        }
        return json;
    },

    removeOrderline(line) {
        const result = super.removeOrderline(...arguments);
        if (line?.warranty_replacement) {
            this.pos_warranty_replacement_payload = null;
        }
        return result;
    },
});

ProductScreen.addControlButton({ component: WarrantyButton, condition: () => true });
