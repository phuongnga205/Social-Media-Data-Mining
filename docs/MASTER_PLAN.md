# KẾ HOẠCH TỔNG THỂ (MASTER PLAN) — ĐỒ ÁN IE403

> **Mục tiêu 1 câu:** Đưa dữ liệu bài đăng + bình luận Facebook của **36 sự kiện KOL** (18 Drama + 18 Tích cực) vào hệ thống → máy tự động chấm **Điểm Khủng hoảng (`Score_Crisis` từ 0 đến 1)**, chỉ ra **người ta đang chửi chuyện gì**, và xuất sẵn **Biểu đồ + Bảng số liệu** để lắp vào Báo cáo & Slide.
>
> **Nhân sự:** 5 người (**M1 – M5**), **mỗi người cầm 1 Stage** để chạy song song.
> **Thời gian:** **14 ngày (01/12 – 14/12)**, chốt nộp trước **15/12**.

---

## 1. Toàn bộ đồ án gồm 5 bước (5 Stages) — Ai làm gì?

```mermaid
flowchart LR
    RAW["Dữ liệu thô<br/>output_posts.csv<br/>output_comments.csv<br/>links.xlsx"]
    --> S1["Stage 1 (M1)<br/>Dọn sạch & Ghép nhãn"]
    --> S2["Stage 2 (M2)<br/>Đếm Tương tác & Thời gian"]
    S1 --> S3["Stage 3 (M3)<br/>Đọc Cảm xúc & Mỉa mai"]
    S2 --> S4["Stage 4 (M4)<br/>Gom Chủ đề & Chấm điểm"]
    S3 --> S4
    S4 --> S5["Stage 5 (M5)<br/>Vẽ Biểu đồ, Báo cáo & Slide"]
```

| Stage | Người cầm chính | Làm việc gì? (Nói dễ hiểu) | File code |
| :---: | :---: | :--- | :--- |
| **Stage 1** | **M1** | **Dọn rác & Ghép nhãn:** Đọc 3 file thô, xóa bình luận trùng/spam bán hàng/tag tên, làm sạch chữ tiếng Việt, nối từng bài & bình luận về đúng `event_id` (Drama hay Positive, thuộc lĩnh vực nào). | `src/stage_01_clean_and_merge.py` |
| **Stage 2** | **M2** | **Tính chỉ số Mạng xã hội & Thời gian:** Đếm tỷ lệ thả `Phẫn nộ` / `Haha` / `Tim`, tỷ lệ bình luận tranh cãi (`reply` qua lại), số người tham gia, và tốc độ bình luận dồn dập theo thời gian (`comment_time`). | `src/stage_02_social_temporal_features.py` |
| **Stage 3** | **M3** | **Đọc Cảm xúc & Bắt Mỉa mai:** Gán tay ~450 bình luận mẫu làm đáp án kiểm tra; chạy mô hình đọc toàn bộ bình luận xem câu nào **Tiêu cực / Trung tính / Tích cực** và bắt các câu **khen đểu (mỉa mai)**. | `src/stage_03_sentiment_sarcasm.py` |
| **Stage 4** | **M4** | **Gom Chủ đề Drama & Chấm điểm Khủng hoảng:** Gom các bình luận tiêu cực thành nhóm chủ đề (vd: *lừa đảo, chất lượng kém, thái độ...*); sau đó gộp hết các con số của Stage 2 + 3 + 4 để máy học chấm điểm **`Score_Crisis` (0 → 1)** và đo độ chính xác. | `src/stage_04_topic_and_scoring.py` |
| **Stage 5** | **M5** | **Vẽ Biểu đồ, Tóm tắt Sự vụ, Báo cáo & Slide:** Lấy bảng điểm & kết quả từ Stage 1–4 để tự động vẽ biểu đồ đẹp, viết đoạn tóm tắt ngắn cho từng sự kiện Drama, rồi ghép thành Báo cáo cuối kỳ & Slide thuyết trình. | `src/stage_05_viz_and_report.py` |

