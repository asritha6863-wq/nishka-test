# Nishka One ↔ JewelStep — Live Sales API Specification

**Purpose:** let Nishka One pull daily sales automatically from the JewelStep ERP (`https://apinishka.jewelstep.com`) instead of the manual Gold / Diamond Excel uploads.
**Audience:** JewelStep implementation team (vendor) and Nishka IT.
**Owner:** Nishka Jewellery — IT / Operations.
**Version:** 1.0 · June 2026

---

## 1. What we need in one paragraph

Expose **one read-only HTTPS endpoint** that returns invoice **line items** (one row per article sold or returned) for a date range, with the **same columns we already receive in the daily Sales Excel**. Support **incremental sync** (rows changed since a timestamp), **pagination**, and **token authentication**. Nishka One will call it every 30 minutes and at 07:00 UAE for the previous day's close.

---

## 2. Authentication

| Item | Requirement |
|---|---|
| Transport | HTTPS only (TLS 1.2+) |
| Method | Long-lived **API token** sent as header `X-API-Token: <token>` (already supported by JewelStep). JWT two-step sign-in (`/signIn`) is acceptable as a fallback — Nishka One already stores `crid`, `branch_id`, `company_id`, `financial_year_id`. |
| Scope | Read-only. Token must be revocable and rotatable from the JewelStep admin. |
| IP allow-list (optional) | Nishka One backend egress IPs will be shared on request. |
| Rate limit | ≥ 60 requests / minute for the Nishka token. Return `429` with `Retry-After` when exceeded. |

---

## 3. Endpoint

```
GET /api/v1/sales/invoice-lines
```

### 3.1 Query parameters

| Param | Type | Required | Notes |
|---|---|---|---|
| `from_date` | `YYYY-MM-DD` | yes* | Invoice date (inclusive), UAE local date |
| `to_date` | `YYYY-MM-DD` | yes* | Invoice date (inclusive). Max span 31 days per call |
| `updated_since` | ISO-8601 UTC timestamp | no | **Incremental mode.** When present, return every line created/edited/cancelled after this instant regardless of invoice date (*from/to become optional*). |
| `branch_code` | string | no | Filter one showroom (`BARSHA`, `KARAMA`, `HAMDAN`, `MUSAFFAH`, `SAFARI MALL`, `MEENA BAZAR`, `SILVER-MUSSAFAH`) |
| `page` | int ≥ 1 | no | default 1 |
| `page_size` | int | no | default 500, max 2000 |

### 3.2 Response envelope

```json
{
  "page": 1,
  "page_size": 500,
  "total_rows": 1834,
  "total_pages": 4,
  "generated_at": "2026-06-14T03:00:12Z",
  "rows": [ { ...invoice line... } ]
}
```

- `rows` sorted by `invoice_date`, `invoice_no`, `line_no`.
- Empty range → `200` with `rows: []` (never `404`).
- Deleted / cancelled lines in incremental mode → include the row with `"is_cancelled": true`.

---

## 4. Row schema — must match today's Excel columns

Every field below already exists in the daily Excel Nishka One ingests (`routes/excel_upload.py`). Names in **bold** are mandatory; the rest are strongly recommended (they drive the drill-downs).

