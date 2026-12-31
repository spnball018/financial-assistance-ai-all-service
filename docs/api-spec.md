# API Spec

รวม HTTP API ของทุก service ในโปรเจกต์ Expense Tracker ทุก service เป็น FastAPI จึงดู Swagger แบบ interactive ได้ที่ `/docs` และ OpenAPI ที่ `/openapi.json` ของแต่ละ service ถ้าเอกสารนี้ไม่ตรงกับ `/openapi.json` ให้ถือโค้ดเป็นหลัก แล้วแก้เอกสารนี้

**สถานะ**: ✅ ใช้งานได้แล้ว · 🚧 กำลังทำ (KTC track) · 📝 วางแผนไว้ ยังไม่มีโค้ด

## Services

| Service | Host port (local) | URL ภายใน docker network | หน้าที่ |
|---|---|---|---|
| `expense-api` | 8002 | `http://expense-api:8000` | ledger, sync, ตั้งค่า (เรียกจาก UI) |
| `gmail-service` | 8000 | `http://gmail-service:8000` | ตัวกลางอ่าน Gmail ทั่วไป ไม่มี logic การเงิน |
| `credit-card-statement-service` | 8003 | `http://credit-card-statement-service:8000` | แกะไฟล์ statement (CSV, PDF ของ KTC) |

**การยืนยันตัวตน (expense-api)**: ทุก endpoint ต้องยืนยันตัวตน ยกเว้น `GET /health`, `/auth/login`, `/auth/callback`, `/auth/logout` ทำได้ 2 แบบ
- **cookie** `expense_session` จากการเข้าสู่ระบบด้วย Google ผ่านหน้าเว็บ ถ้าเป็น POST/PUT/PATCH/DELETE ต้องส่ง header `X-Requested-With` (ค่าอะไรก็ได้) เพื่อกัน CSRF ไม่งั้นได้ 403
- **API token**: `Authorization: Bearer fat_...` สร้างในหน้าตั้งค่า token ทำงานในนามของผู้ใช้ที่สร้าง แต่สร้าง token และจัดการผู้ใช้ไม่ได้ (403)

**ข้อมูลแยกต่อผู้ใช้**: ทุก endpoint ข้อมูลเห็นและแก้ได้เฉพาะข้อมูลของผู้ใช้ที่ยืนยันตัวตน id ของคนอื่นได้ 404 เหมือนไม่มีอยู่ และอ้างบัญชีของคนอื่น (เช่น `account_id`, `transfer_account_id`) ได้ 422 หมวดหมู่ (`/categories`) ใช้ร่วมกัน ผู้ใช้ใหม่เริ่มจากไม่มีบัญชี และมีแหล่งอีเมลครบทุกแบบแต่ปิดอยู่

ไม่ได้ยืนยันตัวตนได้ 401 ถ้าตั้ง `AUTH_MODE=off` (สำหรับพัฒนาในเครื่อง) จะข้ามการเข้าสู่ระบบโดยทำงานเป็นผู้ใช้ id 1 และรับเฉพาะ Host `localhost`/`127.0.0.1`
`/docs` และ `/openapi.json` ต้องยืนยันตัวตนเหมือนกัน (ผ่านหน้าเว็บเปิด `/api/docs`) ส่วน gmail-service และ credit-card-statement-service ไม่มี auth จึงต้องเปิดแค่ใน docker network / 127.0.0.1

ข้อตกลงร่วม
- เงินเป็น decimal: ใน request ส่งเป็น string (แนะนำ เช่น `"45.50"`) หรือ number ก็ได้ ใน response เป็น number สกุลเงินเริ่มต้นคือ `THB`
- เวลาเป็น ISO 8601 พร้อม timezone; `occurred_at` ของรายการเป็นเวลา Asia/Bangkok
- error ใช้รูปแบบของ FastAPI: `{"detail": "..."}` หรือ `{"detail": {"code": "..."}}`

---

## expense-api (`localhost:8002`)

### การเข้าสู่ระบบและผู้ใช้

#### ✅ `GET /health`
ไม่ต้องยืนยันตัวตน ใช้กับ healthcheck ของ docker → `{"ok": true}`

#### ✅ `GET /auth/login?next=/#settings`
redirect (303) ไป Google (authorization code + PKCE, scope `openid email profile` **และ `gmail.readonly`** แบบ offline: กด Allow ครั้งเดียวได้ทั้งเข้าระบบและเชื่อม Gmail Google จะแสดงหน้าขอสิทธิ์แค่ครั้งแรก) เก็บ state/nonce/verifier ใน cookie `expense_oauth_flow` ที่เข้ารหัสด้วย `SECRET_KEY` อายุ 10 นาที `next` รับเฉพาะ path ในเว็บเดียวกัน

#### ✅ `GET /auth/callback`
Google redirect กลับมาที่ `PUBLIC_BASE_URL/api/auth/callback` ตรวจ state, nonce, ลายเซ็น ID token และ `email_verified` แล้วต้องเป็นผู้ใช้ที่เปิดใช้งานอยู่ใน `ledger.users` (หรืออยู่ใน `ADMIN_EMAILS`) ถ้าได้ refresh token พร้อม scope Gmail จะเก็บเป็นการเชื่อม Gmail ของผู้ใช้คนนั้น (ไม่ทับการเชื่อมที่ใช้งานได้กับ mailbox อื่น ส่วนที่หมดอายุจะถูกแทน) ถ้าไม่ให้สิทธิ์ Gmail ก็ยังเข้าระบบได้ ถ้าเข้าระบบไม่ผ่าน (เช่น not_allowed) จะ revoke สิทธิ์ที่ Google เพิ่งให้ทันที สำเร็จ: ตั้ง cookie `expense_session` (HttpOnly, SameSite=Lax, Secure เมื่อ `PUBLIC_BASE_URL` เป็น https) แล้ว redirect ไป `next` ไม่สำเร็จ: redirect ไป `/?login_error=` `not_allowed` | `denied` | `state` | `config` | `failed`

#### ✅ `POST /auth/logout` → 204
ลบ session และ cookie

#### ✅ `GET /auth/me`
```json
{"id": 1, "email": "me@example.com", "name": "Me", "role": "admin", "via": "session", "auth_mode": "google"}
```
`via`: `session` | `token` | `off`

#### ✅ `GET /auth/tokens` · `POST /auth/tokens` · `DELETE /auth/tokens/{id}` (ต้องเข้าสู่ระบบผ่านหน้าเว็บ)
token ของตัวเองเท่านั้น `POST` body `{"name": "bruno", "expires_in_days": 90}` (`null` = ไม่หมดอายุ, 1–3650) → 201 พร้อม `token` ที่แสดงครั้งเดียว (DB เก็บแค่ sha256) รายการแสดง `token_prefix` (8 ตัวแรก), `created_at`, `last_used_at`, `expires_at`, `revoked_at` · `DELETE` = ยกเลิก (204, 404 ถ้าไม่ใช่ของตัวเอง)

#### ✅ `GET /auth/mcp-connections` · `DELETE /auth/mcp-connections/{grant_id}` (ต้องเข้าสู่ระบบผ่านหน้าเว็บ)
Claude connector ที่อนุญาตไว้และยังมี token ใช้ได้ (ดู "MCP สำหรับ Claude" ข้างล่าง): `[{"grant_id": "…", "client_id": "…", "client_name": "Claude", "connected_at": "…", "last_used_at": "…"}]` · `DELETE` = ยกเลิกทุก token ของการอนุญาตนั้น (204, 404 ถ้าไม่ใช่ของตัวเอง)

#### ✅ MCP สำหรับ Claude (claude.ai / แอปมือถือ) อ่านอย่างเดียว
รายละเอียด tool ทั้งหมด: [mcp.md](mcp.md)
expense-api เป็น MCP server แบบ Streamable HTTP (stateless, ตอบ JSON) ที่ **`https://DOMAIN/mcp`** (nginx ส่ง `/mcp`, `/authorize`, `/token`, `/register`, `/revoke`, `/.well-known/oauth-*` เข้า expense-api ตรงๆ ไม่ผ่าน `/api`) เพิ่มใน claude.ai → Settings → Connectors → Add custom connector
- **เข้าสู่ระบบ:** OAuth 2.1 ตาม MCP spec (MCP Python SDK เป็นคนเสิร์ฟ endpoint และตรวจ PKCE S256, อายุ code, redirect_uri) issuer = `PUBLIC_BASE_URL` · Claude ลงทะเบียนตัวเองผ่าน `POST /register` ได้เฉพาะ redirect URI บน `https://claude.ai` / `https://claude.com` หรือ `http://localhost` (เช่น MCP Inspector) ไม่เกิน 200 client · `/authorize` ส่งต่อไปหน้า `GET /api/oauth/consent` ที่ต้องเข้าสู่ระบบด้วย Google ก่อน (ยังไม่เข้าระบบ → `/api/auth/login?next=…` แล้วกลับมา) กด "อนุญาต" (`POST /api/oauth/consent` มี CSRF token ในฟอร์ม) → code ใช้ได้ครั้งเดียว 5 นาที → `POST /token` ได้ access token `mcp_at_…` (1 ชั่วโมง) + refresh token `mcp_rt_…` (60 วัน, หมุนทุกครั้งที่ refresh) scope `read`
- **แยกจาก API token:** token ของ MCP เปิดได้แค่ `/mcp` เรียก REST API ไม่ได้ (401) และ API token (`fat_…`) เปิด `/mcp` ไม่ได้ · ปิดการใช้งานผู้ใช้แล้ว token ใช้ไม่ได้ทันที
- **ข้อมูลของใครของมัน:** ทุก tool อ่าน user id จาก access token เท่านั้น ไม่รับ user id จากผู้เรียก
- **tool (ทั้งหมด `readOnlyHint`, ไม่มี tool ที่แก้ข้อมูล):** `monthly_summary(month)`, `category_expenses(month, category_id)`, `income(month)`, `search_transactions(month?, status?, account_id?, text_contains?, limit≤100)` (ค้นชื่อผู้รับ/รายละเอียด/โน้ต รวมรายการย่อย), `pending_review(limit)`, `transaction_details(transaction_id)` (ไม่รวมเนื้ออีเมล), `accounts()`, `categories()`, `account_balances()`, `account_ledger(account_id, limit≤200)`, `fund_portfolio()`, `fund_trades(account_id, fund_code?, limit≤500)` (ประวัติซื้อขายกองทุน), `fund_nav_history(fund_code, since?, interval)`, `portfolio_value_history(account_id, since?, interval)` เวลาเป็นเวลาไทย ยอดเป็นบาท
- ถ้า Cloudflare (Bot Fight Mode / WAF) บล็อก server ของ Anthropic ให้ตั้ง WAF rule skip path ข้างบน