> **Tại sao chia 5 Stage như vậy?** Ngay khi M1 chạy xong Stage 1 (Ngày 2), **M2 và M3 làm song song cùng lúc không phải chờ nhau**, M4 dựng sẵn code Stage 4, M5 dựng sẵn khung báo cáo & mẫu biểu đồ.

---

## 2. Quy ước Đầu vào — Đầu ra giữa các Stage (Đọc để nối code không bị lệch)

> **3 quy tắc chung ai cũng phải nhớ:**
> 1. Các cột mã số (`post_id`, `comment_id`, `author_id`, `commenter_id`) **luôn đọc dạng chữ (`dtype=str`)** trong pandas.
> 2. Dữ liệu đầu vào đặt ở `data/raw/`; dữ liệu xử lý xong lưu ở `data/processed/`; bảng kết quả lưu ở `outputs/tables/`; hình vẽ lưu ở `outputs/figures/`.
> 3. Không tự đổi tên file hoặc tên cột khóa (`event_id`, `post_id`, `comment_id`) dưới đây.

### Stage 1 — Dọn dẹp & Ghép nhãn (`src/stage_01_clean_and_merge.py`)
- **Đầu vào (Input):**
  - `data/raw/output_posts.csv` (23 cột bài đăng cào từ Facebook)
  - `data/raw/output_comments.csv` (19 cột bình luận cào từ Facebook)
  - `data/raw/links.xlsx` (file Excel danh sách 36 sự kiện + link các thành viên tìm)
- **Đầu ra (Output):**
  - `data/processed/events_master.csv` — Bảng 36 sự kiện chuẩn (`event_id`, `kol_name`, `domain`, `event_type`, `is_crisis`, `anchor_date`, `window_start`, `window_end`).
  - `data/processed/posts_clean.csv` — Bảng bài đăng sạch: giữ đủ 23 cột gốc + thêm cột thời gian chuẩn (`published_date`), tỷ lệ cảm xúc (`post_angry_ratio`, `post_haha_ratio`, `post_love_ratio`, riêng bài `reel` để trống kèm cờ `has_reaction_breakdown = 0`), chữ sạch (`post_text_clean`), và nhãn sự kiện (`event_id`, `domain`, `is_crisis`).
  - `data/processed/comments_clean.csv` — Bảng bình luận sạch: giữ đủ 19 cột gốc + thêm chữ sạch (`comment_text_clean` giữ emoji, `comment_text_plain` đổi emoji thành chữ), tỷ lệ cảm xúc bình luận (`cmt_haha_ratio`, `cmt_angry_ratio`), độ trễ giờ bình luận (`hours_since_post`), cờ lọc rác (`is_spam_seeding`, `is_tag_only`, `is_near_dup`, **`is_valid_for_nlp`**, **`is_valid_for_temporal`**) và nhãn sự kiện (`event_id`, `domain`, `is_crisis`).
  - `outputs/tables/stage_01_*.csv` — Các bảng thống kê kiểm tra lỗi dữ liệu (thiếu sự kiện nào, bài nào chưa ghép được, có bao nhiêu spam).

