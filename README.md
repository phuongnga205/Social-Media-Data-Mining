# Celebrity Crisis Monitoring System — Social Media Data Mining (IE403)

Hệ thống tự động giám sát và định lượng rủi ro khủng hoảng truyền thông của KOL trên nền tảng Facebook (thị trường Việt Nam), kết hợp khai phá tương tác & động lực học thời gian bình luận, phân tích sắc thái + nhận diện mỉa mai tiếng Việt, mô hình hóa chủ đề khủng hoảng (BERTopic) và hồi quy định lượng chỉ số rủi ro `Score_Crisis ∈ [0, 1]`.

- **Môn học:** IE403 — Khai thác dữ liệu truyền thông xã hội
- **Quy mô tập dữ liệu:** 36 sự kiện Ground Truth / 36 KOL thuộc 6 lĩnh vực (*F&B*, *Gia đình & Mẹ và Bé*, *Beauty & Skincare*, *Giáo dục & Hướng nghiệp*, *Giải trí & Showbiz*, *Thể thao & Esports*), cân bằng giữa sự kiện **Drama** và **Positive** trong cửa sổ 60 ngày ($T-30$ đến $T+30$).
- **Nhóm thực hiện:** 5 thành viên (**M1 – M5**) | **Lộ trình:** 14 ngày (01/12 – 14/12).

---

## 1. Tài liệu dự án (Đọc theo thứ tự)

| Tài liệu | Nội dung |
| :--- | :--- |
| [`docs/00_PIPELINE_AUDIT.md`](docs/00_PIPELINE_AUDIT.md) | Kiểm toán kỹ thuật đề cương ban đầu so với dữ liệu cào thực tế và cơ sở chọn phương pháp. |
| [`docs/MASTER_PLAN.md`](docs/MASTER_PLAN.md) | **Kế hoạch tổng thể đã chốt:** kiến trúc 6 Stage, Data Contract từng cột, lịch phân công song song 5 người / 14 ngày và Definition of Done. |
| [`docs/STAGE_01_DATA_PREP.md`](docs/STAGE_01_DATA_PREP.md) | Hướng dẫn chạy, schema đầu vào/đầu ra và tiêu chí nghiệm thu **Stage 1**. |

---

## 2. Cấu trúc thư mục Repository

```text
Social-Media-Data-Mining/
├── README.md                                  # Tổng quan dự án, cài đặt môi trường & quy ước Git
├── requirements.txt                           # Danh sách thư viện Python cho toàn bộ pipeline
├── .gitignore                                 # Chặn data/raw, data/processed, checkpoint mô hình, cache
├── configs/
│   ├── kol_aliases.csv                        # Ánh xạ tên gọi tắt / biến thể tên KOL
│   ├── event_overrides.csv                    # Ghi đè metadata sự kiện (lĩnh vực, anchor_date...)
│   └── post_event_overrides.csv               # Ghép thủ công post_id -> event_id (nếu cần)
├── data/
│   ├── raw/                                   # [Git-ignored] output_posts.csv, output_comments.csv, links.xlsx
│   ├── processed/                             # [Git-ignored] Dữ liệu sạch & ma trận đặc trưng các Stage
│   └── labeled/                               # Tập chuẩn vàng gold_comments.csv (500-600 câu, lưu Git)
├── docs/
│   ├── 00_PIPELINE_AUDIT.md                   # Rà soát & phản biện đề cương cũ vs. dữ liệu thực tế
│   ├── MASTER_PLAN.md                         # Kế hoạch tổng thể, Data Contract & phân công 5 người
│   ├── STAGE_01_DATA_PREP.md                  # Hướng dẫn triển khai Stage 1
│   └── references/                            # Tài liệu gốc (Chu_de.pdf, Task_Tim_links.pdf)
├── models/                                    # [Git-ignored] Checkpoint mô hình cục bộ
├── notebooks/                                 # Notebook thử nghiệm / Colab inference
├── outputs/
│   ├── figures/                               # Biểu đồ 300 DPI đưa vào báo cáo & slide
│   └── tables/                                # Bảng thống kê QA, kết quả CV, Ablation, Score_Crisis
├── reports/                                   # Báo cáo cuối kỳ & Slide thuyết trình
└── src/
    ├── common/
    │   ├── paths.py                           # Đường dẫn & hằng số dùng chung toàn dự án
    │   └── text_vi.py                         # Chuẩn hóa văn bản tiếng Việt (teencode, Unicode, emoji)
    └── stage_01_clean_and_merge.py            # [Hoàn thiện] Stage 1: Làm sạch, khử trùng lặp, ghép sự kiện & QA
```

> **Lưu ý bảo mật dữ liệu:** `data/raw/` và `data/processed/` chứa thông tin bình luận & URL tài khoản Facebook nên đã được loại trừ trong `.gitignore`. Toàn nhóm đồng bộ dữ liệu thô qua Google Drive nội bộ, **tuyệt đối không dùng `git add -f` với dữ liệu thô**.