#### ✅ `GET /users` · `POST /users` · `PATCH /users/{id}` (เฉพาะ admin)
- `POST` body `{"email": "kid@example.com", "role": "member"}` → 201 (409 ถ้ามีแล้ว) อีเมลเก็บเป็นตัวเล็ก
- `PATCH` body `{"role": "admin"}` หรือ `{"is_active": false}` ปิดการใช้งานแล้ว session ถูกลบทันที และ token ใช้ไม่ได้ (ข้อมูลยังอยู่) ปิดหรือลดสิทธิ์ตัวเองไม่ได้ (422)
- อีเมลใน env `ADMIN_EMAILS` เป็น admin เสมอ และถูกสร้างเมื่อเข้าสู่ระบบครั้งแรก

### ข้อมูลอ้างอิง

#### ✅ `GET /accounts?include_inactive=true`
บัญชีทั้งหมด เรียงตาม `sort_order` (ส่ง `include_inactive=false` เพื่อเอาเฉพาะที่ใช้งาน)

```json
[
  {"id": 1, "name": "KBank ใช้จ่าย", "type": "bank", "institution": "KBank", "masked_ref": "x5204",
   "currency": "THB", "is_active": true, "purpose": "บัญชีจ่ายประจำ ได้อีเมลแจ้งรายการจาก K PLUS", "sort_order": 1}
]
```
`type`: `bank | credit_card | ewallet | cash | investment`

#### ✅ `GET /accounts/balances`
ยอดคงเหลือของทุกบัญชี คำนวณจาก view `ledger.v_account_postings`
```json
[{"account_id": 1, "name": "KBank ใช้จ่าย", "type": "bank", "is_active": true,
  "balance": 12800.0, "balance_with_pending": 11801.0, "pending_count": 1, "last_movement_at": "2026-10-03T03:52:02+00:00",
  "opening": {"amount": 10000.0, "as_of": "2026-09-01"},
  "bank_reported": {"balance": 14189.79, "as_of": "2026-10-03T03:52:02+00:00", "computed": 14300.0, "difference": -110.21}}]
```
- `balance` = ยอดยกมา + รายการ `confirmed` ตั้งแต่ต้นวัน `opening.as_of` (เวลาไทย) ถ้าไม่มียอดยกมาจะนับทุกรายการ ส่วน `balance_with_pending` รวมรายการ `pending` ด้วย และไม่นับ `ignored`
- การนับยอด: รายการระดับบนสุด (root) เท่านั้นที่ขยับยอดบัญชี (expense/transfer = ออก, income/opening = เข้า) ลูกในต้นไม้ไม่นับซ้ำ ส่วนทุกรายการ transfer เพิ่มยอดให้บัญชีปลายทาง
- `bank_reported`: เฉพาะบัญชีที่ผูกกับแหล่ง `kbank_email` "ยอดถอนได้" จากอีเมล K PLUS ล่าสุด เทียบกับยอดที่ระบบคำนวณ ณ เวลาเดียวกัน (รวม pending) ถ้าต่างกัน มักเป็นเงินเข้าที่ไม่มีอีเมลแจ้ง หรือยังไม่ได้ใส่ยอดยกมา

#### ✅ `GET /accounts/{id}/ledger`
ทุกรายการที่ขยับยอดบัญชีนี้ (จาก `v_account_postings` เดียวกับ `/accounts/balances`) ใหม่สุดก่อน พร้อมยอดหลังแต่ละรายการ ใช้หาว่ายอดเริ่มไม่ตรงตรงไหน
```json
{"id": 1, "name": "KBank ใช้จ่าย", "type": "bank", "is_active": true,
 "opening": {"amount": 10000.0, "as_of": "2026-09-01"},
 "rows": [{"transaction_id": 42, "status": "confirmed", "occurred_at": "2026-10-03T03:52:02+00:00", "has_time": true,
           "kind": "expense", "node_type": "payment", "source": "kbank_email", "amount": -700.0, "counted": true,
           "merchant_raw": "ร้าน A", "description": "bill_payment", "note": null, "channel": "bill_payment",
           "category_th": "อาหาร", "other_account": null,
           "balance": 12800.0, "balance_with_pending": 11801.0,
           "bank_balance": 11301.0, "difference": -500.0, "gap_starts": true}]}
```
- `amount` มีเครื่องหมาย: เงินออกจากบัญชีนี้ติดลบ ฝั่งปลายทางของการโอนเป็นบวก และ `other_account` คืออีกบัญชีของการโอน
- `counted=false`: รายการ `ignored` หรือก่อนวันยอดยกมา แสดงไว้แต่ไม่นับในยอด
- `balance` / `balance_with_pending`: ยอดสะสมหลังรายการนี้ (แถวใหม่สุดเท่ากับค่าใน `/accounts/balances`)
- `bank_balance`: "ยอดถอนได้" ในอีเมล K PLUS ของรายการนี้ (เฉพาะฝั่งบัญชีต้นทาง) `difference` = `bank_balance − balance_with_pending`
- `gap_starts`: แถวแรกที่ `difference` เปลี่ยนจากแถวที่มียอดธนาคารก่อนหน้า (ตัวที่หายหรือผิดอยู่ที่แถวนั้นหรือก่อนหน้า)
- `404` ถ้าไม่มีบัญชี

#### ✅ `PUT /accounts/{id}/opening-balance`
```json
{"amount": "10000.00", "as_of": "2026-09-01"}
```
ยอดเงิน ณ ต้นวัน `as_of` (บัญชีละ 1 รายการ ส่งซ้ำ = แก้) บัตรเครดิตใส่ติดลบสำหรับยอดค้าง เก็บเป็น transaction `node_type=opening_balance`, `kind=opening`, `status=confirmed` ไม่อยู่ในรายงานรายจ่าย · `404` ถ้าไม่มีบัญชี

#### ✅ `DELETE /accounts/{id}/opening-balance`
`204`

#### ✅ `POST /accounts`
```json
{"name": "กองทุน SSF", "type": "investment", "institution": "KAsset", "masked_ref": null, "purpose": null}
```
Response `201` · `409` ชื่อซ้ำ · `422` ข้อมูลผิด

`masked_ref` คือเลขท้ายบัญชี / wallet ID / พร้อมเพย์ อย่างน้อย 4 ตัวเลข (เช่น `7722`, `x5204`) ใช้จับคู่ว่าการโอนออกจาก KBank เข้าบัญชีไหนของผู้ใช้ (T6.2) **ห้ามเก็บเลขบัญชีเต็ม**

#### ✅ `PATCH /accounts/{id}`
แก้เฉพาะฟิลด์ที่ส่งมา (`name`, `type`, `institution`, `masked_ref`, `purpose`, `is_active`, `sort_order`) ส่ง `masked_ref: ""` เพื่อลบ บัญชีลบไม่ได้เพราะมีรายการอ้างถึง ให้ตั้ง `is_active: false` แทน

Errors: `404` · `409` ชื่อซ้ำ · `422`

#### ✅ `GET /categories`
หมวดหมู่แบบ flat เรียงให้หมวดแม่มาก่อนหมวดลูกของตัวเอง UI สร้าง tree จาก `parent_id`

```json
[
  {"id": 1, "parent_id": null, "name_th": "อาหารและเครื่องดื่ม", "name_en": "Food & Dining", "kind": "expense", "sort_order": 1},
  {"id": 2, "parent_id": 1, "name_th": "ตลาดสด/ของสด", "name_en": "Fresh Market", "kind": "expense", "sort_order": 1}
]
```

#### ✅ `GET /backup-status` (admin เท่านั้น)
สถานะ backup จากไฟล์ที่ `db-backup` เขียนไว้ใน `./data/backups/status/` (expense-api mount โฟลเดอร์แบบอ่านอย่างเดียวที่ `BACKUPS_DIR`)

```json
{"available": true,
 "targets": [{"name": "local", "where": "data/backups", "last_ok": {"at": "2026-12-28T17:00:00+00:00", "detail": "financial-20261229-0000.dump"}, "last_error": null},
             {"name": "ftp1", "where": "ftp://nas/pfa/", "last_ok": null, "last_error": {"at": "...", "detail": "curl: (67) Access denied"}}],
 "dumps": 14, "latest_dump": {"name": "financial-20261229-0000.dump", "at": "...", "size": 1048576},
 "latest_manual": {"name": "manual-20261201-1000", "at": "...", "size": 4096}}
```
- `targets`: `local` เสมอ, `ftp1` เมื่อตั้ง `BACKUP_FTP_URL` (`where` ไม่มีรหัสผ่าน), `copy` เมื่อตั้ง `BACKUP_COPY_DIR` (`where` = โฟลเดอร์) · `last_error` มีเฉพาะเมื่อใหม่กว่า `last_ok`
- `available: false`: expense-api มองไม่เห็นโฟลเดอร์ (ไม่ได้ mount)

#### ✅ `POST /categories` → 201 · `PATCH /categories/{id}` · `DELETE /categories/{id}` → 204 (admin เท่านั้น, `403` ถ้าไม่ใช่)
หมวดใช้ร่วมกันทุกผู้ใช้ (หน้าเว็บ: ตั้งค่า → หมวดหมู่)
- `POST` `{"parent_id": 1 | null, "name_th": "สัตว์เลี้ยง", "name_en": "Pets" | null, "kind": "expense" | "income"}`: `name_en` ว่างใช้ `name_th` · หมวดย่อยใช้ `kind` ของหมวดแม่ · มีสองชั้น: `parent_id` ต้องเป็นหมวดหลัก (`422`) · ต่อท้ายพี่น้อง (`sort_order`) · ชื่อซ้ำในหมวดแม่เดียวกัน `409` · หมวดแม่ที่มีรายการหรือกฎใช้อยู่ เพิ่มหมวดย่อยไม่ได้ (`409`) เพราะรายการต้องอยู่ที่หมวดล่างสุด
- `PATCH` `{"name_th"?, "sort_order"?}`: `name_en` แก้ไม่ได้ เพราะ migration และโค้ดหาหมวดจากชื่อนี้ (เช่น `Uncategorized`)
- `DELETE`: เฉพาะหมวดที่ไม่มีหมวดย่อย รายการ หรือกฎใช้อยู่ (`409`) · ลบ `Uncategorized` ไม่ได้

### Gmail ของแต่ละคน (P7.3)

เชื่อม Gmail ของผู้ใช้เอง สิทธิ์ `gmail.readonly` แบบ offline เก็บ refresh token เข้ารหัสด้วย `SECRET_KEY` ใน `ledger.gmail_connections` ไม่มี endpoint ไหนส่ง token กลับออกไป ตอน sync ระบบขอ access token อายุ 1 ชั่วโมง แล้วส่งให้ gmail-service ทาง header `Authorization`

