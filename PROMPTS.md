# AI usage and technical discussion

AI assisted with the initial Python implementation, technical review, verification tooling and documentation. I ran the unit tests, official benchmark and reference verifier locally.

This is a lightly edited, condensed transcript of the actual discussion on December 14, 2026. Both sides are presented in Vietnamese to preserve the conversational flow. Informal wording and unrelated exchanges have been removed; some adjacent turns have been condensed. It is not a verbatim prompt log. The technical exploration followed the initial implementation.

## 1. Initial implementation

**Me:** Đọc yêu cầu bài test Flinters, giải bài toán và rà lại đề.

**AI:** Có thể dùng Python CLI, đọc CSV tuần tự và tổng hợp theo `campaign_id`. Mỗi campaign lưu tổng impressions, clicks, spend và conversions. Tính CTR, CPA từ các tổng này, chọn Top 10 rồi xuất hai CSV theo yêu cầu. Cần có validation, unit test, README và benchmark. Dataset chính thức chưa tải được trong môi trường triển khai ban đầu nên benchmark lúc này chỉ dùng dữ liệu tổng hợp.

## 2. Memory and external storage

**AI:** Nếu file khoảng 1 GB nhưng chỉ có 256 MB RAM và các dòng cùng campaign nằm rải rác, nên xử lý thế nào?

**Me:** Đọc theo batch, kiểu sliding window?

**AI:** Batching là đúng hướng, nhưng không cần các cửa sổ chồng lấn. Có thể đọc từng record và chỉ giữ aggregation map. Bộ nhớ dành cho input được giới hạn, nhưng state vẫn tăng theo số campaign phân biệt. Nếu state không vừa RAM thì sao?

**Me:** Nếu không đủ RAM thì dùng bộ nhớ ngoài để ghi tạm. Nếu đã ghi ra file tạm thì tại sao vẫn phải đảm bảo từng partition vừa RAM?

**AI:** Có hai cách khác nhau. Với hash partitioning, ghi các record ra nhiều file rồi aggregate từng partition trong RAM, nên partition quá lớn có thể phải chia tiếp. Với disk-backed aggregation, ví dụ SQLite, có thể lưu trực tiếp state của từng campaign trên đĩa và không cần điều kiện đó.

SQLite phải trả chi phí cập nhật và transaction; có thể aggregate một batch trong RAM rồi UPSERT các partial totals trong cùng một transaction để giảm số lần ghi và commit. Hash partitioning tránh cập nhật ngẫu nhiên từng record nhưng cần thêm lượt đọc/ghi và dung lượng tạm.

Với state vừa RAM, streaming + HashMap đơn giản hơn cả hai. Chi phí kỳ vọng là O(N) cho aggregation và O(K) cho state, với N là số record và K là số campaign phân biệt.

## 3. Aggregation and numerical correctness

**AI:** Nếu một campaign xuất hiện ở hai batch, có thể lấy trung bình CTR của hai batch không?

**Me:** Không. Cứ giữ clicks và impressions rồi tính ở bước cuối. Phải có thông tin để tính theo trọng số.

**AI:** Đúng. CPA cũng phải tính từ tổng spend và conversions. Bốn tổng có thể merge giữa các batch; không cần giữ tỷ lệ trung gian.

**AI:** Nếu muốn so sánh hai tỷ lệ mà không thực hiện phép chia hay sử dụng float thì sao?

**Me:** Không chia thì nhân chéo. Ví dụ 1/3 và 3/9 thì so 1 × 9 với 3 × 3.

**AI:** Với mẫu số dương, so a/b với c/d tương đương so a × d với c × b. Implementation dùng `Decimal` cho spend và `Fraction` cho ranking; chỉ làm tròn khi xuất CSV. Đổi lại, exact arithmetic tốn thêm chi phí tính toán. Integer cents cũng là một lựa chọn nếu dữ liệu được bảo đảm chỉ có độ chính xác đến cent. Với `Decimal`, implementation dùng context 50 chữ số và báo lỗi nếu phép cộng không chính xác, thay vì âm thầm làm tròn.

## 4. Top-K selection

**AI:** Nếu có một triệu campaign nhưng chỉ cần Top 10 thì có nhất thiết phải sort toàn bộ không?

**Me:** Có thể duyệt mảng, chỉ giữ 10 ứng viên tốt nhất. Vì 10 là cố định nên vẫn là O(K).

