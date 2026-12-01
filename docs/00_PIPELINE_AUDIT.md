# 00 — RÀ SOÁT & PHẢN BIỆN ĐỀ CƯƠNG CŨ SO VỚI DỮ LIỆU THỰC TẾ

> **Mục đích tài liệu:** Ghi lại toàn bộ quá trình kiểm toán kỹ thuật (technical audit) giữa đề cương sơ khai `Chủ đề.pdf` với dữ liệu thu thập thực tế (`output_posts.csv`, `output_comments.csv`, `links.xlsx`) và ràng buộc thời gian **14 ngày (01/12 – 14/12)** của nhóm **5 thành viên**.
> Tài liệu này dùng làm cơ sở giải trình phương pháp cho giảng viên và phần *Methodology / Design Decisions* trong báo cáo cuối kỳ. Toàn bộ quy trình thực thi chính thức đã chốt được trình bày độc lập tại [`docs/MASTER_PLAN.md`](MASTER_PLAN.md).

---

## 1. Bảng đối chiếu nhanh: Đề cương cũ (`Chủ đề.pdf`) vs. Thực tế dữ liệu

| Hạng mục | Thiết kế trong `Chủ đề.pdf` | Thực tế dữ liệu & Ràng buộc 14 ngày | Kết luận Audit | Giải pháp thay thế đã chốt |
| :--- | :--- | :--- | :--- | :--- |
| **1. Phát hiện đột biến (Spike Detection)** | Moving Z-score trên cửa sổ trượt **14 ngày liên tục** cấp `KOL-Day`: $Z_t = (V_t - \mu)/\sigma$, cảnh báo khi $Z_t > 2.0$. | Mỗi sự kiện chỉ thu thập **5–10 bài đăng rời rạc** (không cào toàn bộ dòng thời gian 60 ngày của KOL). Chuỗi ngày bị rỗng (zero-inflated), không có chuỗi nền liên tục 14 ngày trước sự kiện. | **Không khả thi về mặt toán học** (mẫu số $\sigma \to 0$ hoặc không có baseline 14 ngày). | Chuyển sang **Động lực học theo thời gian bình luận (`comment_time`) & cấu trúc bùng nổ**: Burstiness Index, Peak-to-Mean Ratio, Comment Half-life ($T_{50}$), tốc độ phản hồi giờ đầu ($V_{24h}$), nồng độ quanh `anchor_date`. |
| **2. Tín hiệu phản ứng (Reactions)** | Không khai thác cột `react_*` / `cmt_react_*`; chỉ dùng văn bản. | Dữ liệu thực có **7 loại cảm xúc** ở cả bài đăng và bình luận; **nhưng 50% bài mẫu là `reel` bị `NaN` toàn bộ `react_*`** (3/6 bài). Tuy nhiên, **100% bình luận có reaction (`cmt_total_reactions > 0`) trên cả bài `reel` đều có đủ `cmt_react_*`**. | **Bỏ lỡ mỏ vàng đặc trưng MXH** nếu không dùng reaction; **sập mô hình** nếu `fillna(0)` cho bài `reel`. | Giữ nguyên `NaN` cho `react_*` của `reel` + cờ `has_reaction_breakdown`; **bù đắp bằng tổng hợp `cmt_react_*` từ bình luận** (vẫn có `angry`/`haha`/`love` ngay cả với `reel`) và tỷ lệ `angry`/`haha`. |
| **3. Cấu trúc thảo luận (Social Graph/Thread)** | Chưa khai thác cấu trúc trả lời. | `output_comments.csv` có sẵn `comment_level` (`root`/`reply`), `parent_comment_id`, `reply_count`, `commenter_id`. Ngoài ra có **22/63 reply cấp 2+** bị thiếu `parent_comment_id`. | Thiếu đặc trưng đặc thù môn *Khai thác dữ liệu MXH*. | Xây dựng nhóm đặc trưng **Cấu trúc tranh luận (Debate & Network Features)**: `reply_ratio`, `controversy_ratio` (tỷ lệ comment có reply cao nhưng ít like), `unique_commenter_ratio`, `repeat_commenter_share`, `max_thread_size`. |
| **4. Gán nhãn & Phân loại sắc thái + Mỉa mai** | Gán nhãn tay "tất cả bình luận" / 1.200 câu, tính Fleiss' Kappa, fine-tune PhoBERT + quy tắc đảo nhãn mỉa mai. | Trong 14 ngày phải đồng thời hoàn thiện cào đủ 36 sự kiện, làm sạch, xây pipeline, mô hình và viết báo cáo. Gán tay 1.200 câu từ đầu dễ nghẽn cổ chai; quy tắc đảo nhãn cứng dễ gây *false positive* trên tiếng Việt. | **Rủi ro trễ hạn cao** nếu chờ gán tay 1.200 câu mới bắt đầu code; luật đảo nhãn thuần từ khóa độ chính xác thấp. | **Chiến lược bán tự động có kiểm định chéo:** (1) Dùng pre-trained Vietnamese social-media Transformer (`ViSoBERT` / `PhoBERT-sentiment`) làm backbone + so sánh baseline `TF-IDF + SVM/NB`; (2) Gán nhãn **tập chuẩn vàng phân tầng 500–600 câu** (chồng lấn 150–200 câu cho 3 người tính **Fleiss' Kappa**) để đánh giá khách quan & hiệu chỉnh; (3) **Nhận diện mỉa mai đa phương thức** kết hợp *text khen + reaction `haha`/emoji cười + ngữ cảnh tiêu cực*. |
| **5. Mô hình hóa chủ đề (`BERTopic`)** | Chạy BERTopic riêng trên tập bình luận tiêu cực tại thời điểm spike để tính `S_topic`. | Bình luận Facebook thực tế rất ngắn và nhiều nhiễu (mẫu thử: **17.6%** là spam affiliate Shopee, tag tên bạn bè, dấu chấm `.`, chỉ emoji). Chạy BERTopic riêng lẻ trên từng ngày/từng bài sẽ vỡ cụm. | Dễ tạo cụm rác nếu không lọc nhiễu kỹ và gộp ngữ liệu đúng cấp độ. | Chạy **BERTopic (embedding đa ngữ/tiếng Việt + c-TF-IDF tách từ tiếng Việt)** trên **toàn bộ kho bình luận tiêu cực đã lọc `is_valid_for_nlp == 1`** để hình thành **Từ điển Chủ đề Khủng hoảng** (*lừa đảo/sao kê, chất lượng SP, thái độ/phát ngôn, pháp lý/khởi tố, tẩy chay/mỉa mai*), sau đó tính điểm rủi ro chủ đề `S_topic` theo phân bố xác suất chủ đề. |
| **6. Cấp độ mô hình hóa & Kiểm thử `Score_Crisis`** | Huấn luyện Logistic Regression cấp `KOL-Day` với 3 biến `[S_spike, S_neg, S_topic]`; kiểm thử trên 12 sự kiện. | Ground truth thực tế gồm **36 sự kiện** (mỗi sự kiện 5–10 bài, tổng ~180–300 bài). Không có nhãn từng ngày (`KOL-Day`). Nếu chia train/test ngẫu nhiên ở cấp bài đăng sẽ bị **rò rỉ dữ liệu (data leakage)** giữa các bài cùng một sự kiện. | **Sai đơn vị quan sát** & **nguy cơ data leakage nghiêm trọng** nếu không nhóm theo `event_id`. | Mô hình hóa song song ở **2 cấp độ đúng bản chất dữ liệu**: (1) **Cấp Sự kiện ($N=36$, chính)** dùng **Repeated Stratified K-Fold & Leave-One-Domain-Out (LODO) CV**; (2) **Cấp Bài đăng ($N \approx 200\text{–}300$, bổ trợ)** dùng **StratifiedGroupKFold theo `event_id`**. Dùng L2 Logistic Regression để giữ trọng số giải thích được, so sánh với Random Forest và **Ablation Study 5 cấu hình**. |