#### ✅ `GET /gmail/status`
```json
{"connected": true, "uses_token_json": false, "gmail_address": "kid@gmail.com", "scopes": "...gmail.readonly",
 "connected_at": "...", "last_used_at": "...", "last_error": null}
```
`last_error`: `expired` (Google ยกเลิกสิทธิ์หรือหมดอายุ ต้องเชื่อมใหม่) | `secret_key` (`SECRET_KEY` เปลี่ยน) · ถ้ายังไม่ได้เชื่อม ได้ `{"connected": false, "uses_token_json": <true สำหรับ user 1>}`

#### ✅ `GET /gmail/connect?next=/#settings/email`
redirect (303) ไป Google (PKCE, `access_type=offline`, `prompt=consent`) cookie `expense_gmail_flow` ผูกกับผู้ใช้คนนี้

#### ✅ `GET /gmail/callback`
Google redirect กลับมาที่ `PUBLIC_BASE_URL/api/gmail/callback` ต้องเป็นผู้ใช้คนเดียวกับที่เริ่ม state ต้องตรง ต้องได้ scope Gmail และ refresh token แล้วจึงเก็บ จากนั้น redirect ไป `/?gmail=` `connected` | `denied` | `scope` | `state` | `config` | `failed` `#settings/email` (แท็บ "อีเมลและบิล" ในหน้าตั้งค่า)

#### ✅ `DELETE /gmail/connection` → 204
ลบสิทธิ์ที่เก็บไว้และแจ้ง Google ให้ revoke (ถ้ายังไม่ได้เชื่อม ได้ 404)

### แหล่งอีเมล (Gmail label ต่อแหล่ง)

#### ✅ `GET /email-sources`
```json
[
  {"id": 1, "source": "kbank_email", "gmail_label": "financial-kasikorn",
   "sender_filter": "KPLUS@kasikornbank.com", "account_id": 1, "is_active": true},
  {"id": 2, "source": "ktc_pdf", "gmail_label": null, "sender_filter": null, "account_id": 2, "is_active": false}
]
```
`source`: `kbank_email | ktc_pdf | shopee_email | lazada_email`

#### ✅ `PUT /email-sources/{source}`
แทนที่ค่าทั้งแถว (ไม่ใช่ partial update) ฟิลด์ที่ไม่ส่งจะกลายเป็น `null`

Request
```json
{"gmail_label": "financial-ktc-[card]", "sender_filter": null, "account_id": 2, "is_active": true}
```
| ฟิลด์ | ชนิด | บังคับ | หมายเหตุ |
|---|---|---|---|
| `is_active` | bool | ใช่ | |
| `gmail_label` | string \| null | ต้องมีถ้า `is_active=true` | string ว่างถือเป็น `null` |
| `sender_filter` | string \| null | ไม่ | sync จะเพิ่ม `from:<ค่านี้>` ใน query |
| `account_id` | int \| null | ไม่ | บัญชีที่รายการจากแหล่งนี้จะผูกด้วย ต้องมีก่อน sync สร้างรายการได้ |

Response: แถวที่อัปเดตแล้ว (รูปแบบเดียวกับ `GET`)

Errors: `404` ไม่มี source นี้ · `422` เปิดใช้โดยไม่มี `gmail_label` หรือ body ผิดรูปแบบ

### Sync

#### ✅ `POST /sync`
อ่าน Gmail ของผู้ใช้ที่ยืนยันตัวตน (ดู "Gmail ของแต่ละคน" ข้างล่าง) ถ้ายังไม่ได้เชื่อม หรือสิทธิ์หมดอายุ ได้ 409 พร้อมข้อความให้ไปเชื่อมที่หน้าตั้งค่า ส่วน user 1 ที่ยังไม่ได้เชื่อมจะใช้ `token.json` ของ gmail-service ใช้กับ `POST /sync/reparse` ด้วย

ดึงอีเมลใหม่ของทุกแหล่งที่ `is_active` บันทึกลง `raw_emails` แล้ว parse เป็นรายการ `pending`
- ครั้งแรกดึงย้อนหลัง 90 วัน ครั้งต่อไปเริ่มจาก `range_to` ของรอบที่ `success` ล่าสุดลบ 1 วัน
- **เป็น request แบบรอผล**: รอบแรกใช้เวลาหลายนาที (ราว 2–3 นาทีต่อ 150 ฉบับ) client ควรตั้ง timeout ยาว

Response `200`
```json
{
  "run_id": 4,
  "counts": {
    "kbank_email": {"fetched": 152, "new": 152, "duplicate": 0, "skipped": 0, "failed": 0}
  }
}
```
| ฟิลด์ใน counts | ความหมาย |
|---|---|
| `fetched` | อีเมลใหม่ที่บันทึกลง `raw_emails` รอบนี้ |
| `new` | แถวใน `transactions` ที่สร้างใหม่ (นับทุก node ในต้นไม้) หรือ order ใหม่ใน `ecommerce_orders` (Shopee/Lazada) |
| `duplicate` | node ที่มี `dedup_key` อยู่แล้ว หรือ order ที่เคยเห็นจากอีเมลฉบับอื่นแล้ว |
| `skipped` | อีเมลที่ parser ตั้งใจข้าม (เช่น Top-up, รายการ Failure) |
| `failed` | อีเมลที่ดึงหรือ parse ไม่สำเร็จ จะถูกลองใหม่ในรอบถัดไป |
| `error` | มีเฉพาะเมื่อทั้งแหล่งล้ม เช่น `"no parser registered"` หรือ `"gmail: ..."` |

ถ้ามีแหล่งไหนเรียก Gmail ไม่สำเร็จ รอบนั้นถูกบันทึกเป็น `failed` และรอบถัดไปจะดึงช่วงเวลาเดิมซ้ำ

Errors: `409` มี sync อื่นกำลังรัน (sync ที่ค้าง `running` นานเกิน 30 นาทีถือว่าตายแล้ว และไม่บล็อก)

- แหล่งที่ยังไม่เคยมีอีเมลในระบบ (เช่น เพิ่งเปิด) ดึงย้อนหลัง 90 วันของตัวเอง ไม่ได้ใช้ช่วงเวลาของแหล่งอื่น

หลัง sync เสร็จจะจับคู่ order ของ Shopee/Lazada กับรายการจ่าย (key `orders`, ดู `POST /reconcile`) แล้วจัดหมวดอัตโนมัติ (เหมือนเรียก `POST /categorize`) และจับคู่การจ่ายบิลบัตร (เหมือน `POST /reconcile`) ผลอยู่ใน key `orders`, `categorize` และ `reconcile` ของ response ถ้าการจัดหมวดล้ม sync ยังถือว่าสำเร็จ และ key นี้จะเป็น `{"error": "<ชื่อ exception>"}`

#### ✅ `POST /sync/reparse?source={source}`
parse อีเมลทุกฉบับของแหล่งนั้นที่เก็บใน `raw_emails` ใหม่ ไม่เรียก Gmail ใช้ตอนแก้หรือเพิ่ม parser รันซ้ำได้ไม่ซ้ำข้อมูล เพราะมี `dedup_key`

Response `200`
```json
{"source": "kbank_email", "counts": {"fetched": 0, "new": 0, "duplicate": 152, "skipped": 0, "failed": 0},
 "orders": {"linked_orders": 0, "linked_payments": 0, "ambiguous": 0}}
```
หลัง parse จะจับคู่ order อีกครั้ง และถ้าจับคู่ได้ใหม่จะจัดหมวดรายการที่เพิ่งสร้าง
Errors: `404` ไม่มี parser สำหรับ source นี้

#### ✅ `GET /sync/runs?limit=20`
ประวัติ sync ล่าสุดก่อน (`limit` 1–100)
```json
[
  {"id": 5, "started_at": "2026-10-05T07:40:01+00:00", "finished_at": "2026-10-05T07:40:02+00:00",
   "status": "success", "range_from": "2026-10-04T07:37:55+00:00", "range_to": "2026-10-05T07:40:01+00:00",
   "counts": {"kbank_email": {"fetched": 0, "new": 0, "duplicate": 0, "skipped": 0, "failed": 0}}, "error": null}
]
```
`status`: `running | success | failed`

### จัดหมวดหมู่

#### ✅ `POST /categorize`
จัดหมวดรายการที่ `pending`, `kind=expense`, ยังไม่มีหมวด (`category_source='none'`) และเป็น leaf (ไม่มีลูก) ตามลำดับ
1. ตั้ง `merchant_key` จาก `merchant_raw` (ตัดวงเล็บ, ตัวเลขสาขา/รหัส, เครื่องหมาย, คำนำหน้าชื่อ แล้วทำเป็นตัวพิมพ์เล็ก)
2. **โอนเข้าบัญชีตัวเอง (ตรงเลขบัญชี)**: ถ้าเลขปลายทางในอีเมล (`to_account`) ลงท้ายด้วย `masked_ref` ของบัญชีผู้ใช้ **บัญชีเดียว** รายการจะเป็น `kind=transfer` ไปบัญชีนั้น (`category_source='account'`) ถ้าตรงหลายบัญชีจะไม่เดา
3. **กฎต่อผู้รับ (Merchant Memory)**: ค้นจาก `ผู้รับ|เลขท้าย 4 ตัวของปลายทาง` ก่อน แล้วค่อยค้นจากผู้รับอย่างเดียว ได้ผลเป็น
   - `category` → หมวดนั้น (`category_source='memory'`)
   - `transfer` → โอนเข้าบัญชีที่จำไว้ (`category_source='memory'`)
   - `ask` (ไม่ต้องจำ) → ข้ามไปให้ AI เสนอ
4. **AI** (Gemini): ส่งทีละไม่เกิน 25 รายการ (เฉพาะรายการรายจ่าย ไม่ส่ง transfer) ถ้า confidence ≥ `AI_CONFIDENCE_THRESHOLD` (ค่าเริ่มต้น 0.7) และเป็นหมวด leaf ที่มีอยู่จริง จะได้หมวดนั้น ไม่งั้นได้ "Uncategorized" ทั้งสองกรณีเป็น `category_source='ai'` และเก็บ `ai_confidence`, `ai_reason`
5. ถ้าไม่ได้ตั้ง AI ไว้ หรือ AI ล้ม รายการจะคงเป็น `none` และถูกลองใหม่ในการเรียกครั้งถัดไป

**เลือก AI adapter ด้วย env `CATEGORIZER`** (ตั้งใน `expense-api/.env`)

| ค่า | ใช้อะไร | env ที่ต้องมี |
|---|---|---|
| `gemini` | Gemini API ด้วย API key | `GEMINI_API_KEY` |
| `vertex` | Gemini บน Google Vertex AI คิดเงินกับ GCP project | `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` (ค่าเริ่มต้น `global`) และ Application Default Credentials |
| `none` | ไม่ใช้ AI (ใช้แค่ Merchant Memory) | |
| ไม่ตั้ง | `gemini` ถ้ามี `GEMINI_API_KEY` ไม่งั้น `none` | |

