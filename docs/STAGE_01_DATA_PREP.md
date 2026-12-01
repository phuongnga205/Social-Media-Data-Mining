# STAGE 01 — TIỀN XỬ LÝ, KHỬ TRÙNG LẶP, GHÉP SỰ KIỆN & KIỂM ĐỊNH CHẤT LƯỢNG DỮ LIỆU

- **Script chính:** [`src/stage_01_clean_and_merge.py`](../src/stage_01_clean_and_merge.py)
- **Thư viện dùng chung:** [`src/common/paths.py`](../src/common/paths.py), [`src/common/text_vi.py`](../src/common/text_vi.py)
- **Người phụ trách:** **M1 (Tech Lead & Data Engineer)**
- **Mốc hoàn thành:** Ngày 1–2 (01/12 – 02/12) bản khung; Ngày 3 (03/12) bản Data Freeze đầy đủ 36 sự kiện.

---

## 1. Mục tiêu của Stage 1

Stage 1 đóng vai trò **cổng kiểm soát chất lượng dữ liệu đầu vào (Data Quality Gate)** cho toàn bộ pipeline, thực hiện 6 nhiệm vụ tự động:

1. **Chuẩn hóa danh mục Ground Truth (`links.xlsx`):** Đọc sheet `36_Ground_Truth_Events`, `KOL_Profiles` và các tab link thành viên (`_Nga`, `_Luan`, `_Thanh`, ...); chuẩn hóa tên 6 lĩnh vực, nhãn `Drama`/`Positive`, tính lại cửa sổ 60 ngày chuẩn $[T-30, T+30]$ theo `anchor_date` và chuẩn hóa toàn bộ URL Facebook.
2. **Bảo toàn khóa ID 18 chữ số & chuẩn hóa thời gian:** Ép đọc `post_id`, `comment_id`, `parent_comment_id`, `author_id`, `commenter_id` dạng chuỗi (`str`) tránh mất độ chính xác `float64`; chuẩn hóa `published_time` và `comment_time` về ISO `YYYY-MM-DD HH:MM:SS`.
3. **Xử lý thiếu dữ liệu (`NaN`) đúng bản chất nền tảng:**
   - **Bài đăng (`output_posts.csv`):** Bài `reel` bị `NaN` ở 7 cột `react_*` được **giữ nguyên `NaN`** (kiểu `Int64`) và gắn cờ `has_reaction_breakdown = 0`, tuyệt đối không điền `0` giả.
   - **Bình luận (`output_comments.csv`):** Chỉ điền `0` cho `cmt_react_*` khi `cmt_total_reactions == 0` (cơ chế bỏ qua reaction rỗng của scraper); nếu `cmt_total_reactions > 0` mà thiếu chi tiết thì giữ nguyên `NaN` và đặt `has_cmt_reaction_breakdown = 0`.
4. **Làm sạch văn bản tiếng Việt & gắn cờ nhiễu minh bạch:**
   - Chuẩn hóa Unicode NFC, dấu thanh kiểu cũ/mới, teencode phổ biến, ký tự kéo dài, emoticon → emoji; tạo song song hai góc nhìn `comment_text_clean` (giữ emoji cho Transformer) và `comment_text_plain` (chuyển emoji thành từ khóa tiếng Việt cho TF-IDF / BERTopic).
   - Khử trùng lặp theo `post_id`/`comment_id`, gắn cờ trùng lặp nội dung tuyệt đối (`is_exact_text_dup`) và gần đúng trong cùng bài đăng (`is_near_dup`, mặc định ngưỡng `0.90`).
   - Gắn cờ tự động bình luận rác: `is_spam_seeding` (affiliate Shopee, seeding bán đồ `info set`, link chia sẻ rác), `is_tag_only` (chỉ tag tên bạn bè), `is_punctuation_only`, `is_emoji_only`, từ đó tổng hợp hai cờ đầu ra cho Stage sau: **`is_valid_for_nlp`** và **`is_valid_for_temporal`**.
5. **Ghép sự kiện theo thác 4 tầng (4-Tier Event Mapping Waterfall):**
   - **Tầng 1:** Bảng ghi đè thủ công [`configs/post_event_overrides.csv`](../configs/post_event_overrides.csv) (theo `post_id`).
   - **Tầng 2:** Khớp URL chuẩn hóa hoặc FB ID/token trích xuất từ `target_input` / `post_url` với `link_registry.csv`.
   - **Tầng 3:** Khớp tên thực thể `target_entity` (đã ánh xạ bí danh qua [`configs/kol_aliases.csv`](../configs/kol_aliases.csv)) với `events_master.csv`.
   - **Tầng 4:** Nếu không khớp, gán `event_id = "UNMAPPED"` và tách riêng sang `posts_unmapped.csv` / `comments_unmapped.csv` để M1 xử lý, không làm sập pipeline.