---

## 2. Phân tích chi tiết các bất cập và bằng chứng từ dữ liệu thực tế

### 2.1. Tại sao Moving Z-score 14 ngày không áp dụng được trên dữ liệu cào theo link?
1. **Cấu trúc lấy mẫu có điều kiện (Event-Conditioned Sampling):** Quy trình trong `Task Tìm links.pdf` yêu cầu chọn **5–10 link bài đăng trực tiếp đề cập đến sự kiện** quanh mốc `anchor_date`. Do đó, dữ liệu đầu vào **không phải** dòng sự kiện nền liên tục hàng ngày của KOL trong 60 ngày.
2. **Đứt gãy thống kê cửa sổ trượt:** Với 5–10 bài/sự kiện, số ngày có bài đăng chỉ từ 2–6 ngày trong tổng 60 ngày; trên 85% các ngày $V_t = 0$. Khi tính $\mu_{14}, \sigma_{14}$ trên chuỗi toàn số 0, chỉ cần 1 bài đăng bất kỳ (dù là bài **Positive** như Sơn Tùng ra MV hay Khoai Lang Thang nhận giải) cũng đẩy $Z_t \gg 2.0$. Nói cách khác, Moving Z-score trên dữ liệu này **không phân biệt được Drama với Viral tích cực**.
3. **Khai thác đúng điểm mạnh của `comment_time`:** Thay vì đếm số bài theo ngày, file `output_comments.csv` có timestamp chính xác đến giây (`YYYY-MM-DD HH:MM:SS`). Phân bố thời gian bình luận phản ánh trực tiếp **tốc độ bùng nổ (burstiness)**, **độ dai dẳng của tranh cãi (half-life / tail length)**, và **nhịp thảo luận ban đêm/đột biến theo giờ**.