ทุก adapter ใช้ prompt เดียวกัน (`build_prompt`) และรุ่นจาก `GEMINI_MODEL` (ค่าเริ่มต้น `gemini-3.5-flash-lite`) และ retry เองเมื่อ Gemini ตอบ 503/429 ส่วน `CATEGORIZE_BATCH_SIZE` (ค่าเริ่มต้น 25) คือจำนวนรายการต่อการเรียก 1 ครั้ง ถ้าตั้งค่า adapter ผิด `POST /categorize` จะตอบ `500` พร้อมชื่อ env ที่ขาด ส่วน `POST /sync` ยังทำงานตามปกติ แค่ key `categorize` จะเป็น error

Response
```json
{"transfer": 3, "memory": 12, "ai": 30, "uncategorized": 5, "left": 0}
```
| ฟิลด์ | ความหมาย |
|---|---|
| `transfer` | เป็นการโอนเข้าบัญชีตัวเอง (จากเลขบัญชี หรือกฎที่จำไว้) |
| `memory` | ได้หมวดจาก Merchant Memory |
| `ai` | AI มั่นใจพอ ได้หมวดที่ AI เลือก |
| `uncategorized` | AI ไม่มั่นใจ หรือตอบหมวดที่ใช้ไม่ได้ จึงได้ Uncategorized |
| `left` | ยังไม่มีหมวด (ไม่มี AI หรือ AI ล้ม) |
| `error` | มีเมื่อ AI ล้ม เช่น `"ai: ClientError"` (มีแค่ชื่อ exception เพราะข้อความอาจมีชื่อร้านและยอดเงิน) |

ข้อมูลที่ส่งไปให้ Gemini มีแค่ id, ชื่อร้าน/ผู้รับ, ช่องทาง, ยอดเงิน และคำอธิบาย ไม่มีเลขบัญชี

### ใบเสร็จ (T6.5)

แนบรูปใบเสร็จกับรายการจ่าย (`pending`, `expense`, ยังไม่มีลูก) → Gemini อ่านรายการสินค้าพร้อมเสนอหมวด → ผู้ใช้แก้แล้วสั่งแยก ระบบสร้างลูก `receipt_item` ทีละรายการ และ `adjustment` 1 บรรทัดถ้ายอดรวมไม่เท่ายอดจ่าย (ส่วนลด, ปัดเศษ, บรรทัดที่อ่านไม่ได้) ทำให้ผลรวมของลูกเท่ากับแม่เสมอ รายงานนับที่ลูก ส่วนยอดบัญชีนับที่แม่ จึงไม่นับซ้ำ **รูปเก็บเป็นไฟล์** ใน `RECEIPTS_DIR` (ค่าเริ่มต้น `<repo>/data/receipts` ซึ่ง docker-compose mount เข้า container) ตั้งชื่อเป็น `YYYY/MM/<sha256>.<ext>` ส่วน DB เก็บแค่ path นั้นใน `storage_uri`

#### ✅ `POST /transactions/{id}/receipts`
multipart `file` (JPEG/PNG/WebP/HEIC, ไม่เกิน 10 MB) บันทึกรูปแล้วอ่านทันที (ราว 4 วินาที)
```json
{"id": 1, "transaction_id": 140, "storage_uri": "2026/10/3f2a...e1.jpg", "mime_type": "image/jpeg", "ocr_status": "done", "ocr_model": "gemini-3.5-flash-lite",
 "ocr_result": {"merchant": "...", "total": 339.0,
   "items": [{"name": "นมสดจืด 1L", "quantity": 2, "amount": 90.0, "category_id": 8, "confidence": 0.95}],
   "adjustments": [{"name": "ส่วนลดสมาชิก", "amount": -20.0}]},
 "payment_amount": 339.0, "items_total": 359.0, "difference": -20.0, "applied_at": null}
```
Errors: `409` รูปเดิมซ้ำ (เทียบ sha256) · `422` ชนิดไฟล์/ขนาดผิด หรือรายการแยกไม่ได้ · `503` ไม่ได้ตั้ง `GEMINI_API_KEY` (รูปถูกเก็บแล้ว อ่านทีหลังด้วย `/receipts/{id}/read`) ถ้าอ่านไม่สำเร็จ `ocr_status = failed` และ `ocr_error` เป็นชื่อ exception

#### ✅ `GET /transactions/{id}/receipts` · `GET /receipts/{id}` · `GET /receipts/{id}/image` · `POST /receipts/{id}/read`
อายุของรูป (ใบเสร็จและรูปหน้าจอ wallet, เมื่อตั้ง `RECEIPTS_ARCHIVE_DIR`): `image_state` = `full` 60 วันแรก (`RECEIPTS_FULL_DAYS`) → `archived` ย่อเป็น JPEG ด้านยาว 1600 px ย้ายไป HDD archive อีก 180 วัน (`RECEIPTS_ARCHIVE_DAYS`) → `removed` ลบไฟล์แล้ว `/image` ได้ `404` แต่รายการและผลที่อ่านได้ยังอยู่ · `image_state_at` เวลาที่เปลี่ยนสถานะ · ทำวันละครั้งเวลา `RECEIPTS_ARCHIVE_TIME` (03:30) ถ้าโฟลเดอร์ archive อยู่ดิสก์เดียวกับ `RECEIPTS_DIR` (HDD ไม่ได้ mount) จะไม่ย้ายอะไร
ดูรายการใบเสร็จของรายการจ่าย, ดูใบเดียว, ดูรูป (`404` ถ้าไฟล์ถูกย้ายหรือลบออกจากโฟลเดอร์) และสั่งอ่านใหม่ (`RECEIPT_MODEL` ใช้แทน `GEMINI_MODEL` ได้)

#### ✅ `POST /receipts/{id}/apply`
```json
{"items": [{"name": "นมสดจืด 1L", "amount": 90, "category_id": 8, "confidence": 0.95}]}
```
ไม่ส่ง `items` = ใช้ตามที่อ่านได้ · `confidence` ส่งเฉพาะบรรทัดที่ผู้ใช้ไม่ได้แก้ (ได้ `category_source = ai`, ไม่งั้น `user`) · หมวดที่ใช้ไม่ได้จะกลายเป็น Uncategorized · `adjustment` ได้หมวดเดียวกับรายการแม่
```json
{"parent_id": 140, "items": 4, "adjustment": -20.0}
```

#### ✅ `DELETE /transactions/{id}/receipt-items`
ยกเลิกการแยก (ลบลูกที่มาจากใบเสร็จ รูปยังอยู่) ใช้ได้เฉพาะรายการ `pending` → `{"removed": 5}`

### จับคู่รายการ (T2.1, T2.2, T6.7)

#### ✅ `POST /reconcile`
**order ของ Shopee/Lazada (T2.1, key `orders`)**: order ใน `ecommerce_orders` ที่ยังไม่จับคู่ จับกับรายการจ่าย root ที่ `pending`, `kind = expense`, ยังไม่มีลูก, ชื่อผู้รับเข้ากับแพลตฟอร์ม (Shopee: `shopee|ช้อปปี้`, Lazada: `lazada|ลาซาด้า`) ยอดเท่ากันพอดี และจ่ายช่วง 5 นาทีก่อนถึง 24 ชั่วโมงหลังเวลาสั่ง (ถ้าเวลาสั่งเป็นค่าประมาณจากอีเมลจัดส่งของ Lazada ใช้ช่วง 14 วันก่อนอีเมล)
- order ที่สั่งพร้อมกัน (Shopee แยก order ต่อร้านแต่จ่ายครั้งเดียว) รวมยอดตามเวลาสั่งก่อน ถ้าไม่ตรงค่อยลองทีละ order
- ตรงหลายรายการ หรือรายการเดียวถูกหลายกลุ่มอ้าง → ไม่จับคู่ นับใน `ambiguous`
- จับคู่แล้วสร้างลูกใต้รายการจ่าย สถานะ `pending` รอผู้ใช้ยืนยัน: `order` (ต่อ order) → `order_item` + `adjustment` (ค่าส่ง, ส่วนลด, ส่วนต่างที่อีเมลไม่ได้แจ้ง) บรรทัด `adjustment` ไม่ผ่านตัวจัดหมวดและไม่สอน Merchant Memory แต่ได้หมวดของสินค้าที่แพงสุดใน order

จับคู่การจ่ายบิลบัตร KTC (รันอัตโนมัติหลัง `POST /sync` ด้วย) แก้เฉพาะรายการ root ที่ `pending` และ `category_source` เป็น `none`/`ai`
1. จ่ายบิล KBank ให้ `KRUNGTHAI CARD PUBLIC COMPANY LIMITED` → โอนเข้าบัญชีบัตร KTC
2. บรรทัดชำระเงินในบิล KTC (เช่น `Payment-KTB Internet`) ตรงกับรายการออกจากบัญชีอื่น **รายการเดียว** ยอดเท่ากัน ช่วง 3 วันก่อนถึง 1 วันหลังวันที่ลงบัญชี → โอนเข้าบัตร KTC (`category_source = account`, `ref_transaction_id` = statement) ถ้าตรงหลายรายการจะไม่เดา
```json
{"orders": {"linked_orders": 2, "linked_payments": 1, "ambiguous": 0},
 "card_payments": {"bill_payments": 0, "matched_by_amount": 1, "ambiguous": 0}}
```

#### ✅ `DELETE /reconcile/orders/{payment_id}`
ยกเลิกการจับคู่ order กับรายการจ่ายที่ยัง `pending`: ลบลูก `order` (และสินค้าใต้มัน) และจำไว้ใน `ecommerce_orders.raw.rejected_txn_ids` ว่าไม่ต้องจับคู่กับรายการนี้อีก
Response `200`: `{"removed": 2}` · `404` ไม่มีรายการ · `422` รายการยืนยันแล้ว

#### ✅ `GET /reconcile/transfer-matches`
รายรับ (`kind=income`) ที่น่าจะซ้ำกับการโอนเข้าบัญชีเดียวกันที่มีอยู่แล้ว (ยอดเท่ากัน ห่างไม่เกิน 2 วัน)
```json
[{"income_id": 201, "account_id": 6, "account_name": "SCB รายรับ", "amount": 5000.0, "income_at": "...", "income_from": "เงินเข้า",
  "transfer_id": 150, "from_account_id": 1, "from_account_name": "KBank ใช้จ่าย", "transfer_at": "...", "transfer_status": "confirmed"}]
```

