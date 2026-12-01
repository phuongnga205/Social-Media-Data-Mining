# MASTER PLAN — HỆ THỐNG GIÁM SÁT KHỦNG HOẢNG TRUYỀN THÔNG KOL (IE403)

- **Dự án:** Celebrity Crisis Monitoring System trên mạng xã hội Facebook (Việt Nam)
- **Môn học:** IE403 — Khai thác dữ liệu truyền thông xã hội
- **Quy mô dữ liệu mục tiêu:** 36 sự kiện Ground Truth / 36 KOL thuộc 6 lĩnh vực (*F&B*, *Gia đình & Mẹ và Bé*, *Beauty & Skincare*, *Giáo dục & Hướng nghiệp*, *Giải trí & Showbiz*, *Thể thao & Esports*), mỗi sự kiện 5–10 bài đăng Facebook trong cửa sổ 60 ngày ($T-30$ đến $T+30$ quanh `anchor_date`).
- **Nhân sự:** 5 thành viên (**M1 – M5**), làm việc song song theo Data Contract cố định.
- **Thời gian thực hiện:** **14 ngày (01/12 – 14/12)**, hạn nộp sản phẩm trước **15/12**.

---

## 1. Kiến trúc Pipeline tổng thể (6 Stages)

Hệ thống được thiết kế thành **6 Stage độc lập, chạy nối tiếp bằng CLI**, kết nối qua các file CSV/JSON chuẩn hóa trong `data/processed/`, `data/labeled/` và `outputs/`.

```mermaid
flowchart LR
    RAW["data/raw/<br/>output_posts.csv<br/>output_comments.csv<br/>links.xlsx"] --> S1["Stage 1: Data Prep & QA<br/>src/stage_01_clean_and_merge.py"]

    S1 --> P1["data/processed/<br/>events_master.csv<br/>posts_clean.csv<br/>comments_clean.csv"]

    P1 --> S2["Stage 2: Social & Temporal<br/>src/stage_02_social_temporal_features.py"]
    P1 --> S3["Stage 3: Sentiment & Sarcasm<br/>src/stage_03_sentiment_sarcasm.py"]

    S2 --> F2["features_social_temporal_post.csv<br/>features_social_temporal_event.csv"]
    S3 --> F3["comments_sentiment.csv<br/>features_sentiment_post.csv<br/>features_sentiment_event.csv"]

    F3 --> S4["Stage 4: Crisis Topic Modeling<br/>src/stage_04_topic_modeling.py"]
    S4 --> F4["crisis_topics_catalog.csv<br/>features_topic_post.csv<br/>features_topic_event.csv"]

    F2 --> S5["Stage 5: Crisis Scoring & Eval<br/>src/stage_05_crisis_scoring_eval.py"]
    F3 --> S5
    F4 --> S5

    S5 --> F5["event_crisis_scores.csv<br/>post_crisis_scores.csv<br/>ablation & CV metrics"]

    F5 --> S6["Stage 6: Viz, LLM Brief & Report<br/>src/stage_06_viz_and_llm_brief.py"]
    F4 --> S6
    S6 --> OUT["outputs/figures/<br/>outputs/tables/<br/>reports/"]
```

### Mô tả chức năng từng Stage

| Stage | Script chính | Chức năng cốt lõi | Phụ thuộc đầu vào |
| :---: | :--- | :--- | :--- |
| **Stage 1** | `src/stage_01_clean_and_merge.py` | Đọc `links.xlsx`, `output_posts.csv`, `output_comments.csv`; chuẩn hóa ID 18 chữ số, thời gian, văn bản tiếng Việt; xử lý `NaN` của bài `reel` không giả mạo số 0; lọc/gắn cờ spam seeding, tag-only, exact/near-dup; ghép `event_id` + `domain` + nhãn `is_crisis`; sinh báo cáo QA tự động. | `data/raw/*`, `configs/*` |
| **Stage 2** | `src/stage_02_social_temporal_features.py` | Trích xuất đặc trưng **tương tác & phân cực cảm xúc** (reaction ratios ở cả post & comment), **cấu trúc luồng thảo luận** (`comment_level`, `reply_count`, độ sâu tranh luận, mức độ tập trung commenter), và **động lực học thời gian từ `comment_time`** (Burstiness Index, Peak-to-Mean, Half-life $T_{50}$, mật độ 24h đầu). | Output Stage 1 |
| **Stage 3** | `src/stage_03_sentiment_sarcasm.py` | (a) Rút mẫu phân tầng 500–600 bình luận tạo **Tập chuẩn vàng (Gold Set)** và tính độ đồng thuận **Fleiss' Kappa** trên tập chồng lấn 3 người gán nhãn; (b) Chạy mô hình phân loại sắc thái tiếng Việt (ViSoBERT/PhoBERT) và so sánh baseline `TF-IDF + SVM / MultinomialNB`; (c) Hợp nhất tín hiệu nhận diện **mỉa mai đa phương thức** (text khen + `cmt_react_haha`/emoji cười + từ khóa châm biếm) để xuất sắc thái hiệu chỉnh và tổng hợp chỉ số `S_neg`. | Output Stage 1 + `data/labeled/gold_comments.csv` |
| **Stage 4** | `src/stage_04_topic_modeling.py` | Chạy **BERTopic** (Sentence Embedding tiếng Việt/đa ngữ + c-TF-IDF tách từ tiếng Việt) trên tập bình luận tiêu cực (`is_valid_for_nlp == 1`) để khám phá **Danh mục Chủ đề Khủng hoảng** (*lừa đảo/sao kê, chất lượng sản phẩm, thái độ/phát ngôn, pháp lý/khởi tố, tẩy chay/mỉa mai...*), gắn trọng số mức độ nghiêm trọng chủ đề và tính đặc trưng `S_topic` theo bài đăng & sự kiện. | Output Stage 3 (`comments_sentiment.csv`) |
| **Stage 5** | `src/stage_05_crisis_scoring_eval.py` | Hợp nhất ma trận đặc trưng từ Stage 2 + 3 + 4; huấn luyện **L2-Regularized Logistic Regression** tính chỉ số rủi ro có khả năng giải thích `Score_Crisis ∈ [0, 1]` cùng các mô hình đối chiếu (Random Forest, Gradient Boosting); đánh giá nghiêm ngặt bằng **Repeated Stratified K-Fold & Leave-One-Domain-Out (LODO) CV** ở cấp sự kiện và **StratifiedGroupKFold theo `event_id`** ở cấp bài đăng; chạy **Ablation Study 5 cấu hình** và phân tích lỗi (Error Analysis). | Output Stage 2, 3, 4 |
| **Stage 6** | `src/stage_06_viz_and_llm_brief.py` | Sinh trọn bộ biểu đồ chuẩn báo cáo học thuật (`outputs/figures/`): phân bố đặc trưng Drama vs Positive, Confusion Matrix & ROC/PR curve, biểu đồ Ablation Study, Feature Importance / trọng số $w_i$, Timeline diễn biến 3–4 case study tiêu biểu; xuất bản tóm tắt khủng hoảng tự động (LLM API hoặc deterministic template fallback); hoàn thiện Báo cáo cuối kỳ & Slide thuyết trình (`reports/`). | Output Stage 1–5 |

