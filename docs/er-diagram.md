# ER diagram: schema `ledger`

สร้างจาก DB จริง (migration 0013, 2026-10-06; เพิ่ม `funds`, `fund_trades` จาก migration 0022-0023, 2026-10-31) ถ้าเพิ่ม migration ให้อัปเดตไฟล์นี้ด้วย ส่วนตาราง `alembic_version` ไม่ได้แสดง

ภาพ PNG: [er-diagram.png](er-diagram.png) (render จาก Mermaid ข้างล่าง ใช้ดูใน editor ที่ไม่รองรับ Mermaid ถ้าแก้ diagram ให้ render ใหม่ด้วย `npx @mermaid-js/mermaid-cli -i <ไฟล์ .mmd> -o docs/er-diagram.png -w 2400 -b white`)

```mermaid
erDiagram
    accounts {
        int user_id FK "เจ้าของข้อมูล"
        int id PK
        text name "UK ต่อผู้ใช้"
        text type "bank | credit_card | ewallet | cash | investment"
        text institution
        text masked_ref "เลขท้าย >= 4 ตัว ใช้จับคู่การโอน"
        char currency
        bool is_active
        text purpose
        int sort_order
        timestamptz created_at
    }

    categories {
        int id PK
        int parent_id FK "หมวดหลัก (NULL = หมวดหลัก)"
        text name_th "UK ร่วมกับ parent_id"
        text name_en
        text kind "expense | income"
        int sort_order
    }

    transactions {
        int user_id FK "เจ้าของข้อมูล"
        bigint id PK
        int account_id FK
        bigint parent_id FK "ต้นไม้ แม่ -> ลูก"
        text node_type "payment | statement | statement_line | order | order_item | adjustment | manual | opening_balance | receipt_item"
        text kind "expense | income | transfer | opening"
        int counter_account_id FK "บัญชีปลายทาง (บังคับเมื่อ transfer)"
        bigint ref_transaction_id FK "อ้างรายการที่เกี่ยวข้อง เช่น บิล KTC"
        text status "pending | confirmed | ignored"
        bool needs_review "ผลรวมลูก != แม่"
        numeric amount
        char currency
        timestamptz occurred_at
        bool has_time
        text source "kbank_email | ktc_pdf | shopee_email | lazada_email | wallet_screenshot | manual"
        text source_ref
        text dedup_key "UK ต่อผู้ใช้"
        text gmail_message_id
        text merchant_raw
        text merchant_key "ใช้ค้น merchant_memory"
        text description
        text note "โน้ตของผู้ใช้ แก้ได้ทุกรายการ"
        int category_id FK
        text category_source "none | memory | ai | user | manual | account"
        numeric ai_confidence
        text ai_reason
        jsonb raw
        bigint raw_email_id FK
        bigint receipt_id FK "ลูกที่มาจากใบเสร็จ"
        timestamptz confirmed_at
        timestamptz created_at
        timestamptz updated_at
    }

    merchant_memory {
        int user_id FK "เจ้าของข้อมูล"
        int id PK
        text merchant_key "UK ต่อผู้ใช้: ผู้รับ หรือ ผู้รับ|เลขท้ายปลายทาง (กฎ transfer)"
        text action "category | transfer | ask"
        int category_id FK "เมื่อ action = category"
        int counter_account_id FK "เมื่อ action = transfer"
        int hit_count
        timestamptz last_confirmed_at
    }

    email_sources {
        int user_id FK "เจ้าของข้อมูล"
        int id PK
        text source "UK ต่อผู้ใช้: kbank_email | ktc_pdf | shopee_email | lazada_email"
        text gmail_label
        text sender_filter
        int account_id FK
        bool is_active
        timestamptz updated_at
    }

    raw_emails {
        int user_id FK "เจ้าของข้อมูล"
        bigint id PK
        text gmail_message_id "UK ต่อผู้ใช้"
        text source "ตรงกับ email_sources.source (ไม่มี FK)"
        text gmail_label
        text subject
        text sender
        timestamptz received_at
        text text_body
        text html_body
        jsonb attachments "รายการไฟล์แนบ (metadata)"
        text parse_status "pending | parsed | skipped | failed"
        text parser_version
        text parse_error
        timestamptz parsed_at
        timestamptz fetched_at
    }

    raw_attachments {
        bigint id PK
        bigint raw_email_id FK "UK ร่วมกับ attachment_id"
        text attachment_id
        text filename
        text mime_type
        bytea content "ไฟล์ต้นฉบับ (PDF KTC ยังติดรหัส)"
    }

    ecommerce_orders {
        int user_id FK "เจ้าของข้อมูล"
        bigint id PK
        text platform "shopee | lazada (UK ร่วมกับ order_id)"
        text order_id
        timestamptz ordered_at
        numeric total_amount
        char currency
        text gmail_message_id
        jsonb raw
        bigint matched_txn_id FK "รายการจ่ายที่จับคู่ได้"
        bigint raw_email_id FK
        timestamptz created_at
    }

    ecommerce_order_items {
        bigint id PK
        bigint order_pk FK
        text kind "item | shipping | discount | coin | other"
        text name
        int quantity
        numeric amount
    }

    receipts {
        int user_id FK "เจ้าของข้อมูล"
        bigint id PK
        bigint transaction_id FK "รายการจ่ายที่แนบ"
        text storage_uri "path ใน RECEIPTS_DIR หรือ archive ตาม image_state (ไม่เก็บรูปใน DB)"
        text mime_type
        text sha256 "UK ต่อผู้ใช้"
        timestamptz uploaded_at
        text ocr_status "pending | done | failed"
        jsonb ocr_result "รายการที่อ่านได้ + หมวดที่เสนอ"
        text ocr_model
        text ocr_error
        timestamptz applied_at
        text image_state "full | archived (ย่อ อยู่ HDD archive) | removed"
        timestamptz image_state_at "เวลาที่ย้ายไป archive / ลบ"
    }

    wallet_screenshots {
        int user_id FK "เจ้าของข้อมูล"
        bigint id PK
        int account_id FK "บัญชี e-wallet (TrueMoney ฯลฯ)"
        text storage_uri "path ใน RECEIPTS_DIR หรือ archive ตาม image_state"
        text mime_type
        text sha256 "UK ต่อผู้ใช้"
        timestamptz uploaded_at
        text ocr_status "pending | done | failed"
        jsonb ocr_result "entries ที่อ่านได้ + ยอดคงเหลือ"
        text ocr_model
        text ocr_error
        jsonb ocr_progress "ขั้นระหว่างอ่านเบื้องหลัง"
        timestamptz ocr_progress_at "ขั้นขยับล่าสุด (ค้าง > 3 นาที = Stalled)"
        timestamptz applied_at
        text image_state "full | archived | removed"
        timestamptz image_state_at
    }

    funds {
        int user_id FK "เจ้าของข้อมูล"
        int id PK
        int account_id FK "บัญชีประเภท investment"
        text code "UK ต่อผู้ใช้ร่วมกับ account_id"
        text name
        numeric nav "NAV ล่าสุด (ดึงจาก Finnomena หรือใส่เอง)"
        date nav_date
        text nav_source "user | finnomena (0023)"
        bool is_active
        timestamptz created_at
    }

    fund_navs {
        text code PK "รหัสกองทุน ตัวใหญ่ (ใช้ร่วมทุกผู้ใช้)"
        date nav_date PK
        numeric nav
        timestamptz fetched_at "ดึงจาก Finnomena ทุกวัน"
    }

    fund_trades {
        int user_id FK "เจ้าของข้อมูล"
        bigint id PK
        int fund_id FK
        text side "buy | sell"
        date trade_date
        numeric units
        numeric amount "เงินที่จ่ายซื้อ / ได้จากการขาย"
        numeric nav
        text funding "new_transfer | linked_transfer | held_before | switch"
        bigint transaction_id FK "transfer ที่จ่าย/รับเงิน (UK)"
        bigint switched_from FK "ฝั่งซื้อของการสับเปลี่ยน -> ฝั่งขาย"
        text note
        timestamptz created_at
    }

    sync_runs {
        int user_id FK "เจ้าของข้อมูล"
        int id PK
        timestamptz started_at
        timestamptz finished_at
        text status "running | success | failed"
        timestamptz range_from
        timestamptz range_to
        jsonb counts
        text error
    }

    settings {
        int user_id FK "เจ้าของข้อมูล"
        text key PK "PK ร่วมกับ user_id เช่น ktc_pdf_password"
        text value_encrypted "Fernet"
        timestamptz updated_at
    }

    users {
        int id PK "1 = เจ้าของข้อมูลเดิม"
        text email UK "ตัวเล็กเสมอ"
        text name "จาก Google"
        text role "admin | member"
        bool is_active
        timestamptz created_at
        timestamptz last_login_at
    }

    gmail_connections {
        int user_id PK "FK users"
        text gmail_address
        text refresh_token_encrypted "Fernet (SECRET_KEY)"
        text scopes "gmail.readonly"
        timestamptz connected_at
        timestamptz last_used_at
        text last_error "expired | secret_key"
    }

    auth_sessions {
        bigint id PK
        int user_id FK
        text token_hash UK "sha256 ของ cookie"
        text user_agent
        timestamptz created_at
        timestamptz last_seen_at
        timestamptz expires_at
    }

    api_tokens {
        int id PK
        int user_id FK
        text name
        text token_prefix "8 ตัวแรก ไว้แสดง"
        text token_hash UK "sha256 ของ token"
        timestamptz created_at
        timestamptz expires_at "NULL = ไม่หมดอายุ"
        timestamptz last_used_at
        timestamptz revoked_at
    }

    oauth_clients {
        text client_id PK "Claude ลงทะเบียนเอง (RFC 7591)"
        jsonb info "redirect_uris, client_name"
        timestamptz created_at
    }

    oauth_codes {
        text code_hash PK "sha256, ใช้ได้ครั้งเดียว 5 นาที"
        text client_id FK
        int user_id FK
        jsonb data "redirect_uri, code_challenge, scopes, resource"
        timestamptz expires_at
    }

    oauth_tokens {
        bigint id PK
        text token_hash UK "sha256 ของ mcp_at_ / mcp_rt_"
        text kind "access | refresh"
        text grant_id "การอนุญาตหนึ่งครั้ง (refresh แล้วยังเหมือนเดิม)"
        text client_id FK
        int user_id FK
        text_arr scopes "read"
        text resource "PUBLIC_BASE_URL/mcp"
        timestamptz expires_at
        timestamptz last_used_at
        timestamptz revoked_at
    }

    accounts ||--o{ transactions : "account_id"
    accounts |o--o{ transactions : "counter_account_id"
    accounts |o--o{ email_sources : "account_id"
    categories |o--o{ categories : "parent_id"
    categories |o--o{ transactions : "category_id"
    categories |o--o{ merchant_memory : "category_id"
    accounts |o--o{ merchant_memory : "counter_account_id"
    transactions |o--o{ transactions : "parent_id"
    transactions |o--o{ transactions : "ref_transaction_id"
    transactions |o--o{ ecommerce_orders : "matched_txn_id"
    raw_emails |o--o{ transactions : "raw_email_id"
    raw_emails |o--o{ ecommerce_orders : "raw_email_id"
    raw_emails ||--o{ raw_attachments : "raw_email_id"
    ecommerce_orders ||--o{ ecommerce_order_items : "order_pk"
    transactions |o--o{ receipts : "transaction_id"
    receipts |o--o{ transactions : "receipt_id"
    email_sources ||..o{ raw_emails : "source (ตรรกะ ไม่มี FK)"
    accounts ||--o{ wallet_screenshots : "account_id"
    wallet_screenshots ||..o{ transactions : "raw.screenshot_id (ตรรกะ ไม่มี FK)"
    accounts ||--o{ funds : "account_id"
    funds ||--o{ fund_trades : "fund_id"
    funds ||..o{ fund_navs : "upper(code) (ตรรกะ ไม่มี FK)"
    transactions |o--o| fund_trades : "transaction_id"
    fund_trades |o--o| fund_trades : "switched_from"
    users ||--o{ accounts : "user_id (และทุกตารางข้อมูล)"
    users ||--o{ auth_sessions : "user_id"
    users ||--o| gmail_connections : "user_id"
    users ||--o{ api_tokens : "user_id"
    users ||--o{ oauth_tokens : "user_id"
    oauth_clients ||--o{ oauth_codes : "client_id"
    oauth_clients ||--o{ oauth_tokens : "client_id"
```