### 2.2. Hai bẫy dữ liệu `NaN` nguy hiểm ở cột Reactions (đã kiểm chứng trên CSV mẫu)
Kiểm tra trực tiếp trên `output_posts.csv` (6 bài) và `output_comments.csv` (397 bình luận) cho thấy hai cơ chế thiếu dữ liệu hoàn toàn khác nhau:
- **Ở bài đăng (`output_posts.csv`):** Cả **3/3 bài `reel`** (`1809841604484282`, `1454063150261112`, `1081941721557514`) đều có `total_reactions` rất lớn (4.793; 12.350; 1.848) nhưng **100% 7 cột `react_like..react_angry` bị `NaN`** do giới hạn hiển thị của Facebook Reel. Nếu dùng `fillna(0)` hàng loạt, mô hình sẽ hiểu nhầm mọi bài Reel đều có `angry = 0, haha = 0` → sai lệch hoàn toàn đặc trưng.
  - *Biện pháp:* Giữ nguyên `NaN` (kiểu nullable `Int64`) và gắn cờ `has_reaction_breakdown = 0`; đồng thời khai thác **tổng hợp `cmt_react_*` từ bình luận** — thực tế kiểm chứng cho thấy các bình luận dưới bài Reel **vẫn giữ đầy đủ 7 loại reaction**.
- **Ở bình luận (`output_comments.csv`):** Có **273/397 dòng (68.8%)** bị `NaN` ở các cột `cmt_react_*`. Kiểm tra chéo xác nhận **273/273 dòng này có `cmt_total_reactions == 0`**, và **124/124 dòng có `cmt_total_reactions > 0` đều có đủ cả 7 cột `cmt_react_*` (0 dòng thiếu)**.
  - *Biện pháp:* Chỉ điền `0` cho `cmt_react_*` khi `cmt_total_reactions == 0` (structural zero); nếu gặp dòng `cmt_total_reactions > 0` mà thiếu chi tiết thì vẫn giữ `NaN` và đánh dấu `has_cmt_reaction_breakdown = 0`.