> **Tính song song:** Nhờ Data Contract dưới đây, ngay khi Stage 1 hoàn tất (Ngày 2), **Stage 2 (M2)** và **Stage 3 (M3)** chạy song song hoàn toàn; **M4** xây dựng sẵn bộ khung Stage 4–5 trên schema chuẩn; **M5** dựng sẵn mẫu biểu đồ Stage 6 và khung báo cáo.

---

## 2. Data Contract (Schema Input / Output chuẩn giữa các Stage)

Quy ước chung cho **toàn bộ các file CSV**:
- Mã hóa `UTF-8 with BOM` (`encoding="utf-8-sig"`), dấu phân tách `,`.
- Mọi cột ID (`event_id`, `post_id`, `comment_id`, `parent_comment_id`, `author_id`, `commenter_id`) **bắt buộc đọc/ghi dưới dạng chuỗi (`dtype=str`)**.
- Thời gian chuẩn ISO: `YYYY-MM-DD HH:MM:SS` cho timestamp và `YYYY-MM-DD` cho ngày.
- Giá trị thiếu thực sự (ví dụ `react_*` của bài `reel`) **giữ nguyên `NaN`**, kèm cột cờ nhị phân `has_*` (`0`/`1`).

### 2.1. Output Stage 1 → Input cho Stage 2 & Stage 3

#### A. `data/processed/events_master.csv` (14 cột — khóa chính: `event_id`)
| Cột | Kiểu | Mô tả |
| :--- | :--- | :--- |
| `event_id` | `str` | Mã sự kiện duy nhất (vd. `EV_01_DRAMA`, `EV_20_NORMAL`). |
| `kol_name`, `kol_key` | `str` | Tên KOL chuẩn hóa và khóa ASCII không dấu để nối bảng. |
| `event_name` | `str` | Mô tả sự kiện ground truth. |
| `domain_code`, `domain` | `str` | Mã viết tắt (`FNB`, `FAMILY`, `BEAUTY`, `EDU`, `SHOWBIZ`, `SPORTS`) và tên chuẩn 6 lĩnh vực. |
| `event_type`, `is_crisis` | `str`, `int` | `Drama` (`1`) hoặc `Positive` (`0`). |
| `anchor_date`, `window_start`, `window_end` | `str` | Ngày mốc $T$ và cửa sổ 60 ngày chuẩn hóa $[T-30, T+30]$. |
| `assignee`, `crawl_status`, `metadata_status` | `str` | Người phụ trách, trạng thái cào, trạng thái đầy đủ thông tin (`complete` / `incomplete_metadata`). |

#### B. `data/processed/link_registry.csv` (11 cột)
`sheet_source`, `event_id`, `target_entity_raw`, `input_author_name`, `raw_url`, `canonical_url`, `fb_url_token`, `is_group_url`, `is_duplicate_url`, `sheet_post_date`, `sheet_note`.