#### ✅ `POST /reconcile/transfer-matches`
`{"income_id": 201, "transfer_id": 150}` → ตั้งรายรับนั้นเป็น `ignored` และผูก `ref_transaction_id` กับการโอน (การโอนย้ายยอดให้ทั้งสองบัญชีแล้ว) · `422` ถ้าไม่ใช่คู่ที่ตรงกัน · `404`

### รูปหน้าจอ e-wallet (TrueMoney ฯลฯ)

wallet หรือบัตรเครดิต (`ewallet` / `credit_card`) เป็นบัญชีที่มีรายการของตัวเอง แบบเดียวกับบัตร KTC แต่ข้อมูลมาจากรูปหน้าจอประวัติรายการในแอป สำหรับบัตร การชำระบัตรนับเป็น `top_up` (จับคู่กับรายการธนาคารที่ชื่อผู้รับเข้ากับผู้ออกบัตร เช่น Bangkok Bank: `bangkok ?bank|ธนาคารกรุงเทพ|bualuang|บัวหลวง`) · บัญชีธนาคาร (`bank`, เช่น SCB ที่ดึงจากอีเมลไม่ได้) ไม่มี `top_up`: ทุกแถวเป็นรายจ่าย/รายรับรอตรวจ การโอนระหว่างบัญชีตัวเองให้ผู้ใช้เปลี่ยนตอนตรวจ อ่านด้วย Gemini vision (ตั้งค่าเดียวกับใบเสร็จ ไม่มี key ได้ `503`) รูปเก็บใน `RECEIPTS_DIR` เหมือนใบเสร็จ

#### ✅ `POST /wallets/{account_id}/screenshots` (multipart `file`) → 201
อัปโหลดแล้วตอบกลับทันทีด้วย `ocr_status: pending` การอ่านทำเบื้องหลัง (อ่านพร้อมกันได้ 2 รูป, Gemini แต่ละครั้ง timeout 60 วินาที ลองใหม่สูงสุด 4 ครั้งเมื่อ timeout / 429 / 5xx) หน้าเว็บ poll `GET /wallet-screenshots/{id}` จนเป็น `done` หรือ `failed` ยังไม่บันทึกรายการ บัญชีต้องเป็น `ewallet`, `credit_card` หรือ `bank` (`422`) · รูปเดิมซ้ำในบัญชีเดียวกันได้รูปเดิมพร้อมผลที่อ่านไว้คืนมา (ไม่อ่านใหม่ถ้าเคยอ่านสำเร็จ) ใช้ทำต่อหลัง reload หน้า · รูปเดิมในบัญชีอื่นได้ `409`
```json
{"id": 3, "account_id": 10, "ocr_status": "done", "applied_at": null,
 "ocr_result": {"balance": 310.0, "entries": [
   {"occurred_at": "2026-09-05 14:12", "title": "7-Eleven", "amount": 89.0, "direction": "out", "kind": "payment"},
   {"occurred_at": "2026-09-05 14:10", "title": "เติมเงิน", "amount": 1200.0, "direction": "in", "kind": "top_up"}]}}
```
ระหว่างอ่าน `ocr_progress` บอกขั้น: `{"stage": "queued" | "reading" | "retry" | "saving", "since": "<เวลาเริ่ม ISO>", "attempt": 2, "attempts": 4, "wait": 6.0, "reason": "rate_limit | server | timeout"}` (`retry` = กำลังรอ `wait` วินาทีก่อนลองครั้งถัดไป) · `ocr_progress_at` เวลาที่ขั้นขยับล่าสุด ถ้าไม่ขยับเกิน 3 นาที (เช่นเซิร์ฟเวอร์รีสตาร์ตระหว่างอ่าน) API แสดงเป็น `ocr_status: failed`, `ocr_error: "Stalled"` แล้วสั่งอ่านใหม่ได้ · อ่านไม่สำเร็จ `ocr_error` เป็นชื่อ exception (`ReadTimeout`, `ServerError`, `ClientError`, ...)

`kind`: `payment | top_up | transfer_out | transfer_in | refund | cashback | other` · `occurred_at` เวลาไทย ปี ค.ศ.
- `date_shown: false`: แถวที่อยู่เหนือหัววันที่แรกบนจอ วันที่เป็นการเดา (มักอยู่ในรูปก่อนหน้า)
- `uncertain: true`: แสงสะท้อนหรือขอบจอบังตัวเลขยอด/เวลาบางส่วน ให้ผู้ใช้ตรวจ
- อ่านได้ทั้งภาพหน้าจอและภาพถ่ายหน้าจอโทรศัพท์ (ทดสอบกับภาพถ่ายแอป TrueMoney 4 รูป: 2026-10-12)

#### ✅ `GET /wallets/{account_id}/screenshots` · `GET /wallet-screenshots/{id}` · `GET /wallet-screenshots/{id}/image` · `POST /wallet-screenshots/{id}/read`
`GET /wallets/{account_id}/screenshots`: หน้าเว็บใช้โหลดรูปที่ `applied_at` ยังว่าง (กำลังอ่าน หรืออ่านแล้วแต่ยังไม่บันทึก) กลับมาตอนเปิดหน้านำเข้า · `POST .../read` สั่งอ่านใหม่เบื้องหลัง (รูปที่กำลังอ่านอยู่ไม่ถูกสั่งซ้ำ)

#### ✅ `DELETE /wallet-screenshots/{id}` → 204
ทิ้งรูปที่ยังไม่ได้บันทึก รูปที่บันทึกแล้วได้ `422`

#### ✅ `POST /wallet-screenshots/{id}/apply`
Body `{"entries": [...]}` (รายการที่ผู้ใช้แก้แล้ว ใช้ตามนั้น) หรือ `{}` ใช้ผลที่อ่านได้ โดยข้ามแถว `date_shown: false` และแถวยอด 0 รันซ้ำได้
- เงินออก → รายจ่าย `pending` บนบัญชี wallet, เงินเข้า (คืนเงิน, เงินคืน, รับโอน) → รายรับ `pending` · `source = wallet_screenshot`, `raw.screenshot_id` · `dedup_key = wallet:<account>:<นาที>:<ยอด>:<ทิศ>` รูปที่ช่วงเวลาซ้อนกันจึงไม่ซ้ำ
- `top_up` ไม่สร้างแถวเอง แต่หารายการธนาคาร root ที่ชื่อผู้รับเข้ากับ wallet (TrueMoney: `true ?money`) ยอดเท่ากัน ห่างไม่เกิน 10 นาที ถ้าเจอรายการเดียวที่ยัง pending และผู้ใช้ไม่ได้เลือกหมวดเอง (`category_source` none/ai/memory: หมวดจากกฎอัตโนมัติถือเป็นการเดา) → เปลี่ยนเป็นโอนเข้า wallet (`category_source = account`)
- หลังบันทึกจะจัดหมวดอัตโนมัติ (key `categorize`)
```json
{"new": 2, "duplicate": 0, "top_ups": [{"occurred_at": "2026-09-05T07:10:00Z", "amount": 1200.0,
  "status": "linked", "transaction_id": 100}], "categorize": {"memory": 0, "ai": 1}}
```
`status` ของ top-up: `linked | already | not_found | ambiguous | confirmed` (`confirmed` = รายการธนาคารที่ผู้ใช้ตัดสินใจแล้ว ไม่แตะ)

### บัญชีกองทุน (migration 0022, 0023, 0025)

บัญชีกองทุนคือบัญชี `type = investment` (เช่น หนึ่งบัญชีต่อ บลจ.) บันทึกเองทั้งหมด (`funds/service.py`) **บัญชีกองทุนไม่มีเงินค้าง** เงินที่โอนเข้าคือเงินซื้อ และเงินที่ขายได้ต้องออกไปบัญชีอื่น การโอนเข้าและออกยังเป็น transfer ใน `transactions` ตามปกติ (ไม่นับเป็นรายจ่าย) รายการซื้อขายแต่ละรายการระบุที่มาหรือปลายทางของเงิน (`funding`):
- `new_transfer`: สร้าง transfer พร้อมรายการ และลบไปพร้อมกัน
- `linked_transfer`: ผูกกับ transfer ที่มีอยู่แล้ว ยอดต้องเท่ากัน เช่น อีเมล KBank ที่ตั้งเป็นโอนเข้าบัญชีกองทุน (1 transfer ผูกได้ 1 รายการ)
- `held_before`: หน่วยที่ถือมาก่อนเริ่มใช้ระบบ ไม่มีเงินเคลื่อนไหว ใช้กับการซื้อเท่านั้น
- `switch`: สับเปลี่ยนระหว่างกองทุนในบัญชีเดียวกัน ประกอบด้วยการขายและการซื้อยอดเท่ากัน ไม่มีเงินเคลื่อนไหว

transfer เข้าหรือออกจากบัญชีกองทุนที่ยังไม่มีรายการไหนผูก จะแสดงเป็น `unlinked` ให้ผู้ใช้บันทึกว่าซื้อหรือขายอะไร
- **ต้นทุน** ใช้วิธีถัวเฉลี่ย: ขาย `u` หน่วยจะตัดต้นทุนออก `cost × u / units` ส่วนที่เหลือของเงินที่ขายได้เป็นกำไรที่รับรู้แล้ว
- **NAV ล่าสุด** ดึงจาก Finnomena ตามรหัสกองทุน (`nav_source = finnomena`, `funds/nav.py`) หรือค่าที่ผู้ใช้ใส่เอง (`user`) หรือ NAV ของรายการซื้อขายล่าสุดถ้ารายการนั้นใหม่กว่า (`trade`) มูลค่า = หน่วย × NAV ปัดเป็นสตางค์
- **Finnomena**: ใช้ public API เบื้องหลังหน้า `https://www.finnomena.com/fund/<รหัส>` (`/fn3/api/fund/v2/public/funds/<รหัส>/latest`, `/nav/q?range=`, และ `/<รหัส>` สำหรับชื่อ) ตั้ง `FUND_NAV_URL` เพื่อเปลี่ยนที่อยู่ หรือ `FUND_NAV_URL=off` เพื่อปิด (endpoint ที่ต้องดึง NAV จะได้ `503`) ถ้า Finnomena ตอบ 5xx จะลองใหม่ 3 ครั้ง ถ้ายังไม่ได้จะได้ `502`

#### ✅ `GET /funds/portfolio`
ทุกบัญชี investment ของผู้ใช้
```json
[{"account_id": 15, "name": "KAsset", "institution": "KAsset", "is_active": true,
  "net_deposits": 17000.0, "cost": 18572.86, "market_value": 19306.73, "unrealized": 733.87, "realized": 72.86,
  "unlinked_transfers": 1,
  "funds": [{"id": 1, "account_id": 15, "code": "K-USA-A(A)", "name": "เค ยูเอส", "is_active": true,
             "units": 1000.1234, "cost": 12272.86, "avg_cost": 12.2713, "nav": 13.2051, "nav_date": "2026-10-28",
             "nav_source": "user", "market_value": 13206.73, "unrealized": 933.87, "realized": 72.86, "trades": 3}]}]
```
`net_deposits` คือยอดที่หน้ายอดคงเหลือแสดงสำหรับบัญชีนี้ (transfer เข้าลบออกที่ยืนยันแล้ว) · `unrealized` ของบัญชีนับเฉพาะกองที่มี NAV