### 2.3. Hiện tượng nhiễu đặc thù & mỉa mai thực tế trong bình luận Facebook Việt Nam
Phân tích 397 bình luận mẫu bằng Stage 1 cho thấy **70/397 bình luận (17.6%) là nhiễu không phù hợp cho NLP/BERTopic**:
- **17 bình luận (4.3%) là spam seeding / affiliate:** Ví dụ hàng loạt tài khoản thả comment mẫu trên bài của Phương Anh Đào (`"Info set chị mặc ạ ⤵️⤵️"`, `"Dưới nha ⤵️"`, `"ADZ-SBZ-PUK"`, link `facebook.com/share/...`) hoặc bình luận gắn link `s.shopee.vn` trên bài Cổ Trang.
- **11 bình luận (2.8%) chỉ tag tên bạn bè:** `"Karl Rin"`, `"Ngoc Pham"`, `"Kiều Chinh"`, `"Oanh Oanh"`...
- **20 bình luận (5.0%) chỉ có dấu chấm `.`, `…` hoặc rỗng** (bình luận chấm hóng / ảnh sticker không text).
- **15 bình luận (3.8%) chỉ có emoji** (`❤️❤️❤️`, `👏`, `🙌🙌🙌`) — hữu ích cho đặc trưng cảm xúc Stage 2 nhưng gây loãng cụm ở BERTopic.
- **Mỉa mai (Sarcasm) cực rõ trên bài mẫu Drama (`1809841604484282`):** Các bình luận như *"Đúng là diễn như không diễn, thật xuất sắc 👍"*, *"Diễn hay quá 👍👍👍"*, *"một con dâu giỏi xuất sắc mọi mặt một vở diễn đạt chuẩn"* mang từ vựng bề mặt tích cực (`xuất sắc`, `hay quá`, `👍`), nhưng đi kèm **tỷ lệ `cmt_react_haha` cao**, từ khóa châm biếm (`diễn`, `vở diễn`, `giả tạo`) và emoji cười (`😂`, `🤣`). Vì vậy, Stage 3 phải kết hợp tín hiệu **đa phương thức (Text + Emoji + `cmt_react_haha` + Ngữ cảnh bài đăng)** thay vì chỉ đảo nhãn bằng danh sách từ khóa đơn giản.

### 2.4. Các lỗi dữ liệu thực tế đã phát hiện ngay trong `links.xlsx` (cần nhóm xử lý ở Ngày 1–2)
Quét tự động file `links.xlsx` bằng Stage 1 phát hiện các điểm bất nhất cụ thể sau:
1. **3 sự kiện còn trống thông tin (mức ERROR):** `EV_22_NORMAL`, `EV_24_NORMAL`, `EV_25_NORMAL` (phụ trách: Thanh — thiếu 1 Positive F&B và 2 Positive Giáo dục & Hướng nghiệp).
2. **Lệch cân bằng lớp ở 1 lĩnh vực (mức WARNING):** Lĩnh vực **Beauty & Skincare** hiện đang có **4 Drama** (`EV_07..EV_10`: Ngân Collagen, Đoàn Di Băng, Mailisa, Hoàng Hường) và chỉ **2 Positive** (`EV_26`, `EV_27`: HannahOlala, Hiwon), làm tổng danh sách hiện có **19 Drama / 17 Positive** thay vì đúng 18/18 (3 Drama + 3 Positive mỗi lĩnh vực).
3. **Lỗi công thức ngày ở `EV_26_NORMAL` (HannahOlala):** `anchor_date = 2024-07-13` nhưng `start_date = 2024-08-11` và `end_date = 2024-10-10` (nằm sau `anchor_date`!). Stage 1 đã tự động chuẩn hóa lại đúng cửa sổ `[anchor_date - 30, anchor_date + 30]`.
4. **Lệch tên & gõ sai giữa các sheet:**
   - Sheet `_Luan` gõ `"Đoàn Di Bom"` thay vì `"Đoàn Di Băng"`, gõ `end_date = "2025-0625"` (thiếu dấu `-`).
   - `EV_29_NORMAL` (`Phương Mỹ Chi`) có trong `36_Ground_Truth_Events` và `_Luan`, nhưng sheet `KOL_Profiles` vẫn để tên cũ `Soobin Hoàng Sơn`.
   - Tên lĩnh vực không đồng nhất hoa/thường và dấu gạch (`"Giải trí/Showbiz"` vs `"Giải trí & Showbiz"`, `"Gia đình & Mẹ và bé"` vs `"Gia đình & Mẹ và Bé"`).
   - `EV_36_NORMAL` dính 4 ký tự xuống dòng `\n\n\n\n` cuối tên KOL.
   - Có **2 URL trùng lặp** (`_Luan` dòng HannahOlala/VTV24 và `_Nga` dòng Tô Đức Quỳnh/Nam +) và **2 link Facebook Group** (`_Thanh`: Chè Chang Hi, Huy Forum) có thể bị hạn chế quyền cào.
