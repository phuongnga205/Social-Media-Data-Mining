# Hệ thống Giám sát Khủng hoảng Truyền thông KOL (IE403)

Đồ án môn **Khai thác dữ liệu truyền thông xã hội (IE403)** — Nhóm 5 thành viên (**M1 – M5**).

**Hệ thống này làm gì?**
Đưa dữ liệu bài đăng và bình luận Facebook của **36 sự kiện KOL** thuộc 6 lĩnh vực (*F&B, Gia đình & Mẹ và Bé, Beauty & Skincare, Giáo dục & Hướng nghiệp, Giải trí & Showbiz, Thể thao & Esports*) vào pipeline gồm **5 bước (Stage 1 → 5)** → hệ thống tự động lọc rác, phân tích tương tác + thời gian + cảm xúc bình luận (có bắt mỉa mai) + gom chủ đề bị chỉ trích → xuất **Điểm Khủng hoảng (`Score_Crisis` từ 0 đến 1)** kèm **Biểu đồ & Tóm tắt sự vụ** để đưa vào Báo cáo cuối kỳ và Slide thuyết trình.

---

## 1. Mới mở repo lần đầu? Đọc đúng 3 file này

1. [`docs/MASTER_PLAN.md`](docs/MASTER_PLAN.md) — **Đọc đầu tiên:** Kế hoạch tổng thể 5 bước (mỗi người 1 Stage), file đầu vào/đầu ra và lịch chia việc 14 ngày.
2. [`docs/STAGE_01_DATA_PREP.md`](docs/STAGE_01_DATA_PREP.md) — Hướng dẫn chạy **Stage 1** (dọn sạch dữ liệu & ghép nhãn sự kiện).
3. [`docs/00_PIPELINE_AUDIT.md`](docs/00_PIPELINE_AUDIT.md) — Tóm tắt ngắn gọn lý do điều chỉnh so với đề cương cũ `Chủ đề.pdf` và danh sách lỗi cần sửa trong `links.xlsx`.

---

## 2. Cây thư mục dự án

```text
Social-Media-Data-Mining/
├── README.md                              # Bạn đang đọc file này
├── requirements.txt                       # Danh sách thư viện Python cần cài
├── .gitignore                             # Tự chặn dữ liệu nặng & dữ liệu thô khỏi GitHub
├── configs/                               # Bảng sửa tên KOL viết tắt / ghép sự kiện thủ công
├── data/
│   ├── raw/                               # [Không đẩy Git] Bỏ output_posts.csv, output_comments.csv, links.xlsx vào đây
│   ├── processed/                         # [Không đẩy Git] Dữ liệu sạch do Stage 1-4 sinh ra
│   └── labeled/                           # File ~450 bình luận gán nhãn tay (gold_comments.csv)
├── docs/                                  # Tài liệu kế hoạch & hướng dẫn từng Stage
├── outputs/
│   ├── figures/                           # Biểu đồ đẹp (PNG) đưa vào báo cáo & slide
│   └── tables/                            # Bảng số liệu kết quả & báo cáo kiểm tra lỗi
├── reports/                               # Báo cáo cuối kỳ & Slide thuyết trình
└── src/
    ├── common/                            # Hàm dùng chung (đường dẫn, làm sạch chữ tiếng Việt)
    └── stage_01_clean_and_merge.py        # Code Stage 1 (đã hoàn thiện, chạy được ngay)
```

> **Lưu ý quan trọng:** Tuyệt đối **không đẩy dữ liệu thô** (`data/raw/`, `data/processed/`) lên GitHub (file `.gitignore` đã tự chặn sẵn). Dữ liệu thô gửi qua Google Drive chung của nhóm.

---

## 3. Cài đặt môi trường & Chạy thử Stage 1 (3 phút)

### Bước 1: Tải repo & cài thư viện (yêu cầu Python 3.10+)
```bash
git clone https://github.com/phuongnga205/Social-Media-Data-Mining.git
cd Social-Media-Data-Mining

python3 -m venv .venv
# macOS / Linux:
source .venv/bin/activate
# Windows (PowerShell):
# .\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```
*(Nếu chỉ chạy nhanh Stage 1 và Stage 2 trên máy không có GPU, chỉ cần: `pip install pandas numpy openpyxl scipy scikit-learn matplotlib seaborn`.)*

### Bước 2: Bỏ dữ liệu vào `data/raw/` và chạy Stage 1
Copy `links.xlsx`, `output_posts.csv`, `output_comments.csv` vào `data/raw/`, sau đó chạy:
```bash
python3 src/stage_01_clean_and_merge.py
```
Kết quả sạch sẽ xuất ra `data/processed/` và bảng báo cáo lỗi nằm trong `outputs/tables/stage_01_data_quality_summary.csv`.

---

## 4. Cách 5 người dùng Git để không đè code của nhau

Mỗi người làm trên **1 nhánh (branch) riêng** đúng theo Stage mình phụ trách, **không push thẳng lên `main`**:

| Thành viên | Phụ trách | Tên nhánh Git |
| :---: | :--- | :--- |
| **M1** | Stage 1 — Dọn sạch & ghép dữ liệu | `stage-01-m1` |
| **M2** | Stage 2 — Đếm tương tác & thời gian | `stage-02-m2` |
| **M3** | Stage 3 — Đọc cảm xúc & mỉa mai | `stage-03-m3` |
| **M4** | Stage 4 — Gom chủ đề & chấm điểm | `stage-04-m4` |
| **M5** | Stage 5 — Biểu đồ, tóm tắt, báo cáo & slide | `stage-05-m5` |

### 4 lệnh Git dùng hằng ngày
```bash
# 1. Lấy code mới nhất từ nhánh chính
git checkout main && git pull origin main

# 2. Tạo nhánh riêng (lần đầu) hoặc chuyển sang nhánh của mình
git checkout -b stage-02-m2

# 3. Lưu thay đổi sau khi code xong
git add src/ docs/ outputs/
git commit -m "Hoan thanh Stage 2"

# 4. Đẩy lên GitHub rồi bấm tạo Pull Request để M1 gộp vào main
git push -u origin stage-02-m2
```
