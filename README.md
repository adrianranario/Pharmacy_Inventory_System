# Pharmacy Inventory System & POS

A Django project for managing pharmacy inventory and point-of-sale operations.

## Setup

```powershell
# Activate the virtual environment
.\.venv\Scripts\Activate.ps1

# Install dependencies (first time only)
pip install -r requirements.txt

# Apply database migrations
python manage.py migrate

# Run the development server
python manage.py runserver
```

## Structure

- `pharmacy_inventory/` - Django project settings and root URLs
- `frontend/` - Shared templates (`templates/`) and static assets (`static/css`, `static/js`, `static/images`)
- `dashboard/` - Dashboard page (`/`)
- `inventory/` - Medicines, categories, suppliers, stocks, alerts (`/inventory/`)
- `accounts/` - Log in/out, roles, audit logs, settings (`/accounts/`)
- `pos/` - Point-of-sale app (`/pos/`)
- Admin site: `/admin/` (create a superuser with `python manage.py createsuperuser`)

## Pages

| Page | URL |
| --- | --- |
| Dashboard | `/` |
| Point of Sale | `/pos/` (all signed-in users; scan/search medicines, build a cart, and complete sales) |
| Transactions | `/pos/transactions/` (searchable history of completed sales with printable receipts) |
| Medicines | `/inventory/medicines/` |
| Categories | `/inventory/categories/` (add/edit/delete for admins and pharmacists) |
| Suppliers | `/inventory/suppliers/` (add/edit/delete for admins and pharmacists) |
| Stocks | `/inventory/stocks/` (add/edit/delete batch records for admins and pharmacists; search by medicine/batch, filter by category and expiry status) |
| Alerts | `/inventory/alerts/` (expired batches, near-expiry batches, and low-stock medicines; filterable) |
| Roles | `/accounts/roles/` (superusers and Administrators only; role overview and staff user list with search, role filter, add/edit; superusers are managed in Django admin) |
| Audit Logs | `/accounts/audit-logs/` (superusers and Administrators only; sign-in/sign-out/failed sign-in plus add/edit/delete with before/after descriptions) |
| Accounts & Settings | `/accounts/settings/` (profile, role, and change password) |

All pages above require authentication. Anonymous visitors are redirected to `/accounts/login/?next=<page>`. Only the login page is public; the Django admin keeps its own login at `/admin/login/`.

There is no public signup. Administrators create users in `/admin/` and can assign them to groups such as **Pharmacist** and **Cashier**. The groups `Administrator`, `Pharmacist`, and `Cashier` are created automatically by a migration.

## Medicines

- Category and Supplier are optional. Leave them blank to save the medicine, then fill them in later while editing — or type a new name in **Add New Category** / **Add New Supplier** to create one on the spot.
- Administrators (superusers / `Administrator` group) and users in the `Pharmacist` group can add, edit, and delete medicines. Cashiers cannot.
- Edit at `/inventory/medicines/<id>/edit/` and delete at `/inventory/medicines/<id>/delete/`.
- **Register Medicine Barcode** is optional — save the medicine first and add barcodes later by editing it. A medicine can have several barcodes; type or scan one per line. Removing a barcode on edit also frees it for reuse.
- The same field supports manual typing, a USB scanner in HID/keyboard mode, and **Scan with Camera** (1D/2D) via the browser's `html5-qrcode` library. Camera access requires `localhost` or HTTPS. No extra Python package is needed.
- Barcode lookup for POS: `/inventory/barcode-lookup/?barcode=<code>` returns JSON medicine details (requires login).

## Point of Sale

- Open `/pos/` from the sidebar. All signed-in users (Administrator, Pharmacist, and Cashier) can ring up sales.
- The POS opens in an immersive full-screen layout (sidebar and top bar hidden) with the barcode field focused. Toggle full-screen mode with **F4** or the full-screen button in the scanner header. The field also shows a green **Barcode ready** indicator.
- Keyboard shortcuts: **F1** focus the scanner, **F2** select the most recent cart item and its Qty field, **Delete** remove the selected cart item (same as its trash button), **↑/↓** highlight a search result, **+/-** change the highlighted result's quantity, **Enter** add it, **F5** focus discount, **F6** focus payment method, **F7** focus amount paid, **Ctrl+Enter** complete the transaction, **F8** New Sale and **F9** View Receipt from the completion dialog, **F4** toggle full-screen POS, **?** show the shortcut list, and **Esc** close a dropdown or dialog. Press **?** anywhere outside an input to view the list.
- Quantity is always editable: set it per search result before adding, change it directly in any cart row's Qty field, or scan the same medicine again to merge it into one cart line. On prefilled number fields, the keyboard's up/down arrows also work natively.
- Search by brand name, generic name, or barcode from the dropdown. USB barcode scanners in HID/keyboard mode type directly into the field and submit on Enter (fast scanner input is also detected automatically). The camera button is available as an optional scanner.
- An exact registered barcode adds the medicine immediately. Unregistered barcodes and insufficient stock show inline feedback. Scanning a medicine already in the cart increases its quantity instead of creating a duplicate line.
- When a medicine has several batches, choose the batch in the result row. The default is the earliest-expiring batch with available stock (FEFO). Cart quantities are limited to the selected batch's remaining stock.
- The left column holds the scanner and cart; the right column is a fixed checkout panel. All money values use Philippine Peso (₱) formatting.
- The checkout panel shows Subtotal, Discount (%), Discount amount, and Total. Discount is a percentage from 0 to 100; leave it at 0 for no discount. The peso discount, total, and change are calculated automatically as the cart or discount changes. VAT Exempt has been removed — all new sales include VAT.
- Checkout rejects a discount outside 0-100%, an insufficient payment, an overlong customer name, or stock that changed since the item was added. Stock is checked again inside a database transaction before the sale is saved.
- A completed sale saves a `Sale` with `SaleItem` lines and an automatically generated invoice (`INV-YYYYMMDD-0001`) and OR number (`OR-YYYY-0001`), deducts stock atomically, clears the cart, shows a success notification, and writes an **Added** entry to Audit Logs.
- The receipt at `/pos/receipt/<id>/` shows the OR number as the primary reference and the invoice as a smaller `Ref.` line, followed by date/time, itemized medicines with batch numbers, totals, payment details, cashier, customer, and a VAT breakdown. New sales are always VATable; any older VAT-exempt records still show zero VATable sales and zero VAT. The receipt includes **New Sale** (clears the session cart only) and **Print** actions, plus a print stylesheet for 58mm/80mm paper.
- Completed transactions remain viewable and printable at `/pos/transactions/`. This history does not modify saved sales.
- The cart is stored in the user's session. Sales records are also available in Django admin at `/admin/pos/sale/`.