| JSON field | Type | Excel column today | Rules |
|---|---|---|---|
| **`invoice_no`** | string | Invoice No | Unique per invoice. Returns use the credit-note number. |
| **`line_no`** | int | — | 1-based line index inside the invoice (new; lets us de-duplicate exactly) |
| **`invoice_date`** | `YYYY-MM-DD` | Date | UAE local date |
| `invoice_time` | `HH:MM:SS` | — | UAE local time (optional, enables hourly footfall) |
| **`branch_code`** | string | Branch | Exactly one of the 7 codes in §3.1 (UPPERCASE) |
| **`sales_person`** | string | Sales Person | Staff name as printed in JewelStep; **also send `sales_person_code`** (JewelStep staff ID) so we can map to the Nishka employee code |
| `sales_person_code` | string | — | JewelStep staff code |
| **`article_type`** | string | Article | One of `GJW` (gold jewellery), `GCGB` (gold coins & bars), `DJW` (diamond), `PRJW` (precious stones), `UDJW` (uncut diamond), `PTJW` (platinum), `SJW` (silver jewellery), `SCSB` (silver coins & bars) |
| **`product`** | string | Product | Item description, e.g. `22 KARAT BANGLE` |
| `category` | string | Category | e.g. `CASTING`, `ANDRA`, `KOLKATA` |
| `sub_category` | string | SUB CATEGORY | |
| `sub_brand` | string | SUB BRAND | |
| `collection` | string | COLLECTION | |
| `gender` | string | GENDER | |
| `metal_color` | string | METAL COLOR | |
| `supplier_name` | string | Supplier Name | Stock supplier of the article |
| `barcode` | string | Barcode | Article barcode / tag no. |
| **`purity`** | string | Purity | Gold: `24K`,`22K`,`21K`,`18K`,`14K`; platinum `PT950`; silver `925`,`999`,`45` |
| **`pcs`** | int | Pcs | Pieces sold (negative for returns is **not** allowed — use `is_return`) |
| **`gross_wt`** | number (3 dp) | Gross Wt | grams |
| **`net_wt`** | number (3 dp) | Net Wt | grams |
| `stone_wt` | number (3 dp) | Stone Wt | grams |
| `diamond_carat` | number (3 dp) | Diamond Carat | |
| `gemstone_carat` | number (3 dp) | Gemstone Carat | |
| **`sales_amount`** | number (2 dp) | Sales Amount | Pre-discount, **excluding VAT**, AED |
| **`discount`** | number (2 dp) | Discount | AED |
| `discount_per` | number (2 dp) | DiscountPer | Making-discount % |
| `discount_type` | string | Discount Type | e.g. `On Making Amount` |
| **`net_amount`** | number (2 dp) | Net Amount | After discount, **excluding VAT**, AED |
| `vat_amount` | number (2 dp) | — | 5 % VAT charged (new, optional) |
| **`making_amount`** | number (2 dp) | Making Amt. | Making charged to the customer before discount |
| **`collected_making`** | number (2 dp) | Collected Making Amount | Making actually collected |
| **`making_cost`** | number (2 dp) | Making Cost | Our cost of making |
| `stone_collected` | number (2 dp) | Stone Charge | Stone amount collected |
| `stone_cost` | number (2 dp) | Stone Cost | |
| `diamond_charge` | number (2 dp) | Diamond Charge | |
| `diamond_charge_collected` | number (2 dp) | Diamond Charge Collected | |
| **`profit`** | number (2 dp) | Profit | Line gross profit as computed by JewelStep (net − total cost) |
| **`is_return`** | boolean | (negative rows today) | `true` for sales-return / credit-note lines; amounts and weights stay **positive** |
| `is_cancelled` | boolean | — | `true` if the invoice was cancelled after issue (incremental mode) |
| `customer_code` | string | — | Optional; CRM matching (no names/phones needed) |
| `ledger_name` | string | Ledger Name | |
| **`updated_at`** | ISO-8601 UTC | — | Last modification time of the line (drives `updated_since`) |

### 4.1 Sample row

```json
{
  "invoice_no": "KRM/26/018245",
  "line_no": 2,
  "invoice_date": "2026-06-13",
  "invoice_time": "18:42:10",
  "branch_code": "KARAMA",
  "sales_person": "PRADEEP KUMAR",
  "sales_person_code": "JS-0180",
  "article_type": "GJW",
  "product": "22 KARAT BANGLE",
  "category": "CASTING",
  "sub_category": "BANGLE",
  "sub_brand": "",
  "collection": "",
  "gender": "WOMEN",
  "metal_color": "YELLOW",
  "supplier_name": "ABC GOLD LLC",
  "barcode": "KRM22B004512",
  "purity": "22K",
  "pcs": 1,
  "gross_wt": 24.560,
  "net_wt": 24.100,
  "stone_wt": 0.460,
  "diamond_carat": 0,
  "gemstone_carat": 0,
  "sales_amount": 8910.00,
  "discount": 150.00,
  "discount_per": 12.5,
  "discount_type": "On Making Amount",
  "net_amount": 8760.00,
  "vat_amount": 438.00,
  "making_amount": 1200.00,
  "collected_making": 1050.00,
  "making_cost": 610.00,
  "stone_collected": 0,
  "stone_cost": 0,
  "diamond_charge": 0,
  "diamond_charge_collected": 0,
  "profit": 440.00,
  "is_return": false,
  "is_cancelled": false,
  "customer_code": "C-104455",
  "ledger_name": "CASH SALES",
  "updated_at": "2026-06-13T14:42:11Z"
}
```

