# POS Part Warranties

Free Odoo 17 module for registering product warranties from Point of Sale,
receiving warranty claims and documenting approved replacements.

## Features

- Creates one warranty record per eligible positive POS order line.
- Keeps the original ticket, customer, product, dates, quantity and line UUID.
- Searches active warranties from the POS interface.
- Registers, approves or rejects claims with server-side validation.
- Delivers a replacement through a zero-price POS order.
- Archives the replaced warranty and creates a new warranty for the replacement
  product when that product has warranty coverage configured.
- Includes daily retention cleanup for replaced and expired records.

## Installation

1. Copy the `pos_garantias_piezas` directory into an Odoo 17 addons path.
2. Restart Odoo and update the Apps list.
3. Install **POS Part Warranties**.

## Configuration

Open a sellable POS product and enable **Offers warranty**. Set a positive
number of coverage days. The product must be available in the POS.

## Operational flow

1. Validate a POS sale containing a warranty-enabled product.
2. Open **Point of Sale → Warranties** or use the POS warranty button.
3. Register the customer claim and select its expected resolution.
4. Approve the claim after reviewing the reported failure and diagnosis.
5. For a replacement, create a new empty POS order, add the replacement piece
   at zero price and validate the order.
6. Review the generated replacement warranty and the stock picking created by
   the standard POS inventory flow.

## Retention and inventory limits

Claim records are retained for one year after their retention date. Expired
warranties without claims are eligible for cleanup one month after expiration.
The module moves the replacement product through the standard POS stock flow;
it does not automatically quarantine, return or scrap the defective product.

## Compatibility and support

- Odoo 17 only.
- Intended for Odoo.sh and on-premise deployments.
- Not compatible with Odoo Online because it contains Python and JavaScript.
- Support is provided through the repository issue tracker.

## License

LGPL-3. See [LICENSE](LICENSE).

## Flujo incluido

1. En el producto se activa **Ofrece garantía** y se define la duración en días.
2. Al validar una orden POS, el módulo crea una garantía por línea positiva de
   producto configurado. El registro conserva cliente, pieza, ticket original,
   fechas, cantidad, importe y UUID de la línea POS.
3. Desde la garantía se registra una reclamación con la falla reportada y el
   diagnóstico.
4. Un usuario POS puede aprobar o rechazar la reclamación. La aprobación valida
   la vigencia y el saldo de cantidad cubierta.
5. Para resolver por reemplazo se selecciona la pieza sustituta y se valida el
   ticket POS a precio cero. La garantía anterior se archiva inmediatamente
   fuera del POS y la reclamación queda disponible para auditoría.
6. El ticket de reemplazo genera una nueva garantía con su propio periodo,
   siempre que la pieza sustituta tenga garantía configurada.

## Decisiones de esta primera versión

- La cobertura se identifica por producto y ticket; el número de serie o lote
  no es obligatorio.
- La fecha de vencimiento es la fecha de venta más los días configurados.
- El modelo es independiente de `pos_encargos` y de los módulos de vales.
- La creación de garantías es idempotente por orden y UUID de línea POS, para
  tolerar reintentos de sincronización.
- Las reglas de compañía restringen los expedientes a las compañías permitidas
  del usuario.

## Inventario y retención

- El inventario lo mueve el flujo estándar del POS: la pieza sustituta sale al
  validar el ticket, en tiempo real o al cierre de sesión según la
  configuración del POS. La pieza defectuosa no se devuelve automáticamente a
  una ubicación de cuarentena.
- Las garantías reemplazadas dejan de aparecer en el POS y en las vistas
  activas del backend, pero permanecen temporalmente junto con su reclamación.
- Las reclamaciones se conservan un año para auditoría. Las garantías vencidas
  sin reclamación se conservan un mes después de su vencimiento. Un cron diario
  elimina los registros que ya cumplieron su periodo.