### Stage 2 — Tính chỉ số Mạng xã hội & Thời gian (`src/stage_02_social_temporal_features.py`)
- **Đầu vào (Input):** `data/processed/posts_clean.csv`, `data/processed/comments_clean.csv` (lọc `is_valid_for_temporal == 1`).
- **Đầu ra (Output):**
  - `data/processed/features_social_event.csv` (mỗi dòng = **1 sự kiện**, khóa `event_id`) và `data/processed/features_social_post.csv` (mỗi dòng = **1 bài đăng**, khóa `post_id`), gồm các cột chính:
    - **Nhóm cảm xúc Reaction:** `ev_post_angry_ratio` (tỷ lệ Phẫn nộ ở bài), `ev_post_haha_ratio` (tỷ lệ Haha ở bài), `ev_cmt_angry_ratio` & `ev_cmt_haha_ratio` & `ev_cmt_love_ratio` (tỷ lệ Phẫn nộ / Haha / Tim tổng hợp từ bình luận — dùng rất tốt cho bài Reel).
    - **Nhóm tranh luận:** `ev_comment_to_react_ratio` (tỷ lệ người nhảy vào bình luận so với bấm nút), `ev_reply_ratio` (tỷ lệ bình luận trả lời qua lại), `ev_debate_ratio` (tỷ lệ luồng cãi nhau nhiều reply), `ev_unique_user_ratio` (tỷ lệ người bình luận không lặp lại), `ev_toxic_rate` (tỷ lệ bình luận có từ ngữ nặng nề/chửi bậy).
    - **Nhóm thời gian:** `ev_cmt_first_24h_share` (phần trăm bình luận đổ vào 24h đầu), `ev_peak_hour_ratio` (giờ cao điểm gấp mấy lần giờ trung bình), `ev_active_days` (số ngày còn người vào bàn tán), `ev_window_7d_share` (tỷ lệ bình luận dồn quanh mốc `anchor_date`).
  - `outputs/tables/stage_02_drama_vs_positive.csv` — Bảng so sánh giá trị trung bình của các chỉ số trên giữa nhóm **Drama** và **Positive**.

### Stage 3 — Đọc Cảm xúc & Nhận diện Mỉa mai (`src/stage_03_sentiment_sarcasm.py`)
- **Đầu vào (Input):**
  - `data/processed/comments_clean.csv` (lọc `is_valid_for_nlp == 1`)
  - `data/labeled/gold_comments.csv` (~450 bình luận do nhóm gán tay nhãn `NEG` / `NEU` / `POS` và cờ mỉa mai `0`/`1`)
- **Đầu ra (Output):**
  - `data/processed/comments_sentiment.csv` — Từng bình luận sau khi chấm cảm xúc (`comment_id`, `post_id`, `event_id`, `raw_label`, `is_sarcasm`, `final_label`, `neg_prob`).
  - `data/processed/features_sentiment_event.csv` (khóa `event_id`) và `features_sentiment_post.csv` (khóa `post_id`), gồm các cột chính:
    - `neg_ratio` (% bình luận tiêu cực), `pos_ratio` (% tích cực), `neu_ratio` (% trung tính)
    - `weighted_neg_ratio` (% tiêu cực có tính thêm trọng số bình luận nhiều like)
    - `sarcasm_ratio` (% bình luận mỉa mai)
    - `reply_neg_ratio` (% tiêu cực riêng trong các bình luận cãi nhau qua lại)
    - `S_neg` (điểm tiêu cực tổng hợp từ `0` đến `1`).
  - `outputs/tables/stage_03_nlp_results.csv` — Bảng so sánh độ chính xác (Accuracy, F1) giữa mô hình đơn giản (`TF-IDF + SVM`) và mô hình ngôn ngữ tiếng Việt (`PhoBERT/ViSoBERT`) trên tập 450 câu gán tay + chỉ số đồng thuận Fleiss' Kappa.

### Stage 4 — Gom Chủ đề Drama & Chấm điểm Khủng hoảng (`src/stage_04_topic_and_scoring.py`)
- **Đầu vào (Input):**
  - `data/processed/comments_sentiment.csv` (lấy các bình luận tiêu cực)
  - `data/processed/features_social_event.csv` + `features_sentiment_event.csv` (và bản `*_post.csv`)