#### ✅ `POST /funds` → 201 · `PATCH /funds/{id}` · `DELETE /funds/{id}` → 204
Body `{"account_id": 15, "code": "K-USA-A(A)", "name": "เค ยูเอส", "nav": null, "nav_date": null}` บัญชีต้องเป็น investment (`422`) รหัสซ้ำในบัญชีเดียวกันได้ `409`
- `POST`: ถ้าไม่ส่ง `name` หรือ `nav` ระบบค้นรหัสใน Finnomena ก่อน แล้วใช้ชื่อและ NAV ล่าสุดจากที่นั่นเติมค่าที่ไม่ได้ส่ง response มี `lookup`: `found` | `not_listed` (ไม่พบรหัสนี้) | `error` | `off` | `skipped` (ส่งครบแล้วจึงไม่ได้ค้น) ไม่ว่าจะเป็นค่าไหนก็สร้างกองทุนให้
- `PATCH`: `code`, `name`, `is_active`, หรือ NAV ล่าสุด (`nav` และ `nav_date` ต้องส่งคู่กัน ส่ง `nav: null` เพื่อล้างค่า) NAV ที่ใส่เองได้ `nav_source = user`
- `DELETE`: ลบได้เฉพาะกองที่ไม่มีรายการซื้อขาย (`409`) ถ้ามีรายการแล้วให้ซ่อนด้วย `is_active: false`

#### ✅ `POST /funds/refresh-nav?account_id=`
ดึง NAV ล่าสุดของทุกกองทุนที่ใช้งานอยู่ (หรือเฉพาะบัญชี `account_id`) จาก Finnomena หน้าเว็บเรียกทุกครั้งที่เปิดหน้ากองทุน ถ้าผู้ใช้ใส่ NAV เองไว้ใหม่กว่าของ Finnomena จะเก็บค่าของผู้ใช้ไว้
```json
{"updated": [{"fund_id": 1, "code": "B-CHINAARMF", "nav": 7.9427, "nav_date": "2026-10-29"}],
 "failed": [{"fund_id": 3, "code": "PRIVATE-FUND", "error": "ไม่พบกองทุนนี้ใน Finnomena"}]}
```

#### ✅ `GET /funds/nav?code=B-CHINAARMF&date=2026-10-04`
NAV ของกองทุนในวันนั้นจาก Finnomena ตามรหัส (กองทุนที่ยังไม่ได้บันทึกก็ได้) ถ้าวันนั้นไม่มี NAV (วันหยุด) จะใช้วันทำการก่อนหน้า ฟอร์มซื้อขายใช้ค่านี้คำนวณจำนวนหน่วยจากยอดเงิน หรือยอดเงินจากจำนวนหน่วย ไม่มี NAV ในช่วงนั้นหรือไม่พบรหัสได้ `422`
```json
{"code": "B-CHINAARMF", "date": "2026-10-02", "nav": 8.8058}
```

#### ✅ ประวัติ NAV รายวัน (migration 0025)
expense-api ดึง NAV ของทุกรหัสกองทุนที่มีผู้ใช้ถืออยู่ จาก Finnomena **ทุกวันเอง** (`funds/scheduler.py` เวลา `FUND_NAV_SYNC_TIMES` เวลาไทย ค่าเริ่มต้น `08:00,20:00` และครั้งหนึ่งหลังเปิดเซิร์ฟเวอร์ 1 นาที, `off` = ปิด) เก็บใน `ledger.fund_navs` (ใช้ร่วมทุกผู้ใช้ เหมือน `categories`) ครั้งแรกดึงย้อนหลังเท่าที่ Finnomena มี ครั้งต่อไปดึงตั้งแต่ 7 วันก่อนวันล่าสุดที่เก็บไว้ (NAV ที่ถูกแก้ภายหลังก็อัปเดต) แล้วเลื่อน `funds.nav` ไปค่าล่าสุด ยกเว้น NAV ที่ผู้ใช้ใส่เองของวันที่ใหม่กว่าหรือวันเดียวกัน กองไหนดึงไม่ได้ไม่ทำให้กองอื่นหยุด มี advisory lock กันสองโปรเซสดึงพร้อมกัน

- `POST /funds/navs/sync` ดึงเดี๋ยวนี้ (เฉพาะรหัสกองทุนของผู้ใช้) → `{"codes": 2, "navs_saved": 1350, "funds_updated": 2, "failed": [{"code": "X", "error": "ไม่พบกองทุนนี้ใน Finnomena"}]}` · `FUND_NAV_URL=off` → `503`
- `GET /funds/navs/status` → ต่อรหัสกองทุนของผู้ใช้: `[{"code", "first_date", "last_date", "days", "fetched_at"}]`
- `GET /funds/navs?code=K-USXNDQ-A(A)&since=2026-01-01&interval=day|week|month` NAV ที่เก็บไว้ของรหัสนั้น (ไม่สนตัวพิมพ์เล็กใหญ่) เรียงเก่าไปใหม่ `week`/`month` = ค่าสุดท้ายของแต่ละสัปดาห์/เดือน · interval อื่นได้ `422`
  ```json
  {"code": "K-USXNDQ-A(A)", "points": [{"date": "2026-01-02", "nav": 15.2104}],
   "stats": {"from": "2026-01-02", "to": "2026-11-13", "first": 15.2104, "last": 16.6036, "change": 1.3932,
             "change_pct": 9.16, "high": 17.1, "low": 13.9, "max_drawdown_pct": -18.71, "max_drawdown_at": "2026-04-08"}}
  ```
  `max_drawdown_pct`: ลดลงมากที่สุดจากจุดสูงสุดก่อนหน้าในช่วงนั้น
- `GET /funds/accounts/{account_id}/value-history?since=&interval=` มูลค่าของบัญชีกองทุนแต่ละวัน = หน่วยที่ถือวันนั้น × NAV วันนั้น (วันหยุดใช้ NAV วันทำการก่อนหน้า, ก่อนมีประวัติใช้ NAV ของรายการซื้อขาย) คู่กับต้นทุน (เฉลี่ย เหมือน portfolio) ตั้งแต่รายการแรก `by_fund` แยกมูลค่าตามรหัส · บัญชีของคนอื่นหรือไม่ใช่ investment ได้ `422`
  ```json
  {"account_id": 13, "name": "KAsset", "funds": ["K-USXNDQ-A(A)"],
   "points": [{"date": "2026-10-29", "value": 740.74, "cost": 600.0, "by_fund": {"K-USXNDQ-A(A)": 740.74}}],
   "stats": {"change_pct": 12.4, "max_drawdown_pct": -8.2, "...": "..."}}
  ```
  หน้าเว็บกองทุนวาดเป็นกราฟ "มูลค่าตามเวลา" (3 เดือน / 1 ปี / ทั้งหมด)

#### ✅ `POST /funds/trades` → 201
ระบุกองทุนด้วย `fund_id` หรือ `account_id` + `fund_code` (ส่งอย่างใดอย่างหนึ่ง ไม่งั้นได้ `422`) ถ้ารหัสนั้นยังไม่มีในบัญชี ระบบเพิ่มกองทุนให้ (ค้นชื่อและ NAV จาก Finnomena ก่อน) แล้วบันทึกรายการใน transaction เดียวกัน ถ้ารายการบันทึกไม่ได้ กองทุนใหม่ก็ไม่ถูกเพิ่ม
```json
{"fund_id": 1, "side": "buy", "trade_date": "2026-10-01", "units": "800.1234", "amount": "10000.00", "nav": null,
 "counter_account_id": 1, "transaction_id": null, "held_before": false, "note": null}
```
ต้องระบุที่มาของเงิน **อย่างใดอย่างหนึ่ง** เท่านั้น (ไม่ระบุ หรือระบุมากกว่าหนึ่ง ได้ `422`)
- `counter_account_id`: ถ้าเป็นการซื้อ คือบัญชีที่โอนเงินมา ถ้าเป็นการขาย คือบัญชีที่รับเงิน ระบบสร้าง transfer แบบ manual ที่ยืนยันแล้ว `occurred_at` = 00:00 ของวันทำรายการ `has_time = false` `merchant_raw = "ซื้อกองทุน <code>"` หรือ `"ขายกองทุน <code>"`
- `transaction_id`: transfer ที่มีอยู่แล้ว (root, ไม่ ignored) ที่เข้าบัญชีกองทุน (ถ้าซื้อ) หรือออกจากบัญชีกองทุน (ถ้าขาย) ยอดต้องเท่ากัน (`422`) transfer ที่ผูกกับรายการอื่นแล้วได้ `409`
- `held_before: true`: ใช้กับการซื้อเท่านั้น
- `nav` ถ้าไม่ส่ง ระบบใช้ `amount / units` (4 ตำแหน่ง) · ถ้าขายเกินหน่วยที่ถือ ณ วันนั้นได้ `422` และไม่บันทึกอะไรเลย

#### ✅ `POST /funds/switches` → 201
```json
{"from_fund_id": 1, "to_fund_id": 2, "trade_date": "2026-10-15", "amount": "1300.00", "units_out": "100",
 "units_in": "108.3333", "nav_out": null, "nav_in": null, "note": null}
```
สร้างการขาย `from` และการซื้อ `to` ยอด `amount` เท่ากัน · บัญชีเดียวกัน: ไม่มี transfer · คนละบัญชีกองทุน (สถาบันไหนก็ได้): สร้าง transfer `amount` จากบัญชีต้นทางไปบัญชีปลายทางผูกกับฝั่งขาย (`transaction_id`) และลบไปพร้อมกับการสับเปลี่ยน · กองทุนปลายทางส่ง `to_fund_id` หรือ `to_fund_code` อย่างใดอย่างหนึ่ง (`422` ถ้าส่งทั้งคู่หรือไม่ส่ง): รหัสที่ยังไม่มีในบัญชีของกองทุนต้นทางจะถูกเพิ่มในบัญชีนั้น และดึงชื่อ/NAV จาก Finnomena เหมือน `POST /funds/trades` บันทึกพร้อมกันหรือไม่บันทึกเลย · คืน `{"sell": {...}, "buy": {...}}`

#### ✅ `DELETE /funds/trades/{id}` → 204
- `new_transfer`: ลบ transfer ที่สร้างไว้ด้วย
- `linked_transfer`: transfer ยังอยู่ และกลับไปอยู่ใน `unlinked`
- `switch`: ลบฝั่งใดฝั่งหนึ่งจะลบทั้งสองฝั่ง