**AI:** Đúng. Một mảng ứng viên có chi phí O(KT), heap có O(K log T), với T là số phần tử cần lấy. Khi T = 10, cả hai đều tuyến tính theo K theo mô hình chi phí thông thường. Full sort cũng hợp lý nếu K nhỏ. Implementation hiện tại dùng `heapq.nsmallest` và campaign ID để xử lý đồng hạng một cách nhất quán.

**AI:** Có thể loại một campaign sớm nếu CTR hiện tại của nó rất thấp không?

**Me:** Về lý thuyết thì không. Dữ liệu nằm rải rác, không tập trung theo campaign, nên chưa biết các record còn lại sẽ thay đổi kết quả thế nào.

**AI:** Chính xác. Nếu không biết cận trên của phần dữ liệu chưa đọc hoặc thời điểm một campaign kết thúc, không thể loại bỏ state dựa trên CTR tạm thời mà vẫn đảm bảo kết quả chính xác.

## 5. Recovery and checkpointing

**AI:** Nếu xử lý file 100 GB bằng SQLite và chương trình crash sau 80 GB, làm sao tiếp tục mà không cộng dữ liệu hai lần?

**Me:** Lưu checkpoint theo batch. Có thể tự đánh index cho batch; xong batch nào thì lưu checkpoint batch đó. Nếu mất điện giữa batch thì chạy lại batch chưa hoàn thành. Checkpoint từng record sẽ tăng I/O quá nhiều.

**AI:** Cần commit aggregation state và checkpoint trong cùng một transaction. Nếu state đã commit nhưng checkpoint chưa cập nhật, batch có thể bị cộng lại khi restart. Invariant là state đã commit phải bằng tổng của tất cả batch đến checkpoint tương ứng.

**Me:** Có thể lưu số dòng để đọc tiếp không? Hoặc tại sao không tách file?

**AI:** CSV có record dài ngắn khác nhau nên chỉ lưu số dòng có thể vẫn phải scan phần đầu file. Có thể lưu offset tại ranh giới record hợp lệ, chú ý quoted multiline fields và buffering. Tách thành chunk cũng được, giúp retry và xử lý song song độc lập, nhưng cần thêm I/O và dung lượng đĩa.

Checkpointing có lợi cho job dài cần resumability. Với CLI chạy ngắn trên input không đổi, chạy lại từ đầu là phương án đơn giản hơn. Checkpointing không được triển khai trong bản hiện tại.

## 6. Parallel aggregation and load balancing

**AI:** Nếu chia CSV cho tám worker, mỗi worker lấy Top 10 riêng rồi merge 80 ứng viên thì có đảm bảo đúng không?

**Me:** Nếu tính thì phải có trọng số. Vẫn cần giữ tử số và mẫu số để tổng hợp.

**AI:** Còn một vấn đề: campaign đứng ngoài Top 10 ở mọi worker vẫn có thể lọt vào Top 10 toàn cục sau khi gộp. Nếu chỉ trả local Top 10 thì state đó đã bị loại mất. Phải merge đầy đủ partial totals của cùng campaign trước khi ranking.

Nếu phân phối theo `hash(campaign_id) % W` để mỗi campaign chỉ thuộc một worker, local Top 10 mới có thể merge chính xác với cùng tiêu chí và tie-break.

**Me:** Khá giống 25 Horses Puzzle, bài toán tìm 3 con ngựa nhanh nhất trong 25 con, mỗi lượt đua tối đa 5 con.

**AI:** Cùng nguyên lý loại trừ theo thứ hạng. Một campaign đứng thứ 11 trong partition đã có ít nhất 10 campaign tốt hơn nó. Nếu các local rankings đã được sort, có cần duyệt hết 80 ứng viên không?

**Me:** Lấy các phần tử đầu của mỗi danh sách ra so sánh. Khi lấy một phần tử thì đưa phần tử tiếp theo của danh sách đó vào để so sánh tiếp.

**AI:** Đó là k-way merge. Chỉ cần giữ head của mỗi danh sách; heap cho phép lấy Top T với O(W + T log W) thời gian và O(W) bộ nhớ phụ.

**AI:** Nhưng nếu một campaign chiếm 70% dữ liệu thì phân phối theo campaign sẽ mất cân bằng. Có cách nào khác không?

**Me:** Trong các bài HPC thường chia theo batch có kích thước tương đương thay vì chia theo campaign để tránh lệch tải.