6. **Xuất báo cáo thống kê chất lượng dữ liệu tự động** vào `outputs/tables/`.

---

## 2. Cấu trúc file Input (Đặt ở đâu?)

Đặt các file dữ liệu thô vào thư mục `data/raw/` (thư mục này đã được `.gitignore`, không đẩy lên GitHub):

| File Input | Vị trí mặc định | Yêu cầu cấu trúc |
| :--- | :--- | :--- |
| File Ground Truth & Link | `data/raw/links.xlsx` (hoặc `data/raw/links (1).xlsx`) | Gồm sheet `36_Ground_Truth_Events`, `KOL_Profiles`, và các sheet link thành viên bắt đầu bằng dấu `_` (vd. `_Nga`, `_Luan`, `_Thanh`). |
| Dữ liệu bài đăng cào | `data/raw/output_posts.csv` (hoặc nhiều file `data/raw/*posts*.csv`) | Đủ **23 cột**: `post_id`, `post_url`, `input_author_name`, `target_entity`, `target_input`, `post_type`, `author_name`, `author_id`, `author_url`, `published_time`, `text`, `post_text`, `shared_text`, `total_reactions`, `total_comments`, `total_shares`, `react_like`, `react_love`, `react_care`, `react_haha`, `react_wow`, `react_sad`, `react_angry`. |
| Dữ liệu bình luận cào | `data/raw/output_comments.csv` (hoặc nhiều file `data/raw/*comments*.csv`) | Đủ **19 cột**: `post_id`, `comment_id`, `comment_level`, `parent_comment_id`, `reply_to_name`, `reply_count`, `commenter_name`, `commenter_id`, `commenter_url`, `comment_time`, `comment_text`, `cmt_total_reactions`, `cmt_react_like`, `cmt_react_love`, `cmt_react_care`, `cmt_react_haha`, `cmt_react_wow`, `cmt_react_sad`, `cmt_react_angry`. |
| Bảng cấu hình ánh xạ | `configs/kol_aliases.csv`, `configs/event_overrides.csv`, `configs/post_event_overrides.csv` | Đã có sẵn trong repo; cập nhật thêm dòng mới khi gặp tên KOL biến thể hoặc bài đăng cần gán thủ công. |

---

## 3. Lệnh CLI chạy Stage 1

### Chạy mặc định (1 cặp file `output_posts.csv` & `output_comments.csv` trong `data/raw/`)
```bash
python3 src/stage_01_clean_and_merge.py
```

### Chạy khi nhóm gộp nhiều batch CSV (mỗi thành viên cào 1 file riêng trong `data/raw/`)
```bash
python3 src/stage_01_clean_and_merge.py \
  --posts-path "data/raw/*posts*.csv" \
  --comments-path "data/raw/*comments*.csv" \
  --links-path "data/raw/links.xlsx"
```

### Chạy ở chế độ kiểm định nghiêm ngặt (`--strict` — thoát lỗi nếu còn `ERROR` hoặc bài `UNMAPPED`)
```bash
python3 src/stage_01_clean_and_merge.py --strict
```

### Các tham số tùy chọn khác
| Tham số | Mặc định | Ý nghĩa |
| :--- | :--- | :--- |
| `--posts-path` | `data/raw/output_posts.csv` | Đường dẫn 1 file CSV, thư mục, hoặc glob pattern cho dữ liệu bài đăng. |
| `--comments-path` | `data/raw/output_comments.csv` | Đường dẫn 1 file CSV, thư mục, hoặc glob pattern cho dữ liệu bình luận. |
| `--links-path` | Tự tìm `links.xlsx` / `links (1).xlsx` | Đường dẫn file Excel ground truth. |
| `--out-dir` | `data/processed` | Thư mục lưu các file dữ liệu sạch. |
| `--tables-dir` | `outputs/tables` | Thư mục lưu bảng báo cáo thống kê QA. |
| `--near-dup-threshold` | `0.90` | Ngưỡng tương đồng `[0, 1]` để gắn cờ bình luận trùng gần đúng trong cùng một bài đăng. |

---

## 4. Mô tả chi tiết các file Output

### 4.1. Dữ liệu sạch (`data/processed/`)