ถ้าการลบรายการซื้อทำให้การขายที่ตามมาขายเกินหน่วยที่มี ได้ `422` · ไม่มีการแก้ไขรายการ ให้ลบแล้วบันทึกใหม่

#### ✅ `GET /funds/accounts/{account_id}/history`
รายการซื้อขายของบัญชี เรียงจากใหม่ไปเก่า พร้อม transfer ที่อยู่เบื้องหลังแต่ละรายการ และ transfer ที่ยังไม่มีรายการผูก บัญชีที่ไม่ใช่ investment ได้ `422`
```json
{"account_id": 15, "name": "KAsset",
 "items": [{"id": 3, "fund_id": 2, "fund_code": "KFSDIV", "side": "buy", "trade_date": "2026-10-02", "units": 400.0,
            "amount": 5000.0, "nav": 12.5, "funding": "linked_transfer", "transaction_id": 88, "switched_from": null,
            "note": "DCA", "transfer_status": "confirmed", "transfer_at": "2026-10-02T02:30:00Z",
            "other_account": "KBank ใช้จ่าย", "switch_fund_code": null}],
 "unlinked": [{"transaction_id": 95, "occurred_at": "2026-10-27T03:05:00Z", "has_time": true, "status": "pending",
               "amount": 2000.0, "other_account": "KBank ใช้จ่าย", "description": "บลจ.กสิกรไทย"}]}
```
`other_account`: บัญชีที่เงินมาจาก (ซื้อ) หรือไปที่ (ขาย) · `switch_fund_code`: กองทุนอีกฝั่งของการสับเปลี่ยน · `unlinked[].amount` บวก = เข้าบัญชีกองทุน, ลบ = ออก

### กฎต่อผู้รับ (Merchant Memory)

#### ✅ `GET /merchant-rules`
กฎที่ระบบจำไว้ เรียงตามจำนวนครั้งที่ใช้
```json
[{"merchant_key": "ptt station", "action": "category", "category_id": 17, "category_name": "ค่าน้ำมัน",
  "counter_account_id": null, "account_name": null, "hit_count": 2, "last_confirmed_at": "2026-10-05T11:24:00+00:00",
  "transactions": 8}]
```
`merchant_key` ที่มี `|1234` ต่อท้ายคือกฎ transfer ที่จำแยกตามเลขท้ายปลายทาง · `transactions` = จำนวนรายการของผู้รับนี้

#### ✅ `DELETE /merchant-rules?merchant_key=...`
ลืมกฎ 1 ข้อ (`204`, `404` ถ้าไม่มี) รายการเดิมไม่เปลี่ยน มีผลเฉพาะการจัดหมวดครั้งต่อไป

### ตั้งค่า KTC

#### ✅ `PUT /settings/ktc-password` (K3)
Request `{"password": "..."}` → `204` เก็บแบบเข้ารหัส Fernet (`SECRET_KEY`) ใน `ledger.settings` key `ktc_pdf_password` ไม่มี endpoint ไหนคืนรหัสผ่านออกไป · `500` ถ้าไม่ได้ตั้ง `SECRET_KEY` (ข้อความไม่มีรหัสผ่าน)

#### ✅ `GET /settings/ktc-password/status`
Response `{"is_set": true, "updated_at": "2026-10-05T07:00:00+00:00"}`

#### ✅ `DELETE /settings/ktc-password`
`204`

### รายการและรายงาน (T4.1)

#### ✅ `GET /transactions`
รายการระดับบนสุด (root) เรียงใหม่สุดก่อน แต่ละรายการมีลูกทั้งหมดซ้อนอยู่ใน `children` ตัวกรองใช้กับ root เท่านั้น ส่วนต้นไม้จะได้ครบทั้งต้นเสมอ

| Query | ชนิด | หมายเหตุ |
|---|---|---|
| `status` | `pending \| confirmed \| ignored` | |
| `account_id` | int | |
| `month` | `YYYY-MM` | ตามเวลา Asia/Bangkok |
| `limit`, `offset` | int (1–1000, ค่าเริ่มต้น 200) | แบ่งหน้าตามจำนวน root |

```json
{
  "total": 152,
  "items": [{
    "id": 140, "parent_id": null, "account_id": 1, "counter_account_id": null,
    "node_type": "payment", "kind": "expense", "status": "pending", "needs_review": false,
    "amount": 269.0, "currency": "THB", "occurred_at": "2026-10-02T17:09:57+00:00", "has_time": true,
    "source": "kbank_email", "channel": "bill_payment",
    "merchant_raw": "MEB CORPORATION .,LTD", "merchant_key": "meb corporation ltd", "description": "bill_payment",
    "to_account": null, "memory_action": "category", "receipt_id": null, "receipts": 0, "ref_transaction_id": null,
    "category_id": 21, "category_source": "ai", "ai_confidence": 0.9, "ai_reason": "...",
    "confirmed_at": null, "children": []
  }]
}
```
- `category_source`: `none` (ยังไม่มีหมวด) · `memory` · `ai` · `user` (ผู้ใช้เลือก) · `manual` (บันทึกเอง) · `account` (เป็น transfer เพราะเลขปลายทางตรงกับบัญชีผู้ใช้)
- `kind = transfer`: โอนเข้าบัญชีตัวเอง `counter_account_id` คือบัญชีปลายทาง ไม่มีหมวดและไม่นับในรายงานรายจ่าย
- `to_account`: เลขปลายทางจากอีเมล (มีบางส่วนที่ธนาคารปิดไว้) · `memory_action`: กฎของผู้รับนี้ (`category` / `transfer` / `ask` / `null`)
- `channel` มาจาก parser เช่น `bill_payment`, `promptpay`, `transfer`, `donation`
- `needs_review = true` เมื่อผลรวมของลูกไม่เท่ากับแม่

#### ✅ `GET /transactions/{id}`
รายการเดียว (ไม่มี `children`) · `404` ถ้าไม่มี

#### ✅ `GET /transactions/{id}/details`
สำหรับแผงรายละเอียดในหน้าเว็บ: ฟิลด์เดียวกับ `GET /transactions/{id}` บวก
- `raw` (สิ่งที่ parser อ่านจากอีเมล เช่น `from_account`, `to_account`, `fee`, `balance_after`), `account_name`, `counter_account_name`, `category_th`, `source_ref`, `dedup_key`
- `ancestors`: รายการแม่จากบนลงล่าง `[{id, node_type, amount, merchant_raw, description}]`
- `email`: อีเมลที่รายการนี้มาจาก (หรือของรายการแม่ที่ใกล้สุด) `{id, source, subject, sender, received_at, has_html}` หรือ `null`
- `has_children`: มีรายการย่อย (หมวดเลือกที่รายการย่อย)
- `orders`: order ของ Shopee/Lazada ที่จับคู่กับรายการนี้ `[{platform, order_id, ordered_at, total_amount, sellers, payment_method}]`

#### ✅ `GET /transactions/{id}/email`
เนื้ออีเมลต้นฉบับเป็น `text/html` (อีเมลที่มีแต่ข้อความถูก escape ใส่ `<pre>`) พร้อม `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox` · หน้าเว็บดึงเป็นข้อความแล้วแสดงใน `<iframe sandbox srcdoc>` (nginx ห้าม frame ด้วย `X-Frame-Options`) · `404` ถ้าไม่มีอีเมล

#### ✅ `PATCH /transactions/{id}`
แก้เฉพาะฟิลด์ที่ส่งมา
```json
{"category_id": 12, "description": "ค่ากาแฟประชุม", "status": "ignored"}
{"transfer_account_id": 11}
{"remember": false}
```
- `category_id`: ต้องเป็นหมวด leaf ชนิดเดียวกับรายการ (รายจ่าย/รายรับ) (เลือกหมวดหลักที่มีหมวดย่อยไม่ได้) ตั้งแล้ว `category_source` จะเป็น `user` และจะไม่ถูก AI หรือ memory ทับ ถ้ารายการ confirm แล้ว การแก้หมวดจะบันทึก Merchant Memory ทันที
- `transfer_account_id`: เปลี่ยนเป็น**โอนเข้าบัญชีตัวเอง** (`kind=transfer`, ลบหมวด) ต้องเป็นบัญชีอื่นที่มีอยู่จริง ส่งคู่กับ `category_id` ไม่ได้ และการส่ง `category_id` จะเปลี่ยนรายการ transfer กลับเป็นรายจ่าย ทั้งสองฟิลด์ใช้ได้เฉพาะรายการ leaf
- `remember`: `false` = **ไม่ต้องจำผู้รับนี้** (ลบกฎที่เคยจำของผู้รับนี้ และตั้งกฎ `ask` ให้มีผลทันทีกับทุกรายการของผู้รับนี้) · `true` = ยกเลิก
- `status`: ตั้งได้แค่ `ignored` หรือ `pending` และมีผลกับทั้งต้นไม้ รายการที่ confirm แล้วเปลี่ยนสถานะกลับไม่ได้ ส่วนการ confirm ให้ใช้ endpoint ด้านล่าง

Errors: `404` · `422` หมวดใช้ไม่ได้ หรือเปลี่ยนสถานะไม่ได้

- `note`: โน้ตของผู้ใช้ แก้ได้ทุกรายการทุกสถานะ (ส่ง `""` หรือ `null` เพื่อลบ) แยกจาก `description` ที่เป็นข้อความจากแหล่งข้อมูล
- **รายการที่บันทึกเอง** (`source = manual`, `node_type = manual`) แก้ `amount`, `occurred_at`, `has_time`, `account_id`, `merchant` ได้เพิ่ม (เช่น ใส่วันโอนผิดจนไปอยู่หลังยอดยกมา) รายการจากอีเมล/บิลได้ `422`

#### ✅ `DELETE /transactions/{id}` → 204
ลบรายการที่บันทึกเอง (ยอดยกมาลบที่ `DELETE /accounts/{id}/opening-balance`) รายการจากอีเมล/บิลได้ `422`

#### ✅ `POST /transactions/confirm`
```json
{"ids": [140, 141]}
```
หรือ `{"all": true}` เพื่อ confirm ทุกรายการ pending
- confirm **ทั้งต้นไม้** ถ้าส่ง id ของลูกมา จะ confirm ทั้งต้นไม้ของ root นั้น
- รายการรายจ่าย leaf ที่ยังไม่มีหมวดจะได้ "Uncategorized"
- **Merchant Memory**: ทุก leaf ที่ confirm จะถูกจำเป็นกฎ แล้วใช้กับรายการ pending อื่นของผู้รับเดียวกันทันที เฉพาะรายการที่ `category_source` เป็น `none` หรือ `ai` (ไม่ทับที่ผู้ใช้เลือกเอง)
  - รายจ่ายที่มีหมวด (ยกเว้น Uncategorized) → กฎ `category` ต่อผู้รับ
  - transfer → กฎ `transfer` ต่อ **ผู้รับ + เลขท้าย 4 ตัวของปลายทาง** (เพราะชื่อผู้ใช้เองเป็นผู้รับในหลายบัญชี) และใช้กับรายการ pending ที่ปลายทางตรงกันเท่านั้น
  - ผู้รับที่ตั้งว่าไม่ต้องจำ (`ask`) จะไม่ถูกจำ