- **Đầu ra (Output):**
  - `outputs/tables/stage_04_crisis_topics.csv` — Danh sách 6–10 chủ đề tiêu cực hay gặp nhất (mỗi dòng gồm: tên chủ đề tiếng Việt, từ khóa tiêu biểu, số bình luận, 2 câu bình luận ví dụ).
  - `data/processed/features_topic_event.csv` (khóa `event_id`) — Gồm `dominant_topic` (chủ đề bị nói nhiều nhất), `S_topic` (mức độ tập trung vào chủ đề khủng hoảng, từ `0` đến `1`).
  - `outputs/tables/stage_04_event_crisis_scores.csv` — **Bảng kết quả quan trọng nhất của đồ án:** 36 sự kiện kèm `score_crisis` (từ `0.00` đến `1.00`), dự đoán `Drama/Positive`, mức cảnh báo (`Thấp / Trung bình / Cao / Nghiêm trọng`) và 2 lý do chính khiến điểm cao/thấp.
  - `outputs/tables/stage_04_model_eval.csv` — Độ chính xác (Precision, Recall, F1, AUC) khi thử lần lượt: *chỉ dùng Tương tác* → *chỉ dùng Cảm xúc* → *gộp đầy đủ cả 3 nhóm* (chứng minh gộp đủ tốt hơn làm riêng lẻ), cùng bảng trọng số mô hình Logistic Regression.

### Stage 5 — Vẽ Biểu đồ, Tóm tắt Sự vụ, Báo cáo & Slide (`src/stage_05_viz_and_report.py`)
- **Đầu vào (Input):** Các file bảng kết quả từ Stage 1 → Stage 4 trong `outputs/tables/` và `data/processed/`.
- **Đầu ra (Output):**
  - `outputs/figures/` — Trọn bộ **6–8 biểu đồ rõ nét** (tổng quan dữ liệu, so sánh Drama vs Positive, so sánh mô hình NLP, các chủ đề Drama, so sánh điểm mô hình, ma trận nhầm lẫn Confusion Matrix, dòng thời gian 2–3 sự kiện tiêu biểu).
  - `outputs/tables/stage_05_crisis_summaries.md` — Đoạn tóm tắt ngắn gọn (3–5 dòng) cho từng sự kiện bị cảnh báo rủi ro cao (tự động tạo bằng template hoặc gọi LLM nếu có API key).
  - `reports/Bao_Cao_Cuoi_Ky_IE403.pdf` (hoặc `.docx`) và `reports/Slide_Thuyet_Trinh_IE403.pptx`.

---

## 3. Lịch làm việc 14 ngày chia cho 5 người (01/12 – 14/12)

> **Lưu ý chung:** Ngày 1–2 cả nhóm cùng dồn sức **chốt đủ 36 sự kiện & cào xong dữ liệu** để từ Ngày 3 ai chạy Stage người nấy cho nhanh!

### Ngày 1–2 (01/12 – 02/12): Chốt 36 sự kiện, cào dữ liệu & chạy Stage 1
| Người | Việc cần làm | Đầu vào | Đầu ra | Xong khi nào? |
| :---: | :--- | :--- | :--- | :--- |
| **M1** | Đẩy repo lên GitHub; nhắc nhóm điền nốt 3 sự kiện trống (`EV_22`, `EV_24`, `EV_25`) & sửa 2 link trùng trong `links.xlsx`; hướng dẫn nhóm chạy thử Stage 1. | `links.xlsx`, CSV mẫu | Repo GitHub sẵn sàng, bản `links.xlsx` đủ 36 sự kiện | 36 sự kiện đủ thông tin; chạy `stage_01_clean_and_merge.py` không lỗi. |
| **M2** | Cào bài đăng & bình luận cho **2 lĩnh vực** được phân công (12 sự kiện). | `links.xlsx` | `batch_m2_posts.csv`, `batch_m2_comments.csv` (gửi lên Drive nhóm) | Đủ tối thiểu 5 bài/sự kiện, đúng 23 cột bài và 19 cột bình luận. |
| **M3** | Cào bài đăng & bình luận cho **2 lĩnh vực** được phân công (12 sự kiện); soạn bảng hướng dẫn ngắn (1 trang) cách gán nhãn Tích cực / Trung tính / Tiêu cực / Mỉa mai. | `links.xlsx` | `batch_m3_*.csv`, file hướng dẫn gán nhãn 1 trang | Đủ dữ liệu cào cho 12 sự kiện; cả nhóm đọc hiểu cách gán nhãn trong 2 phút. |
| **M4** | Cào bài đăng & bình luận cho **2 lĩnh vực** còn lại (12 sự kiện); mở thử Google Colab chạy test thư viện `bertopic` xem có bị lỗi cài đặt không. | `links.xlsx` | `batch_m4_*.csv` | Đủ dữ liệu cào cho 12 sự kiện; xác nhận Colab chạy được. |
| **M5** | Kiểm tra lại link trùng / link lỗi trong `links.xlsx`; lập dàn ý mục lục Báo cáo cuối kỳ (5 chương gọn gàng) và chuẩn bị mẫu Slide thuyết trình. | `MASTER_PLAN.md` | Dàn ý báo cáo (`reports/OUTLINE.md`), template Slide | Có sẵn sườn báo cáo & mẫu slide để sau này chỉ việc điền số và dán hình. |

