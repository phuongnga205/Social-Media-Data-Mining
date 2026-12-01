# HƯỚNG DẪN STAGE 1 — DỌN SẠCH, KHỬ TRÙNG LẶP & GHÉP DỮ LIỆU

- **File code:** [`src/stage_01_clean_and_merge.py`](../src/stage_01_clean_and_merge.py)
- **Người phụ trách:** **M1**
- **Thời gian:** Ngày 1–2 (chạy thử) & Ngày 3 (chạy trên toàn bộ dữ liệu cào đủ 36 sự kiện).

---

## 1. Stage 1 làm những việc gì? (Hiểu nhanh trong 30 giây)

Bạn chỉ cần bỏ 3 file dữ liệu thô vào thư mục `data/raw/` rồi chạy đúng **1 dòng lệnh**. Code sẽ tự động làm hết 5 việc sau:

1. **Đọc danh sách 36 sự kiện (`links.xlsx`):** Tự chuẩn hóa tên 6 lĩnh vực, nhãn `Drama` (`1`) / `Positive` (`0`), tính lại đúng khoảng ngày 60 ngày ($T-30$ đến $T+30$) và gom toàn bộ link từ các tab `_Nga`, `_Luan`, `_Thanh`.
2. **Làm sạch bảng bài đăng (`output_posts.csv`):** Giữ nguyên ID 18 chữ số (không bị lỗi làm tròn), bỏ bài trùng lặp, chuẩn hóa ngày giờ đăng, làm sạch caption. **Riêng bài `reel`** bị trống 7 cột cảm xúc thì **giữ trống (`NaN`)** kèm cột đánh dấu `has_reaction_breakdown = 0` chứ không điền số `0` bừa.
3. **Làm sạch & lọc rác bảng bình luận (`output_comments.csv`):**
   - Xóa bình luận trùng `comment_id`, sửa lỗi viết tắt/teencode tiếng Việt (`ko → không`, `đc → được`, `ck → chồng`...), bỏ link rác/số điện thoại.
   - Tự động đánh dấu bình luận rác để các bước sau bỏ qua: spam bán hàng Shopee/affiliate (`info đồ cổ mặc nè`), bình luận chỉ tag tên bạn bè (`Ngoc Pham`, `Karl Rin`), bình luận chỉ chấm `.`, và bình luận copy-paste giống nhau $\ge 90\%$.
4. **Tự động ghép từng bài & bình luận về đúng `event_id`:** Khớp lần lượt theo danh sách ghi đè thủ công → theo URL link → theo tên KOL (`target_entity`). Bài nào không khớp sẽ tách riêng ra file `posts_unmapped.csv` để kiểm tra.
5. **Tự xuất bảng báo cáo kiểm tra lỗi** vào `outputs/tables/` (báo rõ sự kiện nào thiếu thông tin, link nào bị trùng, mỗi ngành đã cào được bao nhiêu bài/bình luận).

---

## 2. Cần đặt file Input ở đâu?

Copy 3 file dữ liệu thô vào thư mục `data/raw/` (thư mục này đã bị `.gitignore`, không đẩy lên GitHub):

| File cần có | Đặt tại | Ghi chú |
| :--- | :--- | :--- |
| File Excel danh sách sự kiện & link | `data/raw/links.xlsx` (hoặc `links (1).xlsx`) | Code tự nhận cả 2 tên file. |
| File bài đăng Facebook đã cào | `data/raw/output_posts.csv` | Đủ 23 cột do tool cào xuất ra. |
| File bình luận Facebook đã cào | `data/raw/output_comments.csv` | Đủ 19 cột do tool cào xuất ra. |

> *Nếu mỗi thành viên cào ra file CSV riêng* (ví dụ `m2_posts.csv`, `m3_posts.csv`, `m4_posts.csv`), cứ bỏ tất cả vào `data/raw/` rồi dùng lệnh gộp nhiều file ở mục 3 bên dưới — **không cần ghép tay bằng Excel!**

---

## 3. Lệnh chạy Stage 1 (Copy-paste vào Terminal)

### Cách 1: Chạy cơ bản (khi có 1 file `output_posts.csv` và 1 file `output_comments.csv`)
```bash
python3 src/stage_01_clean_and_merge.py
```

### Cách 2: Chạy khi có nhiều file CSV từ các thành viên trong `data/raw/`
```bash
python3 src/stage_01_clean_and_merge.py \
  --posts-path "data/raw/*posts*.csv" \
  --comments-path "data/raw/*comments*.csv" \
  --links-path "data/raw/links.xlsx"
```

