{
    "name": "POS Part Warranties",
    "summary": "Manage product warranties and claims directly from Odoo Point of Sale.",
    "description": """
POS Part Warranties
===================

Creates warranty records from eligible POS sales, provides a POS warranty
search and claim flow, and documents approved product replacements. A
replacement POS order archives the original warranty and starts a new warranty
period for the replacement product when warranty coverage is configured.
    """,
    "version": "19.0.1.0.0",
    "category": "Point of Sale",
    "author": "JDA SOLUTIONS",
    "maintainer": "JDA SOLUTIONS",
    "license": "LGPL-3",
    "depends": ["point_of_sale", "product", "mail"],
    "images": [
        "static/description/main_screenshot.png",
        "static/description/backend-warranty-list.png",
        "static/description/product-warranty-config.png",
        "static/description/pos-warranty-search.png",
        "static/description/pos-claim-approved.png",
        "static/description/pos-replacement-search.png",
        "static/description/pos-new-warranty.png",
    ],
    "assets": {
        "point_of_sale._assets_pos": [
            "pos_garantias_piezas/static/src/js/pos_garantias.js",
            "pos_garantias_piezas/static/src/xml/pos_garantias.xml",
        ],
    },
    "data": [
        "security/pos_garantias_security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "data/ir_cron_data.xml",
        "views/product_template_views.xml",
        "views/pos_order_views.xml",
        "views/pos_warranty_views.xml",
        "views/pos_warranty_claim_views.xml",
        "views/menu_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