---

## 3. Hướng dẫn cài đặt môi trường (Python 3.10+)

### Bước 1: Clone repository & tạo môi trường ảo
```bash
git clone https://github.com/phuongnga205/Social-Media-Data-Mining.git
cd Social-Media-Data-Mining

python3.10 -m venv .venv
# macOS / Linux:
source .venv/bin/activate
# Windows (PowerShell):
# .\.venv\Scripts\Activate.ps1
```

### Bước 2: Cài đặt thư viện
```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

> *Mẹo cho máy không có GPU:* Nếu máy cá nhân chỉ chạy Stage 1, 2, 5, 6 (không chạy Transformer/BERTopic cục bộ), có thể cài nhanh nhóm cốt lõi trước:
> ```bash
> pip install pandas numpy openpyxl scipy scikit-learn matplotlib seaborn pyyaml tqdm pytest
> ```
> Riêng Stage 3 (ViSoBERT/PhoBERT) và Stage 4 (BERTopic) hỗ trợ chạy trực tiếp trên Google Colab T4 miễn phí rồi kéo file CSV kết quả về `data/processed/`.

---

## 4. Chạy nhanh Stage 1

1. Đặt các file dữ liệu đầu vào vào `data/raw/`:
   - `data/raw/links.xlsx` (hoặc `data/raw/links (1).xlsx`)
   - `data/raw/output_posts.csv`
   - `data/raw/output_comments.csv`
2. Thực thi Stage 1:
   ```bash
   python3 src/stage_01_clean_and_merge.py
   ```
3. Kiểm tra kết quả:
   - Dữ liệu sạch: `data/processed/events_master.csv`, `posts_clean.csv`, `comments_clean.csv`
   - Báo cáo chất lượng dữ liệu: `outputs/tables/stage_01_data_quality_summary.csv`, `stage_01_event_coverage.csv`, `stage_01_qa_issues.csv`

Xem chi tiết hướng dẫn và các tham số nâng cao tại [`docs/STAGE_01_DATA_PREP.md`](docs/STAGE_01_DATA_PREP.md).

---

## 5. Quy ước Git cho 5 thành viên (Tránh Merge Conflict)

### Quy tắc đặt tên nhánh (Branch Naming Convention)
Sử dụng định dạng `<type>/<scope>-<member>`, **không commit trực tiếp lên `main`**:

| Thành viên | Vai trò | Nhánh phát triển chính |
| :---: | :--- | :--- |
| **M1** | Tech Lead & Data Prep (Stage 1) | `feat/stage-01-data-prep-m1` |
| **M2** | Social & Temporal Features (Stage 2) | `feat/stage-02-social-temporal-m2` |
| **M3** | NLP Sentiment & Sarcasm (Stage 3) | `feat/stage-03-sentiment-nlp-m3` |
| **M4** | BERTopic & Crisis Scoring (Stage 4–5) | `feat/stage-04-topic-m4`, `feat/stage-05-modeling-m4` |
| **M5** | Visualization, LLM Brief & Report (Stage 6) | `feat/stage-06-viz-report-m5` |

Các nhánh phụ trợ hợp lệ: `fix/<mo-ta>-<mX>`, `docs/<mo-ta>-<mX>`, `chore/<mo-ta>-<mX>`.

### Quy trình làm việc hằng ngày
```bash
# 1. Đồng bộ nhánh main mới nhất trước khi bắt đầu ngày làm việc
git checkout main
git pull origin main

# 2. Tạo hoặc chuyển sang nhánh tính năng của mình và rebase/merge từ main
git checkout -b feat/stage-02-social-temporal-m2   # lần đầu
# hoặc: git checkout feat/stage-02-social-temporal-m2 && git merge main

# 3. Commit theo chuẩn Conventional Commits (nhỏ, rõ ràng)
git add src/stage_02_social_temporal_features.py docs/STAGE_02_SOCIAL_TEMPORAL.md
git commit -m "feat(stage-02): add comment burstiness and thread controversy features"

# 4. Đẩy nhánh lên GitHub và tạo Pull Request -> gán M1 review & merge
git push -u origin feat/stage-02-social-temporal-m2
```

### Quy tắc chống xung đột (Zero-Conflict Rules)
- **Mỗi Stage là 1 file script riêng** (`src/stage_01_*.py` đến `src/stage_06_*.py`) và **1 file tài liệu riêng** (`docs/STAGE_01_*.md` đến `docs/STAGE_06_*.md`) — thành viên chỉ sửa file thuộc Stage mình phụ trách.
- Mọi thay đổi trên `src/common/` hoặc `configs/` phải thông báo nhóm và merge PR nhanh về `main` trước khi người khác kéo về.
- Không commit file notebook chưa xóa output rác lớn; ưu tiên code chính thức dạng script `.py` chạy được từ terminal.