#### C. `data/processed/posts_clean.csv` (60 cột — khóa chính: `post_id`)
- **23 cột gốc từ `output_posts.csv`** (giữ nguyên tên): `post_id`, `post_url`, `input_author_name`, `target_entity`, `target_input`, `post_type`, `author_name`, `author_id`, `author_url`, `published_time`, `text`, `post_text`, `shared_text`, `total_reactions`, `total_comments`, `total_shares`, `react_like`, `react_love`, `react_care`, `react_haha`, `react_wow`, `react_sad`, `react_angry`.
- **37 cột làm sạch & bổ sung:**
  - Thời gian & nguồn: `_source_file`, `published_time_iso`, `published_date`, `published_hour`.
  - Reaction an toàn cho Reel: `has_reaction_breakdown` (`0`/`1`), `react_breakdown_sum`, `post_like_ratio`, `post_love_ratio`, `post_haha_ratio`, `post_angry_ratio`, `post_sad_ratio`, `post_neg_react_ratio` (`NaN` nếu `has_reaction_breakdown == 0`).
  - Văn bản: `raw_text`, `post_text_clean`, `post_text_plain`, `post_n_words`, `post_n_emoji`, `has_post_text`.
  - URL & ghép sự kiện: `canonical_post_url`, `post_url_token`, `canonical_target_url`, `target_url_token`, `is_group_post`, `event_id`, `event_match_method`, `kol_name`, `event_name`, `domain_code`, `domain`, `event_type`, `is_crisis`, `anchor_date`, `window_start`, `window_end`, `days_from_anchor`, `in_60d_window`, `is_kol_own_post`.

#### D. `data/processed/comments_clean.csv` (68 cột — khóa chính: `comment_id`)
- **19 cột gốc từ `output_comments.csv`**: `post_id`, `comment_id`, `comment_level`, `parent_comment_id`, `reply_to_name`, `reply_count`, `commenter_name`, `commenter_id`, `commenter_url`, `comment_time`, `comment_text`, `cmt_total_reactions`, `cmt_react_like`, `cmt_react_love`, `cmt_react_care`, `cmt_react_haha`, `cmt_react_wow`, `cmt_react_sad`, `cmt_react_angry`.
- **49 cột làm sạch & bổ sung:**
  - Thời gian: `_source_file`, `comment_time_iso`, `comment_date`, `comment_hour`, `hours_since_post`, `days_from_anchor`.
  - Reaction bình luận: `has_cmt_reaction_breakdown`, `cmt_haha_ratio`, `cmt_angry_ratio`, `cmt_love_ratio`.
  - Cấu trúc luồng: `is_reply`, `is_orphan_reply`, `reply_depth`, `is_author_reply`.
  - Văn bản & tín hiệu từ vựng: `comment_text_clean`, `comment_text_plain`, `n_words`, `n_chars`, `n_emoji`, `emo_laugh`, `emo_love`, `emo_sad`, `emo_angry`, `emo_mock`, `emo_surprise`, `emo_positive`, `n_laugh_token`, `n_toxic`, `n_question`, `n_exclaim`, `has_url`, `is_empty_text`.
  - Cờ lọc chất lượng: `is_spam_seeding`, `is_punctuation_only`, `is_emoji_only`, `is_tag_only`, `is_exact_text_dup`, `is_near_dup`, **`is_valid_for_nlp`**, **`is_valid_for_temporal`**.
  - Thông tin sự kiện kế thừa: `event_id`, `kol_name`, `domain_code`, `domain`, `event_type`, `is_crisis`, `anchor_date`, `post_type`, `published_time_iso`.

---

### 2.2. Output Stage 2 → Input cho Stage 5 & Stage 6

#### A. `data/processed/features_social_temporal_post.csv` (khóa chính: `post_id`)
| Nhóm đặc trưng | Tên cột bắt buộc |
| :--- | :--- |
| **Định danh** | `post_id`, `event_id`, `domain_code`, `post_type`, `is_crisis`, `has_reaction_breakdown` |
| **Tương tác & Reaction** | `log_total_reactions`, `log_total_comments`, `log_total_shares`, `comment_to_react_ratio`, `share_to_react_ratio`, `post_angry_ratio`, `post_haha_ratio`, `post_neg_react_ratio`, `cmt_agg_angry_ratio`, `cmt_agg_haha_ratio`, `cmt_agg_love_ratio`, `cmt_agg_neg_emo_ratio`, `cmt_toxic_rate` |
| **Cấu trúc thảo luận (Thread/Graph)** | `n_comments_temporal`, `n_unique_commenters`, `unique_commenter_ratio`, `repeat_commenter_share`, `reply_ratio`, `mean_reply_count`, `max_reply_count`, `controversy_ratio` (tỷ lệ comment có `reply_count >= 2` và `cmt_total_reactions <= median`), `author_reply_ratio` |
| **Động lực thời gian (`comment_time`)** | `cmt_span_hours`, `cmt_active_days`, `cmt_burstiness_index`, `cmt_peak_to_mean_hourly`, `cmt_share_first_24h`, `cmt_half_life_hours`, `cmt_night_share`, `days_from_anchor` |

#### B. `data/processed/features_social_temporal_event.csv` (khóa chính: `event_id`)
Tổng hợp từ các bài đăng và toàn bộ dòng bình luận của từng `event_id`:
- Định danh: `event_id`, `kol_name`, `domain_code`, `domain`, `is_crisis`, `n_posts`, `n_reels`, `n_comments_temporal`, `n_unique_commenters_event`, `cross_post_commenter_ratio` (tỷ lệ người bình luận xuất hiện trên $\ge 2$ bài cùng sự kiện).
- Đặc trưng tổng hợp (weighted mean theo lượng tương tác + max across posts): `ev_post_angry_ratio`, `ev_post_haha_ratio`, `ev_post_neg_react_ratio`, `ev_cmt_angry_ratio`, `ev_cmt_haha_ratio`, `ev_cmt_love_ratio`, `ev_cmt_toxic_rate`, `ev_comment_to_react_ratio`, `ev_share_to_react_ratio`, `ev_reply_ratio`, `ev_controversy_ratio`, `ev_burstiness_index`, `ev_peak_to_mean_daily`, `ev_half_life_hours`, `ev_window_7d_concentration` (tỷ lệ bình luận tập trung trong $[T-3, T+7]$), `S_social_temporal` (chỉ số chuẩn hóa tổng hợp nhóm MXH & thời gian).

