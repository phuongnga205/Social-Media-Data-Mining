# 00 — VÌ SAO PHẢI CHỈNH LẠI ĐỀ CƯƠNG CŨ (`Chủ đề.pdf`)?

> **Tóm gọn:** Tài liệu này giải thích ngắn gọn (bằng ngôn ngữ dễ hiểu) **những điểm đề cương cũ không khớp với dữ liệu Facebook thật** và **cách nhóm điều chỉnh để làm nhanh, đúng hạn 14 ngày** mà vẫn chắc chắn có điểm cao môn IE403.
> Để xem kế hoạch làm việc chính thức, hãy đọc thẳng [`docs/MASTER_PLAN.md`](MASTER_PLAN.md).

---

## 1. Năm chỗ đề cương cũ vướng khi đụng dữ liệu thật

| Trong đề cương cũ (`Chủ đề.pdf`) | Thực tế khi nhìn vào file cào (`output_posts.csv`, `output_comments.csv`, `links.xlsx`) | Cách nhóm chỉnh lại cho khả thi trong 14 ngày |
| :--- | :--- | :--- |
| **1. Tính đột biến bằng cửa sổ 14 ngày liên tục** | Mỗi sự kiện mình chỉ cào **5–10 bài đăng rời rạc**, không phải cào toàn bộ bài đăng mỗi ngày của KOL trong 2 tháng. Thiếu chuỗi ngày liên tục nên công thức cũ không chạy được (và bài khen hay bài chửi đều tăng tương tác như nhau). | **Chuyển sang đếm theo thời gian bình luận (`comment_time`):** xem bình luận có dồn dập trong 24h đầu không, kéo dài mấy ngày, tranh cãi trả lời (`reply`) có nhiều không. |
| **2. Chưa tận dụng các nút cảm xúc (Like, Tim, Haha, Phẫn nộ)** | Dữ liệu cào có đủ 7 cột cảm xúc ở cả bài viết lẫn bình luận. **Nhưng riêng bài `reel` (3/6 bài mẫu) bị trống toàn bộ 7 cột cảm xúc** (`NaN`). Bù lại, **bình luận dưới bài Reel vẫn có đủ 7 cột cảm xúc!** | Không điền số `0` bừa cho bài `reel` (sẽ làm sai dữ liệu). Thay vào đó, **tổng hợp thêm cảm xúc `Phẫn nộ / Haha / Tim` từ phần bình luận** để bù vào cho bài `reel`. |
| **3. Gán nhãn tay 1.200 bình luận rồi tự train PhoBERT từ đầu** | Nhóm chỉ có **14 ngày** (phải vừa cào dữ liệu, vừa code, vừa viết báo cáo & làm slide). Gán tay 1.200 câu mất quá nhiều thời gian và dễ bị trễ deadline. | **Cách làm nhanh mà vẫn chuẩn:** dùng mô hình tiếng Việt đã huấn luyện sẵn (chạy được ngay trên Google Colab miễn phí) để phân loại toàn bộ bình luận; nhóm chỉ cần **gán tay ~450 câu mẫu** để chấm điểm độ chính xác của mô hình và tính chỉ số đồng thuận (Fleiss' Kappa) đưa vào báo cáo. |
| **4. Đảo nhãn mỉa mai chỉ bằng từ khóa** | Bình luận Facebook Việt Nam mỉa mai rất khéo (vd: *"Đúng là diễn như không diễn, thật xuất sắc 👍"*). Chỉ dựa vào chữ thì máy rất dễ hiểu nhầm là đang khen. | Kết hợp thêm **nút `Haha` trên bình luận + emoji cười (`😂🤣`) + từ khóa châm biếm (`diễn`, `giả tạo`...)** để bắt các câu "khen đểu". |
| **5. Chấm điểm theo từng ngày (`KOL-Day`) & chia train/test ngẫu nhiên** | Dữ liệu thật gắn nhãn theo **36 sự kiện** (mỗi sự kiện 5–10 bài). Nếu trộn bài của cùng 1 sự kiện vào cả tập học lẫn tập kiểm tra thì kết quả sẽ bị "học vẹt" (giả cao), giảng viên hỏi sẽ bị trừ điểm. | **Chấm điểm thẳng ở cấp Sự kiện (36 sự kiện)** là chính. Khi kiểm tra ở cấp Bài đăng, luôn đảm bảo **tất cả bài của cùng 1 sự kiện nằm chung 1 bên** (không tách đôi). |

---

## 2. Những lỗi nhỏ phát hiện ngay trong file `links.xlsx` (cần sửa sớm ở Ngày 1–2)

Khi chạy thử Stage 1 trên file `links.xlsx` hiện tại, hệ thống tự động phát hiện các điểm cần nhóm bổ sung/sửa lại:

1. **Còn 3 sự kiện bị bỏ trống** (phụ trách: Thanh): `EV_22_NORMAL`, `EV_24_NORMAL`, `EV_25_NORMAL` (chưa điền tên KOL, tên sự kiện và ngày mốc — thiếu 1 sự kiện Tích cực ngành F&B và 2 sự kiện Tích cực ngành Giáo dục).
2. **Ngành Beauty & Skincare đang bị lệch:** hiện có **4 Drama / 2 Positive** (Ngân Collagen, Đoàn Di Băng, Mailisa, Hoàng Hường đều là Drama) thay vì đúng **3 Drama / 3 Positive** như 5 ngành kia.
3. **2 link bị dán trùng lặp:**
   - Tab `_Luan`: link HannahOlala bị lặp 2 lần (`VTV24` dùng cùng link với `HannahOlala`).
   - Tab `_Nga`: link Mẹ bé bắp (`Tô Đức Quỳnh` và `Nam +` cùng chung 1 link).
4. **Lỗi gõ chữ & ngày (Stage 1 đã tự sửa giúp trong code, không cần lo):**
   - Tab `_Luan` gõ `"Đoàn Di Bom"` (đã tự đổi về `"Đoàn Di Băng"`), gõ ngày `"2025-0625"` (đã tự sửa thành `"2025-06-25"`).
   - `EV_26_NORMAL` (HannahOlala) có `start_date` bị nhảy sau `anchor_date` (Stage 1 đã tự tính lại đúng `anchor_date - 30` đến `anchor_date + 30`).
   - `EV_29_NORMAL` (`Phương Mỹ Chi`) chưa có trong sheet `KOL_Profiles` (đã cấu hình tự gán ngành `Giải trí & Showbiz`).
5. **Có 2 link thuộc Facebook Group** (tab `_Thanh`: Chè Chang Hi, Huy Forum) — nếu tool cào không lấy được bài trong Group thì thay bằng bài trên Fanpage công khai.

---

## 3. Ba lưu ý kỹ thuật đơn giản để cả nhóm không bị mất công làm lại

1. **Không mở file `.csv` bằng Excel rồi bấm Save:** Các mã `post_id` / `comment_id` dài 18 chữ số (vd. `122282806592086152`), Excel sẽ tự làm tròn thành `1.22E+17` làm hỏng hết dữ liệu. Muốn xem file CSV thì mở bằng VS Code hoặc Google Sheets (nhập dạng Text).
2. **Không đẩy file dữ liệu cào lên GitHub:** File `.gitignore` đã tự chặn `data/raw/` và `data/processed/`. Cả nhóm gửi file dữ liệu cào qua Google Drive chung, chỉ đẩy **code** và **bảng kết quả/biểu đồ** lên GitHub.
3. **Bình luận Facebook mẫu có ~18% là rác:** Bao gồm bình luận bán hàng affiliate Shopee (`info đồ cổ mặc nè`, `dưới nha`), bình luận chỉ tag tên bạn bè (`Karl Rin`, `Ngoc Pham`), hoặc chấm `.`. Stage 1 đã tự động gắn cờ lọc sạch các bình luận rác này trước khi đưa sang bước đọc cảm xúc.