**AI:** Có thể chia theo số record, aggregate cục bộ rồi merge partial totals theo campaign. Cách này phân tán công việc của campaign lớn cho nhiều worker. Nếu số campaign gần bằng số record, local aggregation gần như không giảm dữ liệu trung gian. Khi đó bottleneck có thể chuyển sang shuffle và reduce.

**Me:** Khi đó lượng thông tin phase 2 phải xử lý sẽ khá lớn.

**AI:** Có thể kết hợp local combining với hash-based redistribution để nhiều reducer merge song song. Sau khi mỗi campaign có final totals ở một reducer duy nhất, mới lấy local Top 10 và merge kết quả.

Chi phí là serialization, dữ liệu trung gian, state có thể trùng giữa các worker và merge overhead. Với Python thuần CPU-bound trên CPython có GIL, multiprocessing có thể hữu ích hơn multithreading. Tuy nhiên, thêm worker không giúp nhiều nếu disk I/O đã là giới hạn. Bản hiện tại không triển khai parallelism.

## 7. Profiling and optimization

**AI:** Nếu chưa biết bottleneck nằm ở đọc file, CSV parsing hay aggregation thì nên đo thế nào?

**Me:** Đo timer ở từng bước, dùng logging.

**AI:** Có thể benchmark riêng raw read, read + parse, read + parse + aggregate, rồi full pipeline. Chênh lệch là ước lượng, cần kiểm soát page cache và overhead của phép đo. Logging từng record có thể trở thành bottleneck mới.

Nếu disk I/O đã bão hòa thì tăng CPU worker chưa chắc có ích. Nếu CPU là giới hạn và cần giảm runtime, mới cân nhắc tối ưu parser hoặc multiprocessing. Bản nộp ghi nhận end-to-end runtime và peak RSS; chưa có kết quả profiling từng stage.

## 8. Final review and verification

**Me:** Review lại yêu cầu và thiết kế hiện tại, xem cần hoàn thiện những gì trước khi nộp.

**AI:** Giữ single-process streaming với HashMap và exact ranking. Rà schema, output format, mẫu số bằng 0, malformed records, tie-breaking, unit tests và benchmark. Không thêm SQLite, parallel processing hay checkpoint nếu workload chưa chứng minh nhu cầu. Cần chạy dataset chính thức thay cho benchmark synthetic và kiểm chứng hai bảng kết quả bằng reference implementation.

I ran the nine unit tests and official benchmark locally. AI prepared a separate reference verifier using integer cents and full sorting. I ran it against the official dataset and both generated CSV files. The verifier reported:

```text
PASS top10_ctr.csv: 10 rows, all columns and ordering match
PASS top10_cpa.csv: 10 rows, all columns and ordering match
Reference aggregation: 26,843,544 rows, 50 campaigns
```

## 9. Measured outcome and design decision

| Metric                 |                Result |
| ---------------------- | --------------------: |
| Input size             |   1,043,304,870 bytes |
| Records processed      |            26,843,544 |
| Distinct campaigns     |                    50 |
| Rejected records       |                     0 |
| Elapsed time           |              43.366 s |
| Peak RSS               |             14.00 MiB |
| Unit tests             |              9 passed |
| Reference verification | Both CSV files passed |

Environment: Python 3.10.12, Linux x86-64, Intel Core i5-13400.

The ten CTR output rows all display `0.0275` to four decimal places, but their exact ratios, recalculated from exported clicks and impressions, are distinct and strictly decreasing. Ranking is therefore performed before display rounding.

**Final design decision:** Retain the single-process, in-memory solution. For the measured workload, 50 distinct campaigns, 14 MiB peak RSS and a successful reference verification do not justify the additional complexity of disk-backed state or parallel execution. This does not establish that the implementation is the fastest possible solution.

Potential enhancements discussed during the review:

| Condition                                       | Enhancement                                             | Trade-off                                           |
| ----------------------------------------------- | ------------------------------------------------------- | --------------------------------------------------- |
| State exceeds RAM                               | Disk-backed aggregation or hash partitioning            | Disk I/O, temporary storage and recovery complexity |
| CPU-bound workload with stricter runtime target | Process-based local aggregation                         | Serialization, duplicated state and merge overhead  |
| Skewed parallel workload                        | Input chunking, local combining and hash redistribution | Intermediate transfer and reduce cost               |
| Long job requiring recovery                     | Atomic batch checkpoint with persistent state           | Transaction overhead and input-position management  |

These are design alternatives, not features of the current CLI. See `README.md`, `benchmarks/official.txt` and `benchmarks/verification.txt` for the implementation and measured results.