## กลุ่มของตาราง

| กลุ่ม | ตาราง | หน้าที่ |
|---|---|---|
| ข้อมูลหลัก (master) | `accounts`, `categories` | บัญชีของผู้ใช้ และหมวดหมู่ 2 ระดับ |
| ledger | `transactions` | ทุกรายการ เก็บเป็นต้นไม้ในตารางเดียว |
| การเรียนรู้ | `merchant_memory` | กฎต่อผู้รับที่ผู้ใช้เคยยืนยัน: หมวด / โอนเข้าบัญชีตัวเอง / ไม่ต้องจำ |
| ข้อมูลดิบ | `email_sources`, `raw_emails`, `raw_attachments`, `sync_runs` | label ต่อแหล่ง อีเมล/ไฟล์ต้นฉบับ และประวัติ sync |
| รอจับคู่ | `ecommerce_orders`, `ecommerce_order_items` | order ของ Shopee/Lazada จากอีเมล `matched_txn_id` ชี้รายการจ่ายที่แยกเป็น order แล้ว |
| ใบเสร็จ | `receipts` | รูปใบเสร็จและผลที่อ่านได้ ลูกที่แยกออกมาชี้กลับด้วย `transactions.receipt_id` |
| รูปหน้าจอ wallet | `wallet_screenshots` | รูปประวัติรายการจากแอป e-wallet และผลที่อ่านได้ รายการที่บันทึกมี `source = wallet_screenshot` และ `raw.screenshot_id` |
| กองทุน | `funds`, `fund_trades`, `fund_navs` | กองทุนในบัญชี investment และรายการซื้อ/ขาย/สับเปลี่ยน (หน่วย, ยอดเงิน, NAV) ที่บันทึกเอง บัญชีกองทุนไม่มีเงินค้าง เงินเข้า/ออกเป็น transfer ใน `transactions` และแต่ละรายการซื้อขายชี้ไปที่ transfer ของตัวเองด้วย `transaction_id` (ยกเว้น `held_before` และ `switch`) · `fund_navs` = NAV รายวันของทุกรหัสที่มีคนถือ ดึงจาก Finnomena ทุกวัน (0025) ใช้วาดกราฟมูลค่าตามเวลา |
| ความลับ | `settings` | ค่าที่เข้ารหัส เช่น รหัส PDF ของ KTC |
| ผู้ใช้ | `users`, `auth_sessions`, `api_tokens`, `gmail_connections` | ผู้ใช้ (admin/member), session จาก Google sign-in และ API token เก็บแค่ sha256 ของความลับ, Gmail ของแต่ละคน (refresh token เข้ารหัส) |
| Claude connector (MCP) | `oauth_clients`, `oauth_codes`, `oauth_tokens` | OAuth ของ MCP connector: client ที่ลงทะเบียน, code ครั้งเดียว และ token อ่านอย่างเดียว (เก็บแค่ sha256) ใช้ได้แค่ `/mcp` |