---

### 2.3. Output Stage 3 → Input cho Stage 4, Stage 5 & Stage 6

#### A. `data/labeled/gold_comments.csv` (Tập chuẩn vàng — version control trên Git)
`comment_id`, `post_id`, `event_id`, `domain_code`, `comment_text`, `comment_text_clean`, `cmt_haha_ratio`, `annotator_1`, `annotator_2`, `annotator_3`, `gold_sentiment` (`NEG`/`NEU`/`POS`), `gold_is_sarcasm` (`0`/`1`), `is_overlap_set` (`0`/`1`).

#### B. `data/processed/comments_sentiment.csv` (khóa chính: `comment_id`)
`comment_id`, `post_id`, `event_id`, `domain_code`, `is_crisis`, `is_valid_for_nlp`, `comment_text_clean`, `comment_text_plain`, `raw_sentiment_label` (`NEG`/`NEU`/`POS`), `p_neg`, `p_neu`, `p_pos`, `sarcasm_score`, `is_sarcasm`, `final_sentiment_label`, `final_neg_prob`, `comment_weight` ($\log(1 + \text{cmt\_total\_reactions}) + 1$).

#### C. `data/processed/features_sentiment_post.csv` & `features_sentiment_event.csv`
- Khóa chính: `post_id` (bản post) và `event_id` (bản event).
- Cột chung: `n_comments_nlp`, `neg_ratio`, `pos_ratio`, `neu_ratio`, `weighted_neg_ratio` (trọng số theo `cmt_total_reactions`), `sarcasm_ratio`, `net_sentiment_score` ($\text{pos\_ratio} - \text{neg\_ratio}$), `sentiment_entropy`, `reply_neg_ratio` (tỷ lệ tiêu cực riêng trong nhánh `reply`), `neg_trend_slope` (xu hướng tăng/giảm tỷ lệ tiêu cực theo thời gian bình luận), **`S_neg`** (điểm sắc thái tiêu cực hiệu chỉnh $\in [0, 1]$).

---

### 2.4. Output Stage 4 → Input cho Stage 5 & Stage 6

#### A. `outputs/tables/crisis_topics_catalog.csv` (khóa chính: `topic_id`)
`topic_id`, `topic_label_vi`, `top_keywords`, `n_comments`, `crisis_share_in_topic`, `topic_severity_weight` ($\in [0, 1]$), `representative_comment_1`, `representative_comment_2`.

#### B. `data/processed/features_topic_post.csv` & `features_topic_event.csv`
- Khóa chính: `post_id` và `event_id`.
- Cột bắt buộc: `n_neg_comments_for_topic`, `dominant_topic_id`, `dominant_topic_label`, `dominant_topic_share`, `topic_entropy`, `high_severity_topic_ratio`, `n_distinct_crisis_topics`, **`S_topic`** (điểm rủi ro chủ đề khủng hoảng $\in [0, 1]$).

---

### 2.5. Output Stage 5 → Input cho Stage 6

#### A. `outputs/tables/event_crisis_scores.csv` (khóa chính: `event_id`)
`event_id`, `kol_name`, `domain`, `event_type`, `is_crisis`, `S_social_temporal`, `S_neg`, `S_topic`, `score_crisis_oof` (xác suất Out-of-Fold $\in [0, 1]$ từ mô hình chính L2 Logistic Regression), `pred_crisis_oof` (`0`/`1`), `risk_tier` (`Low` / `Medium` / `High` / `Critical`), `top_driver_1`, `top_driver_2`, `is_misclassified`.

#### B. `outputs/tables/post_crisis_scores.csv` (khóa chính: `post_id`)
`post_id`, `event_id`, `domain`, `post_type`, `is_crisis`, `score_crisis_oof`, `pred_crisis_oof`, `risk_tier`.

#### C. Các bảng thực nghiệm bắt buộc trong `outputs/tables/`
- `stage_05_cv_metrics.csv`: So sánh hiệu năng các mô hình (L2 Logistic Regression, Random Forest, Gradient Boosting) trên Repeated Stratified K-Fold, LODO CV (cấp sự kiện) và StratifiedGroupKFold (cấp bài đăng) với `Accuracy`, `Precision`, `Recall`, `F1`, `ROC-AUC`, `PR-AUC`.
- `stage_05_ablation_study.csv`: 5 cấu hình thực nghiệm:
  1. `M1_Engagement_Temporal_Only` (chỉ Stage 2)
  2. `M2_Sentiment_Only` (chỉ Stage 3)
  3. `M3_Topic_Only` (chỉ Stage 4)
  4. `M4_Social_plus_Sentiment` (Stage 2 + 3)
  5. `M5_Full_Pipeline` (Stage 2 + 3 + 4)
- `stage_05_model_weights.csv`: Bảng hệ số $[w_1, w_2, \dots, b]$ kèm Odds Ratio và khoảng tin cậy Bootstrap 95%.
- `stage_05_error_analysis.csv`: Danh sách toàn bộ sự kiện/bài đăng dự đoán sai (FP/FN) cùng chẩn đoán nguyên nhân.