---

## 5. Data rules (acceptance criteria)

1. **Excluding VAT.** `sales_amount`, `net_amount`, `making_amount`, `profit` are ex-VAT — identical to the Excel today.
2. **Returns are positive rows with `is_return=true`.** Nishka One subtracts them. Never send negative weights.
3. **One row per article line**, not per invoice. Invoice totals are derived by us.
4. **Article codes are exact** (`GJW`, `GCGB`, `DJW`, `PRJW`, `UDJW`, `PTJW`, `SJW`, `SCSB`). Coins/bars must come as `GCGB`/`SCSB` even if the item master says jewellery.
5. **Branch codes are exact** (§3.1). New showrooms must be agreed before go-live.
6. **Purity format**: gold `22K` (not `22`, `22KT`, `916`); silver `925`/`999`/`45`; platinum `PT950`.
7. **Idempotent**: calling the same range twice returns the same rows; `(invoice_no, line_no)` is the unique key.
8. **Incremental completeness**: any edit to a posted invoice (price correction, cancellation, salesperson change) must bump `updated_at` so `updated_since` picks it up.
9. **Latency**: yesterday's invoices must be available by **06:30 UAE**; intraday lines within **15 minutes** of posting.
10. **Performance**: a 1-day, all-branch call (≈ 1,500 rows) must respond in < 5 s; 2,000-row pages in < 10 s.
11. **Reconciliation endpoint** (recommended):
    `GET /api/v1/sales/daily-totals?from_date&to_date[&branch_code]` → per branch/day `{invoice_count, line_count, net_amount, gross_wt, profit}` so Nishka One can verify each sync against JewelStep's own totals.
12. **Error format**: `{"error": {"code": "INVALID_RANGE", "message": "..."}}` with proper HTTP status (400 validation, 401 bad token, 403 scope, 429 rate limit, 500 server).

---

## 6. Sync behaviour on the Nishka One side (for context)

- Config already stored in Nishka One (`/api/erp/config`): base URL, auth method, API token / JWT credentials. `POST /api/erp/test-connection` will be pointed at `GET /api/v1/sales/daily-totals?from_date=today&to_date=today`.
- **Schedule**: every 30 min `updated_since = last_success − 10 min` (overlap for safety); daily 07:00 UAE full pull for D-1 and D-2 with reconciliation against `daily-totals`.
- **Upsert key**: `(invoice_no, line_no)`; rows with `is_cancelled=true` are removed from analytics; `is_return=true` rows stay and are netted.
- **Mapping**: `sales_person_code` → Nishka `salesperson_codes`/aliases (existing alias engine); `branch_code` → Nishka branch.
- **Fallback**: Excel upload keeps working; API rows and Excel rows dedupe on `(invoice_no, line_no)` / content fingerprint.

---

## 7. Go-live checklist

- [ ] Sandbox base URL + test token shared with Nishka IT
- [ ] `invoice-lines` returns the sample day **2026-05-14** for all branches; totals match the Excel of that day within AED 1 and 0.01 g per branch
- [ ] `updated_since` verified: edit one test invoice → appears in the next incremental call
- [ ] Cancellation verified: cancelled test invoice returns `is_cancelled=true`
- [ ] Return verified: one credit-note line returns `is_return=true` with positive amounts
- [ ] Pagination verified on a 3,000-row range
- [ ] `daily-totals` matches `invoice-lines` sums for 3 consecutive days
- [ ] Production token issued; rotation procedure documented
- [ ] Nishka One `/api/erp/config` updated; first scheduled sync monitored for 3 days alongside Excel uploads
- [ ] Excel uploads switched to "reconciliation only"

---

## 8. Contacts

- Nishka One product / approvals: COO office
- Technical questions: Nishka IT (share Postman collection or OpenAPI YAML with this document)

*Please return this document with the "Vendor response" column filled (✅ supported / 🔧 needs change / ❌ not possible) for each field in §4 and each rule in §5.*