## View

- **`v_reportable_expenses`**: `transactions` ที่ `status = 'confirmed'`, `kind = 'expense'` และไม่มีลูก (leaf) เป็นแหล่งเดียวของรายงานรายจ่าย จึงไม่นับรายการแม่และ transfer

- **`v_account_postings`**: ความเคลื่อนไหวของเงินต่อบัญชี (บวก = เข้า, ลบ = ออก) ใช้คำนวณยอดคงเหลือ ขาบัญชีมาจากรายการ root (expense/transfer ออก, income/opening เข้า) และทุก transfer มีอีกขาเข้าบัญชีปลายทาง การโอนระหว่างบัญชีตัวเองจึงรวมกันได้ 0

## กติกาที่ schema บังคับ

- **ข้อมูลแยกต่อผู้ใช้ (P7.2)**: ทุกตารางข้อมูลมี `user_id` (ยกเว้น `categories` ที่ใช้ร่วม และ `raw_attachments` / `ecommerce_order_items` ที่ตามแม่) unique key เป็นต่อผู้ใช้ และ FK ระหว่างแถวข้อมูลรวม `user_id` ด้วย เช่น `transactions (account_id, user_id) → accounts (id, user_id)` DB จึงไม่ยอมให้แถวของคนหนึ่งชี้ไปที่บัญชี/รายการ/อีเมล/ใบเสร็จของอีกคน FK ที่ต้อง SET NULL ใช้ `ON DELETE SET NULL (column)` เพื่อไม่ล้าง `user_id`
- view ทั้งสองมีคอลัมน์ `user_id` ทุก query ต้องกรองด้วย

- `transactions.kind = 'transfer'` ต้องมี `counter_account_id`
- `transactions.dedup_key` ไม่ซ้ำ ทำให้ sync ซ้ำได้โดยไม่เกิดรายการซ้ำ
- ลบรายการแม่จะลบลูกทั้งต้นไม้ (`parent_id ON DELETE CASCADE`) ลบอีเมลดิบจะลบไฟล์แนบ ส่วนรายการที่อ้างอีเมลนั้นจะเหลือ `raw_email_id = NULL`
- `email_sources` จะเปิด (`is_active`) ได้ก็ต่อเมื่อมี `gmail_label`

## จะเปลี่ยนใน Phase 6 (ยังไม่มีใน DB)