---

### 2.6. Output Stage 6 (Sản phẩm cuối cùng)
- `outputs/figures/fig_01_*.png` → `fig_08_*.png`: Bộ biểu đồ chuẩn in ấn (300 DPI).
- `outputs/tables/stage_06_crisis_briefings.md` & `.json`: Hồ sơ tóm tắt tự động các sự kiện rủi ro cao (`risk_tier` $\in \{\text{High}, \text{Critical}\}$).
- `reports/Final_Report_IE403.pdf` (hoặc `.docx`/`.md`) và `reports/Presentation_Slides_IE403.pptx`.

---

## 3. Phân công song song cho 5 thành viên (M1–M5) trong 14 ngày (01/12 – 14/12)

### Vai trò phụ trách chính

| Thành viên | Vai trò (Role) | Sở hữu chính (Ownership) | Nhánh Git chính |
| :---: | :--- | :--- | :--- |
| **M1** | **Tech Lead & Data Engineer** | Quản trị GitHub, chốt `links.xlsx`, Stage 1 (`stage_01_clean_and_merge.py`), kiểm duyệt QA, tích hợp end-to-end. | `feat/stage-01-data-prep` |
| **M2** | **Social & Temporal Mining Lead** | Hỗ trợ cào dữ liệu batch, Stage 2 (`stage_02_social_temporal_features.py`), EDA mạng xã hội & thời gian. | `feat/stage-02-social-temporal` |
| **M3** | **NLP & Annotation Lead** | Điều phối gán nhãn Gold Set (500–600 câu), tính Fleiss' Kappa, Stage 3 (`stage_03_sentiment_sarcasm.py` + baseline TF-IDF/SVM). | `feat/stage-03-sentiment-nlp` |
| **M4** | **Topic & Crisis Modeling Lead** | Stage 4 (`stage_04_topic_modeling.py` — BERTopic) và Stage 5 (`stage_05_crisis_scoring_eval.py` — `Score_Crisis`, CV, Ablation). | `feat/stage-04-topic` & `feat/stage-05-modeling` |
| **M5** | **Viz, LLM Briefing & Report Lead** | Stage 6 (`stage_06_viz_and_llm_brief.py`), thiết kế biểu đồ, module tóm tắt sự vụ, chủ trì Báo cáo cuối kỳ & Slide thuyết trình. | `feat/stage-06-viz-report` |

> *Lưu ý cào dữ liệu & gán nhãn:* Trong Ngày 1–2, cả 5 thành viên cùng hoàn thiện nốt link còn thiếu và chia batch cào Facebook; trong Ngày 3–5, 3 thành viên (M3 chủ trì + M2 + M5) gán nhãn tập chồng lấn 150–200 câu để tính Fleiss' Kappa khách quan.

---

### Lịch trình chi tiết theo 5 mốc (01/12 – 14/12)

#### Mốc 1: Ngày 1–2 (01/12 – 02/12) — Khởi tạo Repo, Chốt 36 Sự kiện, Cào Dữ liệu & Hoàn tất Stage 1

| TV | Task cụ thể | Input | Output file | Definition of Done (DoD) |
| :---: | :--- | :--- | :--- | :--- |
| **M1** | Đẩy khung repo lên GitHub; hoàn thiện `stage_01_clean_and_merge.py`; điều phối bổ sung 3 sự kiện thiếu (`EV_22`, `EV_24`, `EV_25`) & cân bằng Beauty/Skincare trong `links.xlsx`; chạy QA tổng thể. | `links.xlsx`, batch CSV cào về | `data/processed/*.csv`, `outputs/tables/stage_01_*.csv` | 36/36 sự kiện `complete`; `stage_01_clean_and_merge.py` chạy exit code 0; tỷ lệ mapped $\ge 98\%$; đẩy kết quả QA lên nhóm. |
| **M2** | Cào dữ liệu Facebook cho 2 lĩnh vực được giao; kiểm tra schema output cào; bắt đầu thiết kế prototype công thức Burstiness & Thread features. | `links.xlsx` | `data/raw/batch_m2_posts.csv`, `batch_m2_comments.csv` | Đủ tối thiểu 5 bài/sự kiện cho các sự kiện phụ trách, đúng 23 cột posts và 19 cột comments. |
| **M3** | Cào dữ liệu Facebook cho 2 lĩnh vực được giao; soạn **Hướng dẫn gán nhãn (Annotation Guideline)** cho 3 nhãn `NEG/NEU/POS` + cờ `is_sarcasm`. | `links.xlsx` | `data/raw/batch_m3_*.csv`, `docs/ANNOTATION_GUIDELINE.md` | Bộ dữ liệu cào khớp schema; tài liệu guideline có ví dụ mỉa mai thực tế từ Facebook VN. |
| **M4** | Cào dữ liệu Facebook cho 2 lĩnh vực còn lại; chuẩn bị môi trường Colab/GPU cho BERTopic & kiểm thử cài đặt `bertopic`, `underthesea`. | `links.xlsx` | `data/raw/batch_m4_*.csv`, `notebooks/00_env_check.ipynb` | Đủ bài cào cho 2 lĩnh vực phụ trách; notebook test BERTopic chạy thành công trên dữ liệu mẫu. |
| **M5** | Rà soát link trùng/link group trong `links.xlsx`; dựng khung mục lục Báo cáo cuối kỳ (`reports/REPORT_OUTLINE.md`) và bảng màu/style chuẩn matplotlib (`src/common/plot_style.py`). | `docs/MASTER_PLAN.md`, `links.xlsx` | `reports/REPORT_OUTLINE.md`, `src/common/plot_style.py` | Khung báo cáo đầy đủ 6 chương chuẩn học thuật; bộ style biểu đồ hiển thị đúng tiếng Việt không vỡ font. |