---

### Ngày 3–5 (03/12 – 05/12): Chốt dữ liệu sạch (Stage 1) → Chạy Stage 2 & Gán nhãn mẫu Stage 3
| Người | Việc cần làm | Đầu vào | Đầu ra | Xong khi nào? |
| :---: | :--- | :--- | :--- | :--- |
| **M1** | Gom hết các file CSV cào của M2/M3/M4 vào `data/raw/`, chạy `stage_01_clean_and_merge.py`, xử lý hết các bài bị `UNMAPPED`, rồi gửi thư mục `data/processed/` sạch cho cả nhóm. | Toàn bộ `batch_*.csv`, `links.xlsx` | `posts_clean.csv`, `comments_clean.csv` (đủ 36 sự kiện) | Đủ bài của 36 sự kiện, `posts_unmapped.csv` trống (0 bài lạc). |
| **M2** | Code và chạy xong **Stage 2** (`stage_02_social_temporal_features.py`) để tính các cột tương tác, reaction, tranh luận và tốc độ bình luận. | `posts_clean.csv`, `comments_clean.csv` | `features_social_event.csv`, `features_social_post.csv`, `stage_02_drama_vs_positive.csv` | File ra đủ 36 sự kiện, không bị lỗi chia cho 0 hay lỗi NaN hàng loạt; thấy rõ Drama khác Positive ở cột nào. |
| **M3** | Rút ngẫu nhiên ~450 bình luận từ `comments_clean.csv` chia cho 3 người (**M3 + M2 + M5**, trong đó 150 câu cả 3 cùng gán để tính độ đồng thuận Fleiss' Kappa); bắt đầu viết code Stage 3. | `comments_clean.csv` | `data/labeled/gold_comments.csv` (đã gán xong 450 câu) | Hoàn thành file nhãn mẫu, đẩy lên GitHub; tính xong Fleiss' Kappa. |
| **M4** | Dựng sẵn code **Stage 4** (`stage_04_topic_and_scoring.py`) chạy thử trên dữ liệu sạch Stage 1 + dữ liệu Stage 2 để đảm bảo chạy trơn tru, chờ file Stage 3 là lắp vào ngay. | `comments_clean.csv`, `features_social_event.csv` | Bản nháp `stage_04_topic_and_scoring.py` | Script chạy thử không lỗi từ đầu đến cuối. |
| **M5** | Phụ gán nhãn 150 câu mẫu cùng M3; vẽ trước 2 biểu đồ đầu tiên từ dữ liệu Stage 1 & Stage 2 (biểu đồ tổng quan 36 sự kiện + biểu đồ so sánh cảm xúc/tương tác Drama vs Positive). | Output Stage 1 & 2 | `outputs/figures/fig_01_*.png`, `fig_02_*.png` | 2 biểu đồ rõ chữ tiếng Việt, nhìn phát hiểu ngay. |

---

### Ngày 6–8 (06/12 – 08/12): Chạy xong Stage 3 (Cảm xúc & Mỉa mai) & Stage 4 (Chủ đề + Chấm điểm)
| Người | Việc cần làm | Đầu vào | Đầu ra | Xong khi nào? |
| :---: | :--- | :--- | :--- | :--- |
| **M1** | Review code của M2, M3, M4 trên GitHub; ghép thử chạy nối tiếp Stage 1 → 2 → 3 xem tên cột có khớp nhau 100% không. | Pull Request từ M2, M3 | Nhánh `main` đã tích hợp xong Stage 1–3 | Chạy liên hoàn Stage 1 → 2 → 3 không báo lỗi thiếu cột. |
| **M2** | Kiểm tra lại số liệu Stage 2, viết phần **Chương Dữ liệu & Khai phá Tương tác/Thời gian** cho Báo cáo cuối kỳ. | `stage_02_drama_vs_positive.csv` | Bản nháp phần Dữ liệu & Stage 2 trong báo cáo | Số liệu viết trong báo cáo khớp đúng với file CSV. |
| **M3** | Chạy mô hình đọc cảm xúc (trên Colab GPU cho nhanh) trên toàn bộ bình luận sạch + chạy phần bắt mỉa mai; chấm điểm độ chính xác trên 450 câu mẫu; gửi file kết quả lên Drive cho M4. | `comments_clean.csv`, `gold_comments.csv` | `comments_sentiment.csv`, `features_sentiment_event.csv`, `stage_03_nlp_results.csv` | Có bảng so sánh độ chính xác giữa mô hình đơn giản và mô hình tiếng Việt; đủ 36 sự kiện. |
| **M4** | Lắp output của M2 và M3 vào chạy chính thức **Stage 4**: gom chủ đề tiêu cực + huấn luyện mô hình chấm điểm **`Score_Crisis`** cho 36 sự kiện + chạy bảng so sánh trước/sau khi gộp đặc trưng. | Output Stage 2 & Stage 3 | `stage_04_crisis_topics.csv`, `stage_04_event_crisis_scores.csv`, `stage_04_model_eval.csv` | Có đủ bảng điểm 36 sự kiện, bảng chủ đề tiếng Việt rõ nghĩa, độ chính xác mô hình đầy đủ không bị rò rỉ dữ liệu. |
| **M5** | Bắt đầu viết **Stage 5** (`stage_05_viz_and_report.py`) để tự động vẽ biểu đồ kết quả NLP (Stage 3) và biểu đồ Chủ đề Drama (Stage 4). | Output Stage 3 & Stage 4 | `fig_03_nlp_compare.png`, `fig_04_crisis_topics.png` | Xuất hình nét 300 DPI, đặt đúng tên trong `outputs/figures/`. |

---

### Ngày 9–11 (09/12 – 11/12): Hoàn thiện biểu đồ, Tóm tắt sự vụ & Bắt đầu viết Báo cáo
| Người | Việc cần làm | Đầu vào | Đầu ra | Xong khi nào? |
| :---: | :--- | :--- | :--- | :--- |
| **M1** | Kiểm tra chạy trọn gói toàn bộ pipeline từ Stage 1 đến Stage 5 trên máy sạch; rà soát repo không để sót file rác hoặc file dữ liệu nhạy cảm. | Toàn bộ `src/stage_01..05*.py` | Repo chạy trơn tru từ đầu đến cuối | Chạy lần lượt 5 lệnh ra đúng toàn bộ bảng & hình. |
| **M2** | Chọn 2–3 sự kiện điển hình (vd: 1 Drama lớn như Mẹ bé bắp/Ngân Collagen + 1 Tích cực như Khoai Lang Thang/Sơn Tùng) để phân tích chi tiết ví dụ minh họa đưa vào báo cáo. | `stage_04_event_crisis_scores.csv`, `comments_sentiment.csv` | Phần phân tích Case Study trong báo cáo | Có đủ con số, mốc thời gian và trích dẫn bình luận thực tế. |
| **M3** | Viết phần **Chương Đọc cảm xúc & Mỉa mai** cho báo cáo; chọn ra 5–6 ví dụ bình luận mỉa mai thực tế mà hệ thống bắt đúng để làm điểm nhấn khi thuyết trình. | `stage_03_nlp_results.csv`, `comments_sentiment.csv` | Bản nháp Chương NLP + bảng ví dụ mỉa mai | Trình bày ngắn gọn, dễ hiểu, có ví dụ sinh động. |
| **M4** | Rà soát lại những sự kiện mô hình đoán nhầm (nếu có) để viết phần phân tích lỗi; viết **Chương Chủ đề & Mô hình Chấm điểm Khủng hoảng** cho báo cáo. | `stage_04_*.csv` | Bản nháp Chương Chủ đề & Mô hình | Giải thích rõ yếu tố nào ảnh hưởng mạnh nhất đến điểm khủng hoảng. |
| **M5** | Chạy xong **Stage 5** (`stage_05_viz_and_report.py`): xuất nốt biểu đồ đánh giá mô hình, Confusion Matrix, dòng thời gian Case Study và file tóm tắt sự vụ tự động. | Output Stage 1–4 | `fig_05..fig_08.png`, `stage_05_crisis_summaries.md` | Có đủ trọn bộ biểu đồ và tóm tắt cho các sự kiện rủi ro cao. |

---

### Ngày 12–14 (12/12 – 14/12): Ghép Báo cáo, Làm Slide & Chạy thử thuyết trình
| Người | Việc cần làm | Đầu vào | Đầu ra | Xong khi nào? |
| :---: | :--- | :--- | :--- | :--- |
| **M1** | Cập nhật số liệu kết quả cuối cùng vào `README.md`, dọn đẹp GitHub và tạo bản chốt nộp bài. | Toàn bộ repo | Link GitHub hoàn chỉnh, chạy được ngay | Clone về máy khác làm theo `README.md` chạy ngon lành. |
| **M2 + M3 + M4** | Đọc chéo kiểm tra số liệu trong báo cáo (chắc chắn số trong chữ khớp số trong bảng/biểu đồ); chuẩn bị phần trình bày của mình trên Slide. | Bản ghép báo cáo & slide | Góp ý chỉnh sửa & phần thuyết trình từng người | Không sai lỗi chính tả, không lệch số liệu. |
| **M5** | Ghép toàn bộ bài viết của cả nhóm thành **Báo cáo cuối kỳ** hoàn chỉnh; thiết kế xong **Slide thuyết trình** (~15 slide ngắn gọn, nhiều hình); tổ chức chạy thử thuyết trình tối 14/12. | Bản nháp từ M1–M4 + `outputs/figures/` | `reports/Bao_Cao_Cuoi_Ky_IE403.pdf`, `reports/Slide_Thuyet_Trinh_IE403.pptx` | Nộp gọn gàng đầy đủ sản phẩm trước ngày **15/12**. |

---

## 4. Danh sách sản phẩm cần nộp (Trước 15/12)

- [ ] **Link GitHub Repo** chứa đủ 5 file code chạy từ đầu đến cuối + tài liệu hướng dẫn.
- [ ] **File nhãn mẫu** (`data/labeled/gold_comments.csv`) + **Bảng số liệu & 6–8 Biểu đồ** trong `outputs/tables/` và `outputs/figures/`.
- [ ] **Báo cáo cuối kỳ** (`reports/Bao_Cao_Cuoi_Ky_IE403.pdf`).
- [ ] **Slide thuyết trình** (`reports/Slide_Thuyet_Trinh_IE403.pptx`).