| File | Số cột | Khóa chính | Nội dung chính |
| :--- | :---: | :--- | :--- |
| `events_master.csv` | 14 | `event_id` | Bảng chuẩn 36 sự kiện: `event_id`, `kol_name`, `kol_key`, `event_name`, `domain_code`, `domain`, `event_type`, `is_crisis`, `anchor_date`, `window_start`, `window_end`, `assignee`, `crawl_status`, `metadata_status`. |
| `link_registry.csv` | 11 | `canonical_url` | Danh sách toàn bộ URL trích xuất từ các tab thành viên, đã nối `event_id`, gắn cờ `is_group_url` và `is_duplicate_url`. |
| `posts_clean.csv` | 60 | `post_id` | 23 cột gốc + thời gian chuẩn hóa + tỷ lệ reaction an toàn (`has_reaction_breakdown`, `post_angry_ratio`, `post_haha_ratio`, `post_neg_react_ratio`...) + caption làm sạch + nhãn sự kiện (`event_id`, `domain`, `is_crisis`, `days_from_anchor`, `in_60d_window`, `is_kol_own_post`). |
| `comments_clean.csv` | 68 | `comment_id` | 19 cột gốc + thời gian & độ trễ (`hours_since_post`, `days_from_anchor`) + tỷ lệ reaction bình luận (`cmt_haha_ratio`, `cmt_angry_ratio`, `cmt_love_ratio`) + cấu trúc thread (`is_reply`, `is_orphan_reply`, `reply_depth`, `is_author_reply`) + văn bản làm sạch (`comment_text_clean`, `comment_text_plain`) + tín hiệu emoji/từ vựng (`emo_laugh..emo_positive`, `n_toxic`, `n_laugh_token`) + cờ lọc (`is_spam_seeding`, `is_tag_only`, `is_near_dup`, **`is_valid_for_nlp`**, **`is_valid_for_temporal`**) + nhãn sự kiện kế thừa. |
| `posts_unmapped.csv` | 60 | `post_id` | Tập con bài đăng chưa ghép được `event_id` để rà soát nhanh. |
| `comments_unmapped.csv` | 68 | `comment_id` | Bình luận thuộc các bài đăng chưa ghép được `event_id`. |

### 4.2. Báo cáo chất lượng dữ liệu (`outputs/tables/`)

| File | Mô tả |
| :--- | :--- |
| `stage_01_data_quality_summary.csv` | Bảng tổng hợp toàn bộ chỉ số QA (tổng sự kiện, bài đăng, tỷ lệ Reel, bình luận sạch NLP, tỷ lệ spam/tag/near-dup, số lỗi QA). |
| `stage_01_event_coverage.csv` | Bảng theo dõi độ phủ từng sự kiện trong 36 sự kiện: số link trong Excel, số bài đã cào, số Reel, tổng bình luận, số bình luận hợp lệ NLP, khoảng ngày bình luận, cờ `ready_for_modeling`. |
| `stage_01_domain_summary.csv` | Tổng hợp theo 6 lĩnh vực: số sự kiện Drama vs Positive, số bài, số Reel, số bình luận sạch. |
| `stage_01_qa_issues.csv` | Danh sách chi tiết từng bất thường phân mức `ERROR` / `WARNING` / `INFO` (thiếu thông tin sự kiện, lệch ngày cửa sổ, URL trùng lặp, bài unmapped, link Group). |
| `stage_01_summary.json` | Bản tóm tắt JSON phục vụ script kiểm thử tự động và dashboard. |

---

## 5. Quy trình xử lý nhanh khi phát hiện lỗi QA

1. **Có dòng `incomplete_event_metadata` (`ERROR`):** Cập nhật bổ sung tên KOL, tên sự kiện và `anchor_date` trực tiếp trong `links.xlsx` (hoặc tạm thời trong `configs/event_overrides.csv`), sau đó chạy lại Stage 1.
2. **Có bài trong `posts_unmapped.csv`:**
   - Nếu do tên `target_entity` viết khác `links.xlsx` → thêm cặp `(alias, kol_name)` vào `configs/kol_aliases.csv`.
   - Nếu do link bị redirect không khớp URL hoặc bài thử nghiệm đặc thù → thêm `(post_id, event_id)` vào `configs/post_event_overrides.csv`.
3. **Chạy lại lệnh kiểm tra:**
   ```bash
   python3 src/stage_01_clean_and_merge.py --strict
   ```

---

## 6. Checklist Nghiệm thu (Definition of Done)

- [ ] Lệnh `python3 src/stage_01_clean_and_merge.py` chạy hoàn tất với `exit code 0` và không phát sinh cảnh báo nghiêm trọng.
- [ ] File `outputs/tables/stage_01_qa_issues.csv` có `0` lỗi mức `ERROR`.
- [ ] `posts_clean.csv` không có dòng trùng `post_id`; toàn bộ bài `reel` giữ đúng `has_reaction_breakdown == 0` và `NaN` ở các cột `react_*`.
- [ ] `comments_clean.csv` không có dòng trùng `comment_id`; `is_valid_for_nlp` lọc chính xác spam seeding, tag-only, dấu chấm và trùng lặp gần đúng.
- [ ] Toàn bộ 6 file trong `data/processed/` và 5 file trong `outputs/tables/` được sinh ra đúng tên cột theo Data Contract trong [`docs/MASTER_PLAN.md`](MASTER_PLAN.md).
- [ ] Khi chốt dữ liệu toàn nhóm (Ngày 3): tỷ lệ bài ghép được `event_id` đạt **$\ge 98\%$** và tất cả sự kiện hợp lệ đạt `ready_for_modeling == 1`.