---

#### Mốc 2: Ngày 3–5 (03/12 – 05/12) — Stage 2 Song song & Gán nhãn Gold Set + Stage 3 Baselines

| TV | Task cụ thể | Input | Output file | Definition of Done (DoD) |
| :---: | :--- | :--- | :--- | :--- |
| **M1** | Hợp nhất toàn bộ CSV cào từ M2/M3/M4, chạy lại Stage 1 bản đầy đủ (**Data Freeze v1** ngày 03/12), xử lý toàn bộ `posts_unmapped.csv` qua `configs/post_event_overrides.csv`; review PR của M2–M5. | Toàn bộ `data/raw/*.csv`, `links.xlsx` | `data/processed/posts_clean.csv`, `comments_clean.csv` (Full) | Đạt `events_ready_for_modeling == 36` (hoặc $\ge 34$ nếu có sự kiện khan hiếm đã ghi chú); `posts_unmapped == 0`. |
| **M2** | Code và chạy hoàn chỉnh **Stage 2** (`src/stage_02_social_temporal_features.py`) + viết `docs/STAGE_02_SOCIAL_TEMPORAL.md`; chạy kiểm định thống kê Mann-Whitney U giữa Drama và Positive. | `posts_clean.csv`, `comments_clean.csv` | `features_social_temporal_post.csv`, `features_social_temporal_event.csv`, `outputs/tables/stage_02_stat_tests.csv` | Không có `NaN` bất thường ở đặc trưng đầu ra (trừ `post_*_ratio` của reel đã có cờ); có bảng $p$-value so sánh 2 nhóm. |
| **M3** | Rút mẫu phân tầng 500–600 bình luận (chủ trì gán nhãn cùng M2, M5; 150–200 câu chồng lấn); tính **Fleiss' Kappa**; code baseline `TF-IDF + SVM / Naive Bayes`. | `comments_clean.csv` | `data/labeled/gold_comments.csv`, `outputs/tables/stage_03_iaa_kappa.csv`, `src/stage_03_sentiment_sarcasm.py` (v1) | Fleiss' Kappa $\ge 0.65$ (Substantial agreement); hoàn thành gán nhãn tập vàng và lưu trên Git. |
| **M4** | Code sẵn **Stage 4** (`src/stage_04_topic_modeling.py`) sử dụng mock/tập bình luận có `n_toxic > 0` hoặc `cmt_angry_ratio > 0` để tinh chỉnh tham số UMAP/HDBSCAN và danh sách stopword tiếng Việt. | `comments_clean.csv` | `src/stage_04_topic_modeling.py` (draft), `configs/stopwords_vi.txt` | Pipeline BERTopic chạy mượt, tỷ lệ outlier topic (`-1`) $< 30\%$, từ khóa chủ đề sạch tiếng Việt. |
| **M5** | Tham gia gán nhãn 200 câu Gold Set; viết script sinh biểu đồ EDA Stage 1 & Stage 2 (phân bố 6 lĩnh vực, tỷ lệ Reel, phân bố `angry`/`haha`, burstiness Drama vs Positive). | Output Stage 1 & 2 | `outputs/figures/fig_01_dataset_overview.png`, `fig_02_social_temporal_compare.png` | 2 biểu đồ đầu tiên xuất 300 DPI, rõ nhãn tiếng Việt, đọc hiểu ngay không cần chú thích dài. |

---

#### Mốc 3: Ngày 6–8 (06/12 – 08/12) — Hoàn tất Stage 3 (NLP & Mỉa mai) & Stage 4 (BERTopic)