### Cách 3: Chạy kiểm tra gắt trước khi chốt dữ liệu (báo lỗi ngay nếu còn bài chưa ghép được)
```bash
python3 src/stage_01_clean_and_merge.py --strict
```

---

## 4. Chạy xong nhận được những file gì?

### A. Dữ liệu sạch giao cho Stage 2 & Stage 3 (nằm trong `data/processed/`)

| File đầu ra | Nội dung & các cột quan trọng nhất cần biết |
| :--- | :--- |
| `events_master.csv` | Danh sách 36 sự kiện chuẩn: `event_id`, `kol_name`, `domain`, `event_type`, `is_crisis` (`1`=Drama, `0`=Positive), `anchor_date`, `window_start`, `window_end`. |
| `link_registry.csv` | Toàn bộ URL từ các tab thành viên trong Excel, đã nối `event_id` và gắn cờ link trùng / link Group. |
| `posts_clean.csv` | Bảng bài đăng sạch (giữ đủ 23 cột gốc + thêm): `published_date`, `has_reaction_breakdown` (`0` với bài Reel), `post_angry_ratio`, `post_haha_ratio`, `post_love_ratio`, `post_text_clean`, `event_id`, `domain`, `is_crisis`, `days_from_anchor`, `in_60d_window`. |
| `comments_clean.csv` | Bảng bình luận sạch (giữ đủ 19 cột gốc + thêm): `comment_date`, `hours_since_post`, `cmt_haha_ratio`, `cmt_angry_ratio`, `comment_text_clean` (có emoji), `comment_text_plain` (emoji đổi thành chữ), `is_spam_seeding`, `is_tag_only`, `is_near_dup`, **`is_valid_for_nlp`** (`1`=dùng cho Stage 3), **`is_valid_for_temporal`** (`1`=dùng cho Stage 2), `event_id`, `domain`, `is_crisis`. |
| `posts_unmapped.csv` & `comments_unmapped.csv` | Những bài/bình luận chưa ghép được `event_id` (khi chốt dữ liệu thật thì file này cần trống). |

### B. Bảng kiểm tra chất lượng dữ liệu (nằm trong `outputs/tables/`)

Mở 3 file này đầu tiên sau khi chạy để xem dữ liệu đã ổn chưa:
1. `stage_01_data_quality_summary.csv` — Bảng tổng hợp 1 trang: có bao nhiêu sự kiện đủ thông tin, bao nhiêu bài đăng, bao nhiêu bình luận sạch, bao nhiêu spam.
2. `stage_01_event_coverage.csv` — Xem chi tiết từng sự kiện trong 36 sự kiện đã cào được mấy bài, mấy bình luận, đã đủ điều kiện chạy mô hình (`ready_for_modeling == 1`) chưa.
3. `stage_01_qa_issues.csv` — Liệt kê rõ từng lỗi (`ERROR` / `WARNING`) để sửa ngay.

---

## 5. Gặp lỗi thì xử lý thế nào?

| Tình huống | Cách sửa cực nhanh |
| :--- | :--- |
| `stage_01_qa_issues.csv` báo `ERROR: incomplete_event_metadata` | Vào `links.xlsx` điền đủ tên KOL, tên sự kiện và `anchor_date` cho sự kiện đó rồi chạy lại. |
| Có bài nằm trong `posts_unmapped.csv` vì tên KOL viết hơi khác (vd. `"Mẹ Bắp"` thay vì `"Mẹ bé bắp"`) | Mở [`configs/kol_aliases.csv`](../configs/kol_aliases.csv), thêm 1 dòng `Tên viết tắt,Tên chuẩn trong links.xlsx` rồi chạy lại. |
| Có bài bị đổi link nên không khớp URL lẫn tên KOL | Mở [`configs/post_event_overrides.csv`](../configs/post_event_overrides.csv), điền `post_id,event_id` rồi chạy lại. |

---

## 6. Checklist đánh dấu Xong Stage 1

- [ ] Chạy `python3 src/stage_01_clean_and_merge.py` không báo lỗi.
- [ ] File `outputs/tables/stage_01_qa_issues.csv` không còn dòng `ERROR`.
- [ ] Toàn bộ 36 sự kiện đã có dữ liệu trong `stage_01_event_coverage.csv` và `posts_unmapped.csv` không còn bài thật bị sót.
- [ ] Đã gửi thư mục `data/processed/` sạch lên Drive nhóm cho M2 (Stage 2) và M3 (Stage 3) chạy tiếp.
