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
- `inventory/` - Medicines, categories, suppliers, stocks, and stock alerts (`/inventory/`)
- `accounts/` - Log in/out, roles, audit logs, settings (`/accounts/`)
- `pos/` - Point-of-sale app (`/pos/`)
- Admin site: `/admin/` (create a superuser with `python manage.py createsuperuser`)

Navigation uses a vendored Turbo Drive build (`frontend/static/js/turbo.js`). Clicking sidebar links swaps only the page body, so the sidebar stays mounted and does not blink. Forms still use normal Django submissions so validation and redirects behave as before.

## Pages

| Page | URL |
| --- | --- |
| Dashboard | `/` |
| Point of Sale | `/pos/` (all signed-in users; scan/search medicines, build a cart, and complete sales) |
| Transactions | `/pos/transactions/` (searchable history of completed sales with printable receipts) |
| Medicines | `/inventory/medicines/` |
| Categories | `/inventory/categories/` (add/edit/delete for administrators only; read-only for pharmacists and cashiers) |
| Suppliers | `/inventory/suppliers/` (add/edit/delete for administrators only; read-only for pharmacists and cashiers) |
| Stocks | `/inventory/stocks/` (add/edit/delete batch records for administrators only; search by medicine/batch, filter by category and expiry status) |
| Alerts | Bell icon in the top bar on every page (expired batches, near-expiry batches, and low-stock medicines; filterable by type) |
| Roles | `/accounts/roles/` (superusers and Administrators only; role overview and staff user list with search, role filter, add/edit; superusers are managed in Django admin) |
| Audit Logs | `/accounts/audit-logs/` (superusers and Administrators only; sign-in/sign-out/failed sign-in plus add/edit/delete with before/after descriptions) |
| Accounts & Settings | `/accounts/settings/` (profile, role, and change password) |

All pages above require authentication. Anonymous visitors are redirected to `/accounts/login/?next=<page>`. Only the login page is public; the Django admin keeps its own login at `/admin/login/`.

There is no public signup. Administrators create users in `/admin/` and can assign them to groups such as **Pharmacist** and **Cashier**. The groups `Administrator`, `Pharmacist`, and `Cashier` are created automatically by a migration.

## Medicines

- Category and Supplier are optional. Leave them blank to save the medicine, then fill them in later while editing — or type a new name in **Add New Category** / **Add New Supplier** to create one on the spot.
- Only administrators (superusers / `Administrator` group) can add, edit, and delete medicines, categories, suppliers, and stock. Pharmacists and cashiers have read-only access.
- Edit at `/inventory/medicines/<id>/edit/` and delete at `/inventory/medicines/<id>/delete/`.
- Barcodes are assigned when stock is received: open **Stocks**, choose **Add Stock**, and use the optional **Register Barcode** field. A medicine can have several barcodes; type one per line. The field also accepts a USB scanner in HID/keyboard mode.
- Barcodes are no longer entered or shown on the medicine form/list; they stay linked to the medicine so POS lookups keep working.
- Barcode lookup for POS: `/inventory/barcode-lookup/?barcode=<code>` returns JSON medicine details (requires login).

## Point of Sale

- Open `/pos/` from the sidebar. All signed-in users (Administrator, Pharmacist, and Cashier) can ring up sales.
- The POS opens with the barcode field focused; toggle full-screen mode with **Ctrl+F11** or the full-screen button in the scanner header. The field also shows a green **Barcode ready** indicator.
- Keyboard shortcuts (function keys left to right): **F1** focus the scanner, **F3** select the most recent cart item and its Qty field, **F5** focus discount, **F6** focus payment method, **F7** focus amount paid, **F8** View Receipt and **F9** New Sale from the completion dialog, **Ctrl+F11** toggle full-screen POS. On the receipt page, **F9** starts a new sale and **Ctrl+P** opens the print-ready PDF. Other keys: **Esc** close a dropdown or dialog, **Delete** remove the selected cart item (same as its trash button), **↑/↓** highlight a search result, **Enter** add it, **Ctrl+Enter** complete the transaction, **+/-** change the highlighted result's quantity, and **?** show the shortcut list. Press **?** anywhere outside an input to view the list.
- Quantity is always editable: set it per search result before adding, change it directly in any cart row's Qty field, or scan the same medicine again to merge it into one cart line. On prefilled number fields, the keyboard's up/down arrows also work natively.
- Search by brand name, generic name, or barcode from the dropdown. USB barcode scanners in HID/keyboard mode type directly into the field and submit on Enter (fast scanner input is also detected automatically).
- An exact registered barcode adds the medicine immediately. Unregistered barcodes and insufficient stock show inline feedback. Scanning a medicine already in the cart increases its quantity instead of creating a duplicate line.
- When a medicine has several batches, choose the batch in the result row. The default is the earliest-expiring batch with available stock (FEFO). Cart quantities are limited to the selected batch's remaining stock.
- The left column holds the scanner and cart; the right column is a fixed checkout panel. All money values use Philippine Peso (₱) formatting.
- The checkout panel shows Subtotal, Discount (%), Discount amount, and Total. Discount is a percentage from 0 to 100; leave it at 0 for no discount. The peso discount, total, and change are calculated automatically as the cart or discount changes.
- Checkout rejects a discount outside 0-100%, an insufficient payment, or stock that changed since the item was added. Stock is checked again inside a database transaction before the sale is saved.
- A completed sale saves a `Sale` with `SaleItem` lines and an automatically generated invoice (`INV-YYYYMMDD-0001`) and OR number (`OR-YYYY-0001`), deducts stock atomically, clears the cart, shows a success notification, and writes an **Added** entry to Audit Logs.
- The receipt at `/pos/receipt/<id>/` shows the OR number as the primary reference and the invoice as a smaller `Ref.` line, followed by date/time, itemized medicines with batch numbers, totals, payment details, and cashier. The receipt includes **New Sale** (clears the session cart only, then reopens the POS in full-screen) and **Print** actions.
- The **Print** action at `/pos/receipt/<id>/pdf/` generates a server-side PDF whose page is exactly 58 mm wide and as tall as the sale requires (a 30-item receipt is one ~582 mm page). It bypasses browser pagination entirely, so long receipts are never cut off. Print the PDF at **100% / Actual size** with the printer set to 58 mm roll paper; do not use "Fit to page". This requires the `reportlab` dependency in `requirements.txt`.
- Completed transactions remain viewable and printable at `/pos/transactions/`. This history does not modify saved sales.
- The cart is stored in the user's session. Sales records are also available in Django admin at `/admin/pos/sale/`.