| TV | Task cụ thể | Input | Output file | Definition of Done (DoD) |
| :---: | :--- | :--- | :--- | :--- |
| **M1** | Kiểm thử tích hợp Stage 1 → Stage 2 → Stage 3; viết bộ test tự động kiểm tra Data Contract (`tests/test_data_contracts.py`) đảm bảo không lệch cột/ID. | Output Stage 1–3 | `tests/test_data_contracts.py` | `pytest` pass 100% kiểm tra schema, kiểu dữ liệu, không trùng khóa chính, không data leakage. |
| **M2** | Tinh chỉnh đặc trưng Stage 2 dựa trên kết quả EDA; hoàn thiện phần phân tích **Cấu trúc mạng thảo luận & Động lực thời gian** cho Báo cáo cuối kỳ. | `stage_02_stat_tests.csv`, `features_social_temporal_*.csv` | `docs/STAGE_02_SOCIAL_TEMPORAL.md`, bản nháp Chương EDA & Stage 2 | Đầy đủ giải thích toán học và insight thực nghiệm giữa 6 lĩnh vực. |
| **M3** | Chạy inference **ViSoBERT / PhoBERT-sentiment** trên toàn bộ bình luận hợp lệ; hoàn thiện module **Sarcasm Fusion**; đánh giá toàn bộ mô hình trên `gold_comments.csv` (Accuracy, Precision, Recall, Macro-F1); viết `docs/STAGE_03_SENTIMENT_NLP.md`. | `comments_clean.csv`, `gold_comments.csv` | `comments_sentiment.csv`, `features_sentiment_post.csv`, `features_sentiment_event.csv`, `outputs/tables/stage_03_nlp_benchmark.csv` | Bảng so sánh rõ ràng: `TF-IDF+NB` vs `TF-IDF+SVM` vs `Transformer` vs `Transformer+Sarcasm`; Macro-F1 cao nhất đạt chuẩn mục tiêu. |
| **M4** | Chạy chính thức **Stage 4** (`src/stage_04_topic_modeling.py`) trên `comments_sentiment.csv`; đặt nhãn tiếng Việt cho từng chủ đề khủng hoảng và hiệu chỉnh `topic_severity_weight`; xuất `features_topic_*.csv`; viết `docs/STAGE_04_TOPIC_MODELING.md`. | `comments_sentiment.csv` | `crisis_topics_catalog.csv`, `features_topic_post.csv`, `features_topic_event.csv` | Danh mục 6–12 chủ đề khủng hoảng rõ nghĩa, có bình luận đại diện minh họa; `S_topic` tính đủ 100% sự kiện. |
| **M5** | Vẽ biểu đồ kết quả Stage 3 & Stage 4 (so sánh Macro-F1 các mô hình NLP, phân bố sắc thái theo 6 lĩnh vực, bản đồ Chủ đề Khủng hoảng BERTopic); viết module tóm tắt khủng hoảng Stage 6. | Output Stage 3 & 4 | `outputs/figures/fig_03_nlp_benchmark.png`, `fig_04_crisis_topics.png`, `src/stage_06_viz_and_llm_brief.py` (v1) | Biểu đồ sạch, đúng số liệu từ CSV; module briefing chạy được cả chế độ LLM và fallback. |

---

#### Mốc 4: Ngày 9–11 (09/12 – 11/12) — Hoàn tất Stage 5 (`Score_Crisis` & Ablation) & Stage 6 (Viz/Briefing)

| TV | Task cụ thể | Input | Output file | Definition of Done (DoD) |
| :---: | :--- | :--- | :--- | :--- |
| **M1** | Chạy kiểm định tái lập (reproducibility) toàn bộ pipeline Stage 1 → 5 từ đầu bằng 1 script master (`scripts/run_all.sh`); kiểm tra nghiêm ngặt không rò rỉ dữ liệu giữa train/test. | Toàn bộ `src/stage_01..05*.py` | `scripts/run_all.sh`, log chạy end-to-end | Chạy một lệnh `bash scripts/run_all.sh` ra kết quả khớp 100% với sai số 0. |
| **M2** | Thực hiện **Case-study Deep Dive** (chọn 2 sự kiện Drama nổi bật + 1 sự kiện Positive + 1 ca khó/dự đoán sai) để trích xuất diễn biến thời gian và tranh luận phục vụ báo cáo. | `event_crisis_scores.csv`, `comments_sentiment.csv` | `outputs/tables/stage_06_case_studies.csv` | 4 case study có đủ dữ liệu số học, mốc thời gian, trích dẫn bình luận tiêu biểu. |
| **M3** | Thực hiện **Error Analysis phần NLP & Mỉa mai** (trích ví dụ bình luận mỉa mai mô hình bắt đúng / bỏ sót) và hoàn thiện chương NLP trong báo cáo. | `gold_comments.csv`, `comments_sentiment.csv`, `stage_05_error_analysis.csv` | `outputs/tables/stage_03_sarcasm_examples.csv`, chương NLP báo cáo | Tối thiểu 10 ví dụ đối chiếu cụ thể chứng minh giá trị của Sarcasm Fusion. |
| **M4** | Hoàn thiện **Stage 5** (`src/stage_05_crisis_scoring_eval.py`): huấn luyện L2 Logistic Regression + RF/GBDT; chạy Repeated Stratified CV, LODO CV, StratifiedGroupKFold; chạy **Ablation Study 5 cấu hình**; viết `docs/STAGE_05_CRISIS_MODELING.md`. | `features_*_event.csv`, `features_*_post.csv` | `event_crisis_scores.csv`, `post_crisis_scores.csv`, `stage_05_cv_metrics.csv`, `stage_05_ablation_study.csv`, `stage_05_model_weights.csv`, `stage_05_error_analysis.csv` | Đầy đủ bảng số liệu CV + Ablation + bộ trọng số $[w_i, b]$ có khoảng tin cậy; chứng minh Full Pipeline vượt trội baseline đơn lẻ. |
| **M5** | Chạy hoàn chỉnh **Stage 6** (`src/stage_06_viz_and_llm_brief.py`): xuất toàn bộ biểu đồ cuối (ROC/PR, Confusion Matrix, Ablation bar chart, Feature Weights, Case-study Timelines) và bản tóm tắt khủng hoảng; viết `docs/STAGE_06_VIZ_REPORT.md`. | Output Stage 1–5 | `outputs/figures/fig_05..fig_08.png`, `outputs/tables/stage_06_crisis_briefings.md` | Toàn bộ 8 biểu đồ chuẩn 300 DPI không chồng chữ; 100% sự kiện rủi ro cao có bản tóm tắt rõ nguyên nhân & khuyến nghị. |