5. **Bẫy kỹ thuật số nguyên 18 chữ số:** Các cột `post_id` (vd. `122282806592086152`), `comment_id`, `author_id`, `commenter_id` vượt giới hạn chính xác 53-bit của `float64` ($9 \times 10^{15}$). Mọi script đọc CSV/Excel bắt buộc ép `dtype=str` để không bị hỏng khóa nối (join key).

---

## 3. Ma trận rủi ro kỹ thuật & Kế hoạch phòng ngừa (14 ngày)

| Rủi ro | Mức độ | Dấu hiệu nhận biết | Biện pháp phòng ngừa đã tích hợp vào Pipeline |
| :--- | :---: | :--- | :--- |
| **Chưa cào xong đủ 36 sự kiện trước Ngày 3** | Cao | `stage_01_event_coverage.csv` có sự kiện `< 3` bài hoặc `< 30` bình luận. | Các Stage 2–6 đều chạy được độc lập trên tập dữ liệu hiện có (kể cả subset) nhờ **Data Contract cố định**; khi có batch CSV mới chỉ cần chạy lại lệnh CLI end-to-end trong vài phút. |
| **Data Leakage giữa train và test** | Cao | F1 ở cấp bài đăng cao bất thường (~0.98) nhưng tụt mạnh trên sự kiện mới. | Cấm tuyệt đối `train_test_split` ngẫu nhiên trên bài đăng; bắt buộc dùng **StratifiedGroupKFold theo `event_id`** và **Leave-One-Domain-Out (LODO) CV**. |
| **Thiếu GPU cục bộ khi chạy Transformer / BERTopic** | Trung bình | Máy cá nhân chạy CPU quá chậm cho 30k+ bình luận. | Hỗ trợ batch inference trên **Google Colab T4 (miễn phí)** xuất file CSV theo Data Contract Stage 3/4, đồng thời cung cấp fallback chạy nhẹ trên CPU (TF-IDF + SVM / ONNX / MiniLM). |
| **Overfitting do số sự kiện nhỏ ($N=36$)** | Cao | Mô hình cây sâu (RF/XGB) đạt 1.0 trên train nhưng kém ổn định trên LODO. | Chọn **L2-Regularized Logistic Regression** với tập đặc trưng gọn, chọn lọc có kiểm soát bên trong từng fold CV (tránh leakage khi scale/chọn biến), báo cáo trung bình $\pm$ độ lệch chuẩn qua Repeated CV. |
| **Xung đột code Git giữa 5 thành viên** | Trung bình | Merge conflict ở file code/notebook dùng chung. | Mỗi Stage có file `.py` độc lập (`stage_01..stage_06`), làm việc trên branch riêng (`feat/stage-0X-*`), không đẩy file dữ liệu nặng lên Git (`.gitignore` chặn `data/raw/` và `data/processed/`). |
| **Giới hạn / hết quota API LLM ở Stage 6** | Thấp | Lỗi HTTP 429 / thiếu API key khi sinh báo cáo tóm tắt. | Stage 6 hỗ trợ chế độ **deterministic template summary** tự động (dựa trên Top topic + Top comment tiêu cực + số liệu chỉ số rủi ro) nếu không truyền API key. |