- ทุกขั้นตอนอยู่ใน DB transaction เดียว

```json
{"confirmed": 2, "remembered": 2, "remembered_transfers": 1, "applied_to_pending": 3}
```
Errors: `404` มี id ที่ไม่มีอยู่ (ไม่มีอะไรถูก confirm) · `422` ไม่ได้ส่ง `ids` หรือ `all`

#### ✅ `POST /transactions`
บันทึกรายจ่าย รายรับ หรือการโอนเข้าบัญชีตัวเองเอง (เช่น เงินสด, ค่าเช่าที่ได้รับ, ย้ายเงินไปบัญชีสำรอง) ได้สถานะ `confirmed` ทันที (`node_type=manual`, `source=manual`) `kind` = `expense` (ค่าเริ่มต้น), `income` หรือ `transfer` · expense/income ต้องมี `category_id` ชนิดเดียวกับ `kind` · `transfer` ต้องมี `transfer_account_id` (บัญชีของผู้ใช้ที่ไม่ใช่บัญชีต้นทาง) ไม่มีหมวด ไม่นับเป็นรายจ่าย (ขึ้นใน `transfers_out` ของสรุป) · รายรับและการโอนไม่ถูกจำใน Merchant Memory
```json
{"account_id": 1, "amount": "45.50", "occurred_at": "2026-09-20T12:30:00+07:00", "category_id": 3,
 "merchant": "ร้านข้าวมันไก่", "description": null, "has_time": true}
```
- `occurred_at` ต้องมี timezone
- ถ้าใส่ `merchant` จะบันทึก Merchant Memory ด้วย

Response `201`: รายการที่สร้าง · `422` ยอดไม่เป็นบวก, ไม่มี timezone, ไม่มี account หรือหมวดใช้ไม่ได้

#### ✅ `GET /reports/summary?month=YYYY-MM`
สรุปรายจ่ายรายเดือนจาก view `ledger.v_reportable_expenses` (เฉพาะ leaf ที่ confirmed และเป็น expense) จึงไม่นับรายการแม่และ transfer เดือนคิดตามเวลา Asia/Bangkok
```json
{
  "month": "2026-09", "total": 1150.0, "count": 4, "pending_not_counted": 52,
  "categories": [
    {"category_id": 1, "name_th": "อาหารและเครื่องดื่ม", "name_en": "Food & Dining", "count": 3, "amount": 450.0,
     "subcategories": [{"category_id": 4, "name_th": "คาเฟ่/เบเกอรี่", "name_en": "Cafe & Bakery", "count": 3, "amount": 450.0}]}
  ]
}
```
- หมวดหลักเรียงตามยอดมากไปน้อย หมวดที่ไม่มีหมวดย่อย (เช่น บริจาค, Uncategorized) จะมี `subcategories` ว่าง
- `pending_not_counted`: จำนวนรายการ root ที่ยัง pending ในเดือนนั้น (ยังไม่นับในยอด)
- `income`: รายรับที่ confirm แล้ว แยกตามหมวด (`{"total": 8000.0, "categories": [{"category_id": 31, "name_th": "ค่าเช่า", "name_en": "Rental Income", "count": 1, "amount": 8000.0}]}`) และ `net` = รายรับ − รายจ่าย
- กดหมวดในหน้าสรุปเพื่อดูรายการ: `GET /reports/expenses` · กดการ์ดรายรับ: `GET /reports/income`
- `transfers_out`: ยอดที่ confirm แล้วว่าโอนเข้าบัญชีตัวเอง แยกตามบัญชีปลายทาง แสดงให้เห็นว่าเงินไปไหน แต่ไม่รวมใน `total`
  ```json
  "transfers_out": [{"account_id": 10, "name": "TrueMoney", "count": 2, "amount": 1800.0}]
  ```


#### ✅ `GET /reports/expenses?month=YYYY-MM&category_id={id}`
รายการที่อยู่เบื้องหลังหมวดหนึ่งในสรุป (ถ้าเป็นหมวดหลักรวมหมวดย่อยด้วย) จาก `v_reportable_expenses` เรียงตามยอดมากไปน้อย
```json
[{"id": 211, "occurred_at": "2026-09-09T13:40:36Z", "has_time": true, "amount": 307.0, "merchant_raw": "TOPSUN เก้าอี้...",
  "description": "โซฟา 90 ซม.-แดง · Shopee camppao", "node_type": "order_item", "category_id": 12,
  "category_th": "งานอดิเรก/เครื่องเขียน", "account_name": "KBank ใช้จ่าย", "path": ["SHOPEEPAY", "Shopee · camppao"]}]
```
`path`: รายการแม่ (สูงสุด 2 ชั้น) ที่รายการนี้แยกออกมา · `422` เดือนผิดรูปแบบ

#### ✅ `GET /reports/income?month=YYYY-MM`
รายรับที่ confirm แล้วของเดือน (รายการที่อยู่เบื้องหลัง `income.total` ในสรุป) เรียงตามยอดมากไปน้อย หน้าเว็บกดแต่ละรายการเพื่อเปิดรายละเอียด (รายรับที่บันทึกเองแก้บัญชี/ยอด/เวลาได้)
```json
[{"id": 512, "occurred_at": "2026-10-01T02:00:00Z", "has_time": true, "amount": 8000.0, "merchant_raw": "ผู้เช่าห้อง",
  "description": null, "node_type": "manual", "note": null, "source": "manual", "category_id": 31,
  "category_th": "ค่าเช่า", "account_name": "KBank ออม"}]
```
`category_id` / `category_th` เป็น `null` ได้ · `422` เดือนผิดรูปแบบ
---

## gmail-service (`localhost:8000`)

ทุก endpoint รับ header `Authorization: Bearer <Google access token>` (ไม่บังคับ) ถ้าส่งมาจะอ่าน mailbox ของเจ้าของ token นั้น ถ้าไม่ส่งจะใช้ `token.json` token ที่ใช้ไม่ได้ได้ 401 expense-api ส่ง header นี้ตอน sync ให้ผู้ใช้ที่เชื่อม Gmail แล้ว

OAuth scope คือ `gmail.modify` อ่านได้และย้ายไปถังขยะได้ แต่ลบถาวรไม่ได้

#### ✅ `GET /api/emails`
| Query | ชนิด | หมายเหตุ |
|---|---|---|
| `labels` | string (ส่งซ้ำได้) | หลาย label = OR |
| `date_after`, `date_before` | `YYYY/MM/DD` | ตามรูปแบบ Gmail search |
| `search_text` | string | ต่อท้าย query ตรงๆ เช่น `from:x@y.com` |
| `max_results` | int 1–100 | ค่าเริ่มต้น 10 |
| `page_token` | string | `next_page_token` จาก response ก่อนหน้า |

Response
```json
{"query_used": "label:financial-kasikorn", "total_fetched": 1, "next_page_token": "0190...",
 "emails": [{"id": "1a0f...", "snippet": "...", "subject": "...", "sender": "K PLUS <KPLUS@kasikornbank.com>", "date": "Sat, 03 Oct 2026 10:52:03 +0700"}]}
```
ถ้ามี env `ALLOWED_LABELS` label ที่ไม่อยู่ในรายการจะได้ `400`

#### ✅ `GET /api/messages/{message_id}`
```json
{"id": "1a0f...", "thread_id": "1a0f...", "subject": "...", "sender": "...", "date": "...",
 "internal_date": "1790999523000", "label_ids": ["Label_123", "INBOX"],
 "text_body": "...", "html_body": "",
 "attachments": [{"attachment_id": "ANGj...", "filename": "statement.pdf", "mime_type": "application/pdf", "size": 182345}]}
```
`internal_date` เป็น epoch milliseconds ในรูป string

#### ✅ `GET /api/messages/{message_id}/attachments/{attachment_id}`
คืน bytes ของไฟล์แนบ (`application/octet-stream`)

#### ✅ `DELETE /api/messages/{message_id}`
ย้ายไปถังขยะ (กู้คืนได้ใน 30 วัน) คืน `{"id": "...", "label_ids": ["TRASH", ...]}`

Errors (ทุก endpoint ของ message): `400`/`404` id ผิด · `403` scope ไม่พอ (token เก่าที่เป็น readonly) · `500` Gmail หรือ token มีปัญหา (Gmail ตอบ 500 เป็นช่วงๆ เมื่อเรียกจำนวนมาก ผู้เรียกควร retry)

---

## credit-card-statement-service (`localhost:8003`)

#### ✅ `POST /upload-statement/`
multipart `file` เป็น CSV ที่มีคอลัมน์ `Date`, `Description` และ `Amount` คืน `[{"date": "...", "description": "...", "amount": 0.0}]` (endpoint เดิมก่อนโปรเจกต์นี้)

#### ✅ `POST /parse-ktc-pdf` (K1 ใน [ktc-track.md](ktc-track.md))
multipart: `file` (PDF ไม่เกิน 10 MB) และ `password` ปลดล็อกและอ่านในหน่วยความจำ ไม่เขียน PDF ที่ปลดล็อกแล้วลงดิสก์

Response
```json
{
  "statement": {"statement_date": "2026-09-25", "due_date": "2026-10-10", "card_masked": "4xxx-xxxx-xxxx-1234",
                "card_last4": "1234", "previous_balance": "5000.00", "total_new_balance": "3200.00", "minimum_payment": "320.00"},
  "lines": [
    {"transaction_date": "2026-09-01", "posting_date": "2026-09-02", "description": "SHOPEE", "amount": "1200.00",
     "approval_code": "123456", "type": "purchase"},
    {"transaction_date": "2026-09-05", "posting_date": "2026-09-05", "description": "PAYMENT - THANK YOU", "amount": "-5000.00",
     "approval_code": null, "type": "payment"}
  ]
}
```
- `amount` มีเครื่องหมาย: payment และ refund ติดลบ
- `type`: `purchase | payment | refund | fee | interest | other`
- endpoint ตรวจว่า `previous_balance` + ผลรวม `amount` ของทุก line = `total_new_balance` ถ้าไม่ตรงคืน `422`

Errors: `401 {"code": "wrong_password"}` · `413 {"code": "file_too_large"}` · `422 {"code": "..."}` อ่าน PDF ไม่ได้หรือ layout เปลี่ยน