---

#### Mốc 5: Ngày 12–14 (12/12 – 14/12) — Báo cáo cuối kỳ, Slide thuyết trình, Đóng gói & Tổng duyệt

| TV | Task cụ thể | Input | Output file | Definition of Done (DoD) |
| :---: | :--- | :--- | :--- | :--- |
| **M1** | Dọn dẹp repo GitHub, cập nhật `README.md` với kết quả thực nghiệm cuối cùng, tag bản phát hành `v1.0-submission`, kiểm tra clone sạch trên máy mới chạy được end-to-end. | Toàn bộ repo | Tag `v1.0-submission` trên GitHub | `git status` sạch, không có file dữ liệu thô/nhạy cảm bị lọt lên Git, toàn bộ lệnh trong `README.md` chạy thành công. |
| **M2** | Viết/biên tập Chương *Thu thập dữ liệu, EDA & Đặc trưng Mạng xã hội* trong báo cáo; rà soát nhất quán mọi bảng số liệu giữa CSV và văn bản báo cáo. | Output Stage 1–2 | Phần đóng góp trong `reports/Final_Report_IE403.*` | 100% số liệu trong báo cáo khớp đúng chữ số thập phân với file trong `outputs/tables/`. |
| **M3** | Viết/biên tập Chương *Xử lý ngôn ngữ tự nhiên, Gán nhãn & Nhận diện Mỉa mai* + phần *Thảo luận hạn chế & Hướng phát triển*. | Output Stage 3 | Phần đóng góp trong `reports/Final_Report_IE403.*` | Trình bày rõ Fleiss' Kappa, bảng benchmark NLP và phân tích lỗi mỉa mai. |
| **M4** | Viết/biên tập Chương *Mô hình hóa Chủ đề & Định lượng Chỉ số Khủng hoảng (`Score_Crisis`)* + chuẩn bị bộ câu hỏi phản biện kỹ thuật (Q&A cheat sheet). | Output Stage 4–5 | Phần đóng góp báo cáo, `reports/QA_Defense_Notes.md` | Giải thích rành mạch công thức trọng số, LODO CV, Ablation Study và lý do không rò rỉ dữ liệu. |
| **M5** | Biên tập hợp nhất **Báo cáo cuối kỳ** hoàn chỉnh và thiết kế **Slide thuyết trình** (15–18 slide); điều phối buổi tổng duyệt thuyết trình toàn nhóm vào tối Ngày 14/12. | Toàn bộ chương & `outputs/figures/` | `reports/Final_Report_IE403.pdf`, `reports/Presentation_Slides_IE403.pptx` | Báo cáo trình bày đẹp, trích dẫn chuẩn APA/IEEE; nhóm chạy thử thuyết trình đúng thời lượng (12–15 phút), sẵn sàng nộp trước 15/12. |

---

## 4. Quy tắc làm việc Git & Chất lượng mã nguồn

1. **Không push trực tiếp lên `main`:** Mọi thay đổi thực hiện trên nhánh cá nhân (`feat/stage-0X-<ten-ngan>`, `fix/<mo-ta>`, `docs/<mo-ta>`) và mở Pull Request cho **M1** review trước khi merge.
2. **Không commit dữ liệu thô / file nặng:** `data/raw/`, `data/processed/`, `models/` đã được chặn trong `.gitignore`. Dữ liệu thô và bản snapshot `data/processed/` chia sẻ nội bộ qua Google Drive nhóm; chỉ commit file nhỏ có giá trị học thuật (`configs/*.csv`, `data/labeled/gold_comments.csv`, `outputs/tables/*.csv`, `outputs/figures/*.png`).
3. **Chuẩn mã nguồn Python:**
   - Python $\ge 3.10$, type hints đầy đủ, có CLI `argparse` và logging rõ ràng.
   - Không hardcode đường dẫn cá nhân — luôn import từ `src/common/paths.py`.
   - Cố định `RANDOM_STATE = 42` cho mọi bước chia dữ liệu, UMAP, HDBSCAN và mô hình học máy để đảm bảo tái lập 100%.
   - Không để `# TODO`, `pass`, hay khối code chưa hoàn thiện khi mở Pull Request.

---

## 5. Danh mục Sản phẩm bàn giao cuối kỳ (Trước 15/12)

- [ ] **GitHub Repository hoàn chỉnh (`v1.0-submission`):** Chạy được end-to-end từ dữ liệu sạch qua 6 Stage, tài liệu `docs/STAGE_01..06_*.md` đầy đủ.
- [ ] **Tập dữ liệu chuẩn vàng (`data/labeled/gold_comments.csv`):** 500–600 bình luận tiếng Việt đã gán nhãn cảm xúc + mỉa mai kèm chỉ số đồng thuận Fleiss' Kappa.
- [ ] **Bộ kết quả thực nghiệm & biểu đồ (`outputs/tables/`, `outputs/figures/`):** Bảng đánh giá NLP, Danh mục Chủ đề Khủng hoảng BERTopic, bảng `Score_Crisis` của 36 sự kiện, LODO/Grouped CV, Ablation Study 5 cấu hình, Error Analysis và 8 biểu đồ 300 DPI.
- [ ] **Báo cáo cuối kỳ (`reports/Final_Report_IE403.pdf`)** và **Slide thuyết trình (`reports/Presentation_Slides_IE403.pptx`)**.
