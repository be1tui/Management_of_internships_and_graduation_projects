BÁO CÁO PHÂN TÍCH VÀ THIẾT KẾ HỆ THỐNG

**HỆ THỐNG QUẢN LÝ\
THỰC TẬP VÀ\
ĐỒ ÁN TỐT NGHIỆP**

**PHÂN TÍCH NGHIỆP VỤ • THIẾT KẾ CƠ SỞ DỮ LIỆU • KIẾN TRÚC • API • TRIỂN KHAI**

  -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Định hướng học phần** 01 học phần tích hợp 12 tín chỉ: Thực tập 4 tín chỉ (40%) và Đồ án tốt nghiệp 8 tín chỉ (60%). GVHD đánh giá 40% điểm đồ án, hội đồng đánh giá 60% (đề xuất có thể cấu hình).
  -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

  -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

  ---------------------------------------------------------------------------------------------------------
  **TRỤ CỘT**                         **GIẢI PHÁP ĐỀ XUẤT**
  ----------------------------------- ---------------------------------------------------------------------
  Backend                             Python 3.12 • FastAPI • SQLAlchemy 2 (sync) • Pydantic v2 • Alembic

  Database                            PostgreSQL • pgAdmin / DBeaver • ERD trên dbdiagram.io / draw.io

  Frontend                            React + Vite + TypeScript • Tailwind • shadcn/ui hoặc Ant Design

  Triển khai                          Docker Compose • Git/GitHub • Postman • Pytest

  Tài liệu & file                     CV, DOCX, PDF, bảng điểm Excel • MinIO/S3 hoặc storage riêng
  ---------------------------------------------------------------------------------------------------------

Bản đặc tả triển khai -- phiên bản 1.2 \| Đồng bộ nghiệp vụ -- database -- API -- phân quyền \| 13/11/2026

# TÓM TẮT ĐIỀU HÀNH

Tài liệu mô tả một nền tảng tập trung quản lý trọn vòng đời học phần Thực tập và Đồ án tốt nghiệp: mở học phần, xác định điều kiện học tập, công bố vị trí thực tập, xác nhận nơi tiếp nhận, quản lý đề tài cá nhân, theo dõi tiến độ hàng tuần, chấm điểm, bảo vệ, công bố kết quả và phúc khảo. Cấu trúc ưu tiên thực tiễn triển khai ở trường đại học Việt Nam, nhưng các tỷ trọng và điều kiện chấm điểm được thiết kế cấu hình thay vì cố định trong mã nguồn.

Điểm cốt lõi: doanh nghiệp có quan hệ liên kết đã được trường xác thực mới được cấp tài khoản để đăng tin tuyển thực tập sinh và xem CV ứng viên ứng tuyển vào tin của mình. Sinh viên tự tìm doanh nghiệp theo luồng tách biệt: khai thông tin, đính kèm chứng cứ tiếp nhận, chờ khoa/trường thẩm định trước khi công nhận địa điểm. Trong kỳ thực tập, hệ thống không yêu cầu báo cáo tuần. Khi kết thúc, sinh viên nộp báo cáo, minh chứng và phiếu đánh giá của doanh nghiệp để nhà trường kiểm tra và tổng hợp điểm.

Đối với đồ án, mỗi sinh viên chỉ có một đề tài đang có hiệu lực trong một đợt. Sinh viên tự đề xuất tên đề tài, bản Word mô tả chức năng/phạm vi hoặc chọn từ danh mục; nếu chưa có đề tài, GVHD gợi ý/giao sau khi thống nhất. Sau duyệt, mỗi tuần sinh viên gửi báo cáo có bằng chứng (tệp hoặc liên kết GitHub). GVHD duyệt, nhận xét, yêu cầu sửa hoặc đánh dấu chậm. Đồ án cuối kỳ được GVHD chấm và hội đồng chấm độc lập trước khi tính điểm thành phần và toàn học phần.

## Phạm vi và quyết định thiết kế quan trọng

-   Phạm vi phiên bản đầu: một trường, nhiều khoa/ngành/lớp, nhiều học kỳ và đợt học phần; một sinh viên có thể học lại ở đợt khác, nhưng không có hai hồ sơ đang hiệu lực trong cùng đợt.

-   Cần cơ chế duyệt nhiều cấp, lưu lịch sử trạng thái, phân quyền theo đối tượng và khóa điểm để tránh sửa ngược dữ liệu sau công bố.

-   Dùng backend Python 3.12 + FastAPI, SQLAlchemy 2 sync theo request, Pydantic v2; React TypeScript; PostgreSQL, Alembic, Docker Compose.

-   Điểm đồ án nội bộ đề xuất 40% GVHD + 60% hội đồng. Có thể chỉnh chính sách theo khóa/học kỳ, ghi snapshot để kết quả cũ không bị tính lại khi đổi cấu hình.

## Quy ước tài liệu

  ------------------------------------------------------------------------------------------
  **KÝ HIỆU**                         **DIỄN GIẢI**
  ----------------------------------- ------------------------------------------------------
  TT                                  Thực tập

  ĐATN                                Đồ án tốt nghiệp

  GVHD                                Giảng viên hướng dẫn

  HĐ                                  Hội đồng bảo vệ

  Khoa/QLĐT                           Đơn vị phụ trách học phần / Phòng quản lý đào tạo

  MVP                                 Phạm vi cần có cho bản đồ án chạy được

  BR / UC / NFR                       Quy tắc nghiệp vụ / Use case / Yêu cầu phi chức năng

  GVPB                                Giảng Viên Phản Biện
  ------------------------------------------------------------------------------------------

# MỤC LỤC NỘI DUNG

01\. Tổng quan, mục tiêu và phạm vi 4

02\. Vai trò, phân quyền và quản lý tài khoản 5

03\. Cấu trúc học phần và chính sách điểm 10

04\. Quy trình nghiệp vụ thực tập 12

05\. Quy trình nghiệp vụ đồ án tốt nghiệp 15

06\. Quy tắc nghiệp vụ và ràng buộc 17

07\. Danh mục use case và điều kiện nghiệm thu 18

08\. Mô hình trạng thái và các ngoại lệ 20

09\. Kiến trúc hệ thống và công nghệ 22

10\. Thiết kế cơ sở dữ liệu & ERD 24

11\. Thiết kế API REST và payload 30

12\. Giao diện và trải nghiệm người dùng 34

13\. Tài liệu, file, GitHub, xuất nhập 35

14\. Bảo mật, quyền riêng tư và nhật ký 36

15\. Phi chức năng và vận hành 38

16\. Kiểm thử và tiêu chí chấp nhận 39

17\. Kế hoạch phát triển, MVP và mở rộng 41

18\. Rủi ro và quyết định cần xác nhận 42

19\. Kết luận và danh mục tham khảo 43

Phụ lục A--D. Biểu mẫu, SQL, mã giả và checklist (bản gốc) 44--46\
Phụ lục E--I. Quyết định V1.2; từ điển dữ liệu 57 bảng; API; quyền; kiểm thử Phần bổ sung

  ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Lưu ý phương pháp** Các điều kiện học phần, ngưỡng đạt, lịch hội đồng và quyền phúc khảo trong báo cáo là phương án thiết kế đề xuất, không mặc nhiên là quy chế của mọi trường. Khi triển khai cần hiệu chỉnh theo quy định đào tạo đang áp dụng.
  ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

  ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

# 01. TỔNG QUAN, MỤC TIÊU VÀ PHẠM VI

## 1.1. Hiện trạng và bài toán

Trong cách quản lý phân tán, thông tin tuyển thực tập nằm ở email/nhóm lớp; phiếu tiếp nhận và CV lưu rải rác; đề tài được duyệt thủ công; tiến độ tuần phân tán trên Google Drive/GitHub; điểm từ doanh nghiệp, GVHD và hội đồng được nhập vào Excel. Điều này gây khó xác định phiên bản đúng, khó theo vết chỉnh sửa và chậm tổng hợp kết quả cuối kỳ.

## 1.2. Mục tiêu

-   Tập trung hóa hồ sơ học phần, sinh viên, doanh nghiệp, đợt thực tập và đồ án theo học kỳ.

-   Minh bạch quy trình đăng tuyển → nộp CV → chọn ứng viên → xác nhận nơi thực tập; hoặc sinh viên tự khai doanh nghiệp và xin duyệt.

-   Rút gọn thực tập thành một lần nộp hồ sơ hoàn thành cuối đợt; không phát sinh nghĩa vụ báo cáo tiến độ giữa kỳ.

-   Chuẩn hóa vòng đời đề tài cá nhân, báo cáo tuần, phản hồi của GVHD và minh chứng có thể truy vết.

-   Tổng hợp bảng điểm tự động, kiểm tra ngưỡng đạt, cho phép khóa/công bố/phúc khảo có lịch sử.

-   Hỗ trợ dashboard cho khoa, đào tạo, GVHD, hội đồng và doanh nghiệp theo đúng phạm vi truy cập.

## 1.3. Trong phạm vi và ngoài phạm vi

  ------------------------------------------------------------------------------------------------------------------------
  **TRONG PHẠM VI (V1)**                                        **KHÔNG BẮT BUỘC CHO MVP**
  ------------------------------------------------------------- ----------------------------------------------------------
  Quản lý tài khoản, lớp, khoa, đợt học phần, hồ sơ sinh viên   Đồng bộ hai chiều với mọi hệ SIS/SSO đại học

  Đăng tuyển, CV, xét duyệt tuyển dụng, đơn vị tự tìm           Cổng tuyển dụng công khai toàn quốc cho DN chưa liên kết

  Quản lý thực tập cuối kỳ và phiếu chấm DN                     Chấm công GPS, nhật ký/báo cáo thực tập hàng tuần

  Đề tài cá nhân, GVHD, tiến độ tuần, sửa bài                   AI tự động đánh giá chất lượng học thuật

  Hội đồng, nhập điểm, công bố, phúc khảo                       Trực tuyến hóa toàn bộ phiên bảo vệ có giám sát video

  Thông báo, dashboard, xuất Excel/PDF                          Chữ ký số pháp lý tích hợp CA ngay trong MVP
  ------------------------------------------------------------------------------------------------------------------------

## 1.4. Mô hình đơn vị tổ chức

Trường → Khoa/Viện → Ngành/Chương trình → Lớp → Sinh viên. Năm học/học kỳ → Đợt học phần → Đăng ký học phần → hai thành phần TT và ĐATN. Dữ liệu lịch sử được gắn đợt để hỗ trợ học lại, lưu điểm qua nhiều khóa và đánh giá chất lượng theo thời gian.

# 02. VAI TRÒ, PHÂN QUYỀN VÀ QUẢN LÝ TÀI KHOẢN

## 2.1. Phân loại người dùng

  ---------------------------------------------------------------------------------------------------------------------------------
  **VAI TRÒ**                           **PHẠM VI TRÁCH NHIỆM**
  ------------------------------------- -------------------------------------------------------------------------------------------
  Quản trị hệ thống                     Cấu hình hệ thống, tài khoản, sao lưu, giám sát, Log, phân quyền.

  Phòng đào tạo/khảo thí                Mở đợt, đồng bộ điều kiện, quản trị chính sách điểm, khóa/công bố bảng điểm, phúc khảo.

  Quản lý khoa / điều phối viên         Duyệt doanh nghiệp tự tìm, duyệt đề tài, phân GVHD, tạo hội đồng, đối soát hồ sơ.

  Giảng viên hướng dẫn                  Gợi ý/duyệt chuyên môn đề tài, thiết lập kế hoạch, nhận xét tuần, chấm điểm GVHD.

  Thành viên/chủ tịch/thư ký hội đồng   Xem hồ sơ được phân, chấm rubric, xác nhận biên bản, xử lý phiên bảo vệ.

  Sinh viên                             Xem tin, ứng tuyển, nộp CV, xin duyệt DN, nộp báo cáo TT, đề tài, tiến độ tuần và bảo vệ.

  Đại diện doanh nghiệp liên kết        Đăng tin, lọc hồ sơ ứng viên đúng tin, duyệt ứng viên, xác nhận/chấm thực tập.

  Giảng viên phản biện                  Đọc đề tài, phản biện hồ sơ trước khi hội đồng cho bảo vệ.
  ---------------------------------------------------------------------------------------------------------------------------------

## 2.2. Ma trận phân quyền trọng điểm

  --------------------------------------------------------------------------------------------------
  **CHỨC NĂNG**                 **SV**     **DN**     **GVHD**   **KHOA**   **ĐÀO TẠO**   **HĐ**
  ----------------------------- ---------- ---------- ---------- ---------- ------------- ----------
  Đăng tin / xem CV ứng tuyển   --         C          --         R          --            --

  Tự khai DN ngoài hệ thống     C          --         --         A          R             --

  Nộp hồ sơ TT cuối kỳ          C          E\*        R          A          R             --

  Đề xuất/giao/duyệt đề tài     C          --         E          A          R             --

  Báo cáo và phản hồi tuần      C          --         A          R          --            --

  Chấm GVHD                     R          --         C          R          R             --

  Chấm hội đồng                 R          --         R          A          R             C

  Khóa/công bố điểm             R          --         R          E          A             R
  --------------------------------------------------------------------------------------------------

Quy ước: C = tạo/chấm theo vai trò; E = cung cấp chứng cứ / đề xuất; A = phê duyệt chính; R = xem có giới hạn; "--" = không truy cập. Dấu \*: DN có thể gửi phiếu điểm qua tài khoản đối tác; DN tự tìm không có tài khoản sẽ dùng phiếu có xác thực thủ công. Quyền thực tế phải kiểm tra ở cấp bản ghi (object-level), không chỉ theo menu.

## 2.3. Nguyên tắc cấp tài khoản doanh nghiệp

Tài khoản doanh nghiệp chỉ được kích hoạt khi enterprise_partnerships.status=ACTIVE và đã qua bước kiểm chứng pháp nhân/đầu mối liên hệ. Doanh nghiệp chưa liên kết vẫn có thể là nơi thực tập được nhà trường công nhận qua external_company_requests nhưng mặc định không được đăng nhập, đăng tuyển hoặc xem danh sách CV. Khi trường ký liên kết về sau mới mở luồng mời tài khoản.

## 2.4. Quy trình tạo, kích hoạt và quản lý vòng đời tài khoản

Hệ thống không cho tự đăng ký tài khoản công khai. Nguồn tài khoản là danh sách học vụ/nhân sự đã xác thực hoặc doanh nghiệp có hợp tác còn hiệu lực. Mỗi người dùng có một users.id; nhiều quyền có thể gán qua user_roles nhưng từng hành động vẫn phải kiểm tra phạm vi khoa, doanh nghiệp hoặc hồ sơ thuộc sở hữu.

  ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **ĐỐI TƯỢNG**               **CÁCH CẤP TÀI KHOẢN**                                                                              **ĐIỀU KIỆN KÍCH HOẠT / THU HỒI**
  --------------------------- --------------------------------------------------------------------------------------------------- --------------------------------------------------------------------------------------------------------------------------------------
  Sinh viên                   Phòng đào tạo import/đồng bộ mã sinh viên, email trường, lớp/ngành. Gửi thư đặt mật khẩu lần đầu.   Mã sinh viên tồn tại và có định danh hợp lệ; không cho sinh viên tự gán vai trò. Khi thôi học: SUSPENDED, giữ lịch sử học phần.

  GVHD, phản biện, hội đồng   Nhập từ danh sách giảng viên/nhân sự; quản lý khoa phân quyền theo đợt.                             Mã cán bộ hợp lệ; quyền hội đồng chỉ hiệu lực với lịch được giao; nhân sự nghỉ việc thì thu hồi quyền.

  Đào tạo, khoa, quản trị     Do quản trị có thẩm quyền tạo và gửi lời mời kích hoạt.                                             Đăng nhập được theo vai trò được cấp; thay quyền phải lưu audit và vô hiệu hóa phiên có đặc quyền cũ.

  Đại diện DN liên kết        Trường xác minh hợp đồng, enterprise_partnerships ACTIVE rồi mời người đại diện qua email.          Chỉ doanh nghiệp đã liên kết; khi đình chỉ/hết hiệu lực: chặn đăng tin mới, quyền truy cập theo chính sách, không xóa lịch sử tuyển.

  DN sinh viên tự tìm         Chỉ được lưu trong hồ sơ internship/external_company_requests để trường thẩm định.                  Không tạo tài khoản tự động, không được xem CV hoặc đăng tuyển nếu chưa trở thành đối tác có liên kết.
  ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

Trạng thái users.status: INVITED (chờ đặt mật khẩu) → ACTIVE; có thể chuyển SUSPENDED/LOCKED/DISABLED. LOCKED là khóa tạm do xác thực sai; SUSPENDED/DISABLED cần quyết định của quản trị. Mỗi lần đổi trạng thái phải có lý do, actor_id, thời điểm; không xóa tài khoản còn liên kết hồ sơ học vụ, điểm hoặc quyết định.

## 2.5. Đăng nhập hệ thống (UC-37)

Mục tiêu: xác thực danh tính và đưa người dùng đến đúng không gian làm việc, bảo đảm một người chỉ thấy dữ liệu thuộc phạm vi được phân quyền. Giao diện gồm: ô "Email hoặc mã tài khoản", mật khẩu, nút hiện/ẩn mật khẩu, Đăng nhập, Quên mật khẩu; cảnh báo lỗi truy cập dễ hiểu nhưng không tiết lộ tài khoản có tồn tại hay không.

1\. Người dùng nhập email công vụ/email trường hoặc mã định danh (mã SV/mã cán bộ đã chuẩn hóa); giao diện React Hook Form + Zod kiểm tra trường bắt buộc.

2\. FastAPI POST /api/v1/auth/login nhận identifier và password qua HTTPS; chuẩn hóa email/mã, tìm users, kiểm tra hash Argon2id và trạng thái tài khoản.

3\. Nếu không hợp lệ: trả lỗi xác thực chung (401), theo dõi số lần sai trên tài khoản + IP, áp dụng giới hạn tần suất và khóa tạm có thời hạn; không nói "email không tồn tại".

4\. Nếu hợp lệ: tạo bản ghi auth_sessions; cấp access JWT ngắn hạn, refresh token ngẫu nhiên lưu dưới dạng hash và đặt trong cookie HttpOnly, Secure, SameSite phù hợp; không lưu token trong localStorage.

5\. Frontend tải GET /api/v1/me để lấy profile và quyền khả dụng; nếu chỉ có một vai trò chuyển tới dashboard, nếu nhiều vai trò cho chọn ngữ cảnh đang thao tác nhưng không cho tự nâng quyền.

6\. Tất cả API nghiệp vụ kiểm tra JWT + quyền ở server; doanh nghiệp chỉ được xem CV của ứng viên ứng tuyển vào tin do doanh nghiệp đó quản lý; người dùng đăng xuất có thể thu hồi phiên.

  ----------------------------------------------------------------------------------------------------------------------------------------------------
  **MÃ**     **TÌNH HUỐNG**                          **HÀNH VI HỆ THỐNG**
  ---------- --------------------------------------- -------------------------------------------------------------------------------------------------
  LOGIN-01   Đúng mật khẩu, tài khoản ACTIVE         200, tạo phiên; trả dữ liệu quyền đã cấp; điều hướng đúng dashboard.

  LOGIN-02   Sai mật khẩu/không tìm thấy định danh   401 với thông báo chung "Thông tin đăng nhập không hợp lệ"; không xác nhận danh tính.

  LOGIN-03   Tài khoản chưa kích hoạt                Không đăng nhập; hỗ trợ gửi lại thư mời theo quy trình có kiểm soát.

  LOGIN-04   DN mất điều kiện liên kết               Không cho hành động cần liên kết ACTIVE; xem xét thu hồi phiên/role đại diện DN.

  LOGIN-05   JWT hết hạn hoặc refresh hết hạn        401; frontend thử refresh đúng một lần nếu còn phiên, nếu không chuyển đến đăng nhập.

  LOGIN-06   Tài khoản đa vai trò                    Hiển thị vai trò đang dùng; server luôn dùng quyền thực tế từ DB, không tin role gửi từ client.
  ----------------------------------------------------------------------------------------------------------------------------------------------------

## 2.6. Hồ sơ cá nhân và cập nhật thông tin (UC-38)

Hồ sơ cá nhân là phần riêng tư của tài khoản đăng nhập, tách rõ dữ liệu định danh học vụ do trường quản lý và dữ liệu liên hệ/nguyện vọng do người dùng tự cập nhật. Trang "Hồ sơ của tôi" có các thẻ: Thông tin cơ bản; Học vụ hoặc đơn vị công tác; Liên hệ & bảo mật; Cài đặt thông báo; Lịch sử phiên đăng nhập.

  -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **VAI TRÒ**                 **CHỈ XEM (KHÔNG SỬA TRỰC TIẾP)**                                                                                         **ĐƯỢC CHỦ ĐỘNG CHỈNH SỬA**
  --------------------------- ------------------------------------------------------------------------------------------------------------------------- -----------------------------------------------------------------------------------------------------------------------------------
  Sinh viên                   Mã SV, họ tên chính thức, khoa, ngành, lớp, khóa, trạng thái đăng ký học phần, điểm; thay đổi cần xác minh bởi đào tạo.   Ảnh đại diện (tùy chọn), điện thoại, email liên hệ phụ, địa chỉ liên hệ, giới thiệu bản thân, kỹ năng; CV quản lý ở module riêng.

  Giảng viên / cán bộ         Mã cán bộ, đơn vị công tác, chức danh chính thức, phân công GVHD/hội đồng, vai trò.                                       Số điện thoại liên hệ, ảnh, mô tả chuyên môn, lĩnh vực hướng dẫn, lịch nhận thông báo.

  Đại diện doanh nghiệp       Pháp nhân, mã số thuế, hiệu lực liên kết, quyền thành viên doanh nghiệp.                                                  Họ tên liên hệ, số điện thoại, chức vụ trong DN (nếu được ủy quyền), ảnh; thông tin pháp nhân gửi đề nghị trường duyệt.

  Quản trị / đào tạo / khoa   Không được tự ý sửa lịch sử điểm, quyền hoặc thông tin học vụ chỉ vì đang sửa hồ sơ.                                      Thông tin liên lạc cá nhân, cấu hình nhận thông báo; thay đổi quyền do giao diện quản trị riêng.
  -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

1\. Người dùng truy cập GET /api/v1/me; server trả trường public của bản thân, danh sách field_editable và role scopes, không trả password_hash hoặc dữ liệu nhạy cảm của người khác.

2\. Người dùng sửa các trường được phép, kiểm tra định dạng điện thoại/giới hạn độ dài, rồi PATCH /api/v1/me; server chỉ cho cập nhật các field whitelist, không nhận role, student_id hay enterprise_id.

3\. Đổi email dùng luồng xác minh địa chỉ mới qua link một lần; chỉ đổi users.email sau xác minh; thông báo về email cũ để phòng trường hợp bị chiếm quyền.

4\. Ảnh đại diện được kiểm tra loại file, dung lượng, quét an toàn và gắn files.owner_id; tránh lưu base64 trực tiếp trong PostgreSQL.

5\. Ghi audit trước/sau cho thay đổi nhạy cảm; chỉ cho xem lịch sử hoạt động do chính người dùng thực hiện, ẩn bí mật và thông tin IP nếu không cần thiết.

Quy tắc riêng: dữ liệu hồ sơ sinh viên chỉ có một nguồn chính thức là student_profiles; không cho tự sửa điểm, lớp, mã sinh viên. Dữ liệu cán bộ nằm tại staff_profiles; quan hệ doanh nghiệp nằm tại enterprise_members/enterprises. Có thể lưu tùy chọn giao diện tại user_settings, tránh tạo một bảng hồ sơ mới trùng lặp các dữ liệu nghiệp vụ.

## 2.7. Quên mật khẩu và đặt lại qua email (UC-39)

Đối tượng sử dụng: tài khoản đã có email xác minh và được hệ thống cấp hợp lệ. Không dùng "quên mật khẩu" để tạo tài khoản doanh nghiệp ngoài liên kết, cũng không mở tự đăng ký công khai. Reset mật khẩu và lời mời kích hoạt là hai mục đích token riêng biệt.

1\. Tại /forgot-password, người dùng điền email hoặc mã tài khoản. POST /api/v1/auth/forgot-password luôn trả phản hồi chung "Nếu thông tin hợp lệ, hướng dẫn đã được gửi" để chống dò tài khoản.

2\. Với tài khoản đủ điều kiện, backend tạo token ngẫu nhiên CSPRNG (ít nhất 32 byte), lưu SHA-256 token + purpose=RESET_PASSWORD, created_at, expires_at, used_at; thời hạn gợi ý 20 phút.

3\. Hệ thống gửi email có liên kết HTTPS /reset-password?token=\... qua SMTP/Resend. Không đưa token vào log, analytics, URL bên thứ ba, email phản hồi API hoặc database dưới dạng thuần.

4\. Người dùng mở link và nhập mật khẩu mới + xác nhận; trình duyệt không tự gửi mật khẩu cũ; POST /api/v1/auth/reset-password kiểm tra token tồn tại, chưa hết hạn, chưa dùng, purpose đúng, user còn đủ điều kiện.

5\. Backend hash mật khẩu mới bằng Argon2id; đánh dấu token used_at bằng giao dịch nguyên tử; cập nhật password_changed_at; vô hiệu hóa mọi phiên refresh hiện hành và các token RESET_PASSWORD còn lại.

6\. Gửi email thông báo "Mật khẩu đã được thay đổi" (không chứa mật khẩu); chuyển về màn hình đăng nhập, yêu cầu tạo phiên mới.

  ----------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **TRƯỜNG HỢP NGOẠI LỆ**                           **CÁCH XỬ LÝ AN TOÀN**
  ------------------------------------------------- --------------------------------------------------------------------------------------------------------------------
  Email không tồn tại / chưa có quyền đăng nhập     Phản hồi giống tài khoản tồn tại; tránh lộ danh sách sinh viên, cán bộ, doanh nghiệp.

  Token hết hạn hoặc đã sử dụng                     Không đổi mật khẩu; thông báo link không còn hiệu lực, cho gửi lại yêu cầu mới.

  Click lại cùng token ở hai thiết bị               Chỉ một giao dịch reset thành công; giao dịch còn lại bị từ chối.

  Gửi email bị lỗi / bị chặn                        Không để lộ tài khoản qua API; theo dõi job, cho yêu cầu gửi lại sau cooldown.

  Tài khoản SUSPENDED/DISABLED                      Không tự mở khóa hoặc tái kích hoạt chỉ vì reset mật khẩu; cần quản trị xử lý.

  Email học vụ đã mất quyền truy cập                Quy trình xác minh thủ công với phòng đào tạo/quản trị theo chính sách; không chuyển email bằng thông tin dễ đoán.

  Thay đổi password nhưng token cũ còn trong mail   Token cũ bị vô hiệu hóa; toàn bộ refresh session cũ bị thu hồi.
  ----------------------------------------------------------------------------------------------------------------------------------------------------------------------

## 2.8. Đổi mật khẩu, đăng xuất và quản lý phiên (UC-40)

Tại "Bảo mật tài khoản", người dùng đăng nhập có thể đổi mật khẩu bằng mật khẩu hiện tại + mật khẩu mới + xác nhận. Mật khẩu không cần thay theo chu kỳ cố định khi không có dấu hiệu rò rỉ, nhưng phải đổi khi nghi bị lộ. Quy tắc độ dài và mật khẩu yếu cần cấu hình theo tiêu chuẩn nhà trường; đề xuất tối thiểu 12 ký tự, cho dùng mật khẩu dài và kiểm tra danh sách mật khẩu phổ biến/bị lộ.

  --------------------------------------------------------------------------------------------------------------------------------------------------------------
  **CHỨC NĂNG**                      **QUY TẮC ĐỀ XUẤT**
  ---------------------------------- ---------------------------------------------------------------------------------------------------------------------------
  Đổi mật khẩu                       Yêu cầu xác thực lại bằng mật khẩu hiện tại; hash Argon2id; không trả mật khẩu trong API/log; hủy các phiên cũ sau đổi.

  Đăng xuất thiết bị hiện tại        POST /auth/logout thu hồi auth_sessions tương ứng và xóa cookie; không chỉ xóa token phía frontend.

  Đăng xuất tất cả thiết bị          POST /auth/logout-all cập nhật revoked_at cho mọi session; dùng cho nghi ngờ bị lộ tài khoản.

  Xem thiết bị đăng nhập             GET /me/sessions trả trình duyệt, thời gian đăng nhập gần nhất, IP được làm mờ tùy quyền riêng tư; cho thu hồi một phiên.

  Refresh token rotation             Mỗi lần refresh cấp token mới, ghi đè hash; phát hiện token cũ được dùng lại thì thu hồi session và thông báo rủi ro.

  Chính sách cookie                  HttpOnly + Secure + SameSite phù hợp; nếu phụ thuộc cookie, áp dụng CSRF defense cho endpoints nhạy cảm; HTTPS bắt buộc.

  Thay vai trò hoặc khóa tài khoản   Thu hồi session khi quyền bị hạ, kiểm tra quyền ở server cho mọi request; không chỉ ẩn menu.
  --------------------------------------------------------------------------------------------------------------------------------------------------------------

## 2.9. Quy tắc và điều kiện nghiệm thu tài khoản

  ------------------------------------------------------------------------------------------------------------
  **MÃ**   **QUY TẮC NGHIỆP VỤ MỚI**
  -------- ---------------------------------------------------------------------------------------------------
  BR-31    Chỉ quản trị/đào tạo hoặc quy trình mời DN hợp lệ mới tạo tài khoản; không mở self-signup public.

  BR-32    Đăng nhập bằng email/mã định danh và mật khẩu; lỗi chung để không tiết lộ account tồn tại.

  BR-33    users.role không được do frontend sửa; RBAC và object-level permission phải kiểm tại backend.

  BR-34    Chỉ chủ tài khoản được tự cập nhật trường hồ sơ nằm trong danh sách cho phép.

  BR-35    Mã SV, khoa, lớp, điểm, quyền và pháp nhân DN thay đổi theo quy trình có phê duyệt.

  BR-36    Token reset/invitation phải ngẫu nhiên, hash tại DB, một lần, hết hạn và đúng purpose.

  BR-37    Đổi/reset mật khẩu phải thu hồi phiên cũ; khóa tài khoản không thể tự gỡ bằng reset.

  BR-38    Thông tin người dùng và lịch sử đăng nhập phải được lưu vết, không ghi mật khẩu/token vào audit.

  BR-39    Doanh nghiệp tự tìm không có tài khoản mặc định kể cả khi nơi thực tập được khoa công nhận.
  ------------------------------------------------------------------------------------------------------------

Bổ sung use case: UC-37 Đăng nhập và xác thực đa vai trò; UC-38 Xem/cập nhật hồ sơ; UC-39 Quên/đặt lại mật khẩu; UC-40 Đổi mật khẩu, đăng xuất và quản lý phiên; UC-41 Kích hoạt qua lời mời. Các UC được hiện thực qua các API và bảng dữ liệu ở mục 10.8, 11.6, 12.5, 14.5, 16.3.

# 03. CẤU TRÚC HỌC PHẦN VÀ CHÍNH SÁCH ĐIỂM

## 3.1. Mô hình cấu phần

  ---------------------------------------------------------------------------------------------------------------------------------
  **THÀNH PHẦN**            **TÍN CHỈ**       **TỶ TRỌNG ĐIỂM**   **TRÁCH NHIỆM**
  ------------------------- ----------------- ------------------- -----------------------------------------------------------------
  Thực tập (TT)             4                 40%                 Doanh nghiệp đánh giá; nhà trường thẩm định và nhập/duyệt điểm.

  Đồ án tốt nghiệp (ĐATN)   8                 60%                 GVHD đánh giá quá trình và chất lượng; hội đồng chấm bảo vệ.
  ---------------------------------------------------------------------------------------------------------------------------------

  ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Hai con số không đồng nhất** 4/12 và 8/12 tương ứng tỷ lệ tín chỉ 33,33% và 66,67%; KHÔNG được tự suy ra trọng số điểm từ tín chỉ. Yêu cầu đặt riêng trọng số điểm 40% TT và 60% ĐATN, do đó grading_policies phải lưu cả credits và score_weight.
  ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

  ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

## 3.2. Công thức điểm chuẩn đề xuất

  -----------------------------------------------------------------------
  TT = điểm thực tập đã thẩm định (thang 0--10)\
  GVHD = điểm giảng viên hướng dẫn (0--10)\
  HD = trung bình hợp lệ điểm các thành viên hội đồng (0--10)\
  DATN = 0.40 \* GVHD + 0.60 \* HD\
  FINAL = 0.40 \* TT + 0.60 \* DATN\
  = 0.40 \* TT + 0.24 \* GVHD + 0.36 \* HD
  -----------------------------------------------------------------------

  -----------------------------------------------------------------------

Các trọng số là mặc định đề xuất. Trường có thể thay đổi (ví dụ GVHD 30%, hội đồng 70%) bằng cấu hình theo đợt và lưu phiên bản/chụp chính sách khi khóa kết quả. Hệ thống không lấy điểm chưa đủ nguồn làm điểm 0; trạng thái vẫn là "Chưa đủ dữ liệu".

## 3.3. Rubric điểm GVHD và hội đồng

  ------------------------------------------------------------------------------------------------
  **NGUỒN**               **TIÊU CHÍ**                                  **TRỌNG SỐ TRONG NGUỒN**
  ----------------------- --------------------------------------------- --------------------------
  GVHD                    Đúng tiến độ, báo cáo tuần, phản hồi sửa      25%

  GVHD                    Sản phẩm, chức năng, kiểm thử, kỹ thuật       45%

  GVHD                    Báo cáo luận văn, tài liệu, tính khoa học     20%

  GVHD                    Tính chủ động, kỷ luật và đạo đức học thuật   10%

  Hội đồng                Sản phẩm, demo, mức hoàn thành                35%

  Hội đồng                Báo cáo, phương pháp, tính học thuật          25%

  Hội đồng                Trình bày và bảo vệ                           25%

  Hội đồng                Trả lời phản biện / chất lượng giải pháp      15%
  ------------------------------------------------------------------------------------------------

Phiếu thực tập: mặc định trường sử dụng điểm 0--10 doanh nghiệp ký xác nhận, nhà trường kiểm tra tính hợp lệ rồi duyệt. Nếu phiếu dùng tiêu chí 100 điểm, chuyển đổi nhất quán theo mẫu phiếu được công bố trước. Khoa có thể yêu cầu minh chứng công việc, thời lượng và thái độ nhưng không phát sinh nhật ký tuần.

## 3.4. Ví dụ tính điểm và quy tắc làm tròn

  ----------------------------------------------------------------------------------------------------
  **TT**         **GVHD**       **HĐ**         **ĐATN**                 **TỔNG KẾT**
  -------------- -------------- -------------- ------------------------ ------------------------------
  8,0            9,0            7,5            0,4×9 + 0,6×7,5 = 8,10   0,4×8 + 0,6×8,1 = 8,06 → 8,1

  7,0            8,0            8,5            8,30                     7,78 → 7,8
  ----------------------------------------------------------------------------------------------------

Lưu precision nội bộ DECIMAL(5,2), làm tròn chỉ tại bước công bố theo quy chế (đề xuất 1 chữ số thập phân, ROUND_HALF_UP); giữ điểm thành phần gốc và kết quả tính trước làm tròn. Không làm tròn từng phép nhân trung gian.

## 3.5. Ngưỡng đạt, điều kiện bảo vệ, thiếu điểm và học lại

-   Mặc định kỹ thuật V1.2: TT, ĐATN và điểm tổng kết công bố đều ≥ 5,0 (thang 10); điểm hội đồng ≥ 5,0. So sánh ngưỡng trên điểm hiển thị đã làm tròn 1 chữ số theo ROUND_HALF_UP; quy chế trường có thể cấu hình ngưỡng riêng trong grading_policies và áp dụng theo snapshot của đợt.

-   Đủ điều kiện bảo vệ: đề tài đã được khoa phê duyệt, bài cuối kỳ hợp lệ, GVHD đề nghị READY, phản biện hoàn tất (nếu áp dụng), khoa phê duyệt danh sách và sinh viên không bị đình chỉ. Báo cáo tuần trễ được ghi nhận và GVHD đánh giá nhưng không tự động cấm bảo vệ. Đề nghị bảo vệ không thay thế quyết định xét duyệt của khoa.

-   Nếu TT chưa duyệt hoặc điểm GVHD/HĐ chưa đủ: trạng thái INCOMPLETE, không xuất điểm cuối; không tự động đổi thiếu thành 0.

-   Không đạt: trường hợp chưa đủ dữ liệu giữ INCOMPLETE; trường hợp vắng có lý do thì hoãn và xếp lại lịch; vắng không lý do chỉ ghi 0 điểm khi có quyết định học vụ. Mỗi đợt cho tối đa một lượt bảo vệ lại theo mặc định cấu hình; sau đó đăng ký học lại ở đợt khác, giữ mọi attempt và điểm cũ.

-   Chỉ người có thẩm quyền mới duyệt và khóa bảng điểm theo thứ tự INCOMPLETE → CALCULATED → APPROVED → LOCKED → PUBLISHED. Sau khóa/công bố, phúc khảo hoặc đính chính phải lập grade_change_requests và tạo phiên bản final_grades mới; tuyệt đối không sửa bản cũ.

# 04. QUY TRÌNH NGHIỆP VỤ THỰC TẬP

![Hình 1. Quy trình nghiệp vụ thực tập: hai luồng tìm nơi thực tập hợp nhất trước khi hoàn thành.](Bao_cao_Thuc_tap_Do_an_Tot_nghiep_v1_2_assets/media/image1.png){width="6.062992125984252in" height="5.913180227471566in"}

*Hình 1. Quy trình nghiệp vụ thực tập: hai luồng tìm nơi thực tập hợp nhất trước khi hoàn thành.*

## 4.1. A -- Nhà trường ký liên kết với doanh nghiệp

> 1\. Khoa/đào tạo tạo hồ sơ DN: mã số thuế (nếu có), tên, địa chỉ, ngành nghề, đầu mối, email công vụ, hợp đồng/MOU, thời hạn liên kết.
>
> 2\. Quản lý xác minh tài liệu và phê duyệt; hệ thống gửi lời mời đặt mật khẩu đến email người đại diện sau khi liên kết ACTIVE.
>
> 3\. DN chỉ đăng tin tuyển thực tập khi quan hệ liên kết còn hiệu lực; hết hạn cần gia hạn mới được đăng tin mới.
>
> 4\. Một DN có thể có nhiều nhân sự tuyển dụng (enterprise_members), nhưng chỉ xem ứng viên của các tin thuộc DN và theo quyền được ủy quyền.

## 4.2. B -- Doanh nghiệp đăng tin tuyển thực tập

Tin tuyển có tiêu đề, vị trí, mô tả, kỹ năng, quota, địa điểm, hình thức, thời gian nhận CV, lịch dự kiến, người phụ trách. Quy trình mặc định DRAFT → PENDING_REVIEW → PUBLISHED → CLOSED/EXPIRED; khoa duyệt nội dung trước đăng. Khi liên kết hết hiệu lực: chặn tin mới và ứng tuyển mới, không xóa lịch sử; trường quyết định tiếp tục hồ sơ đã tiếp nhận.

## 4.3. C -- Sinh viên ứng tuyển và doanh nghiệp xét CV

> 1\. Sinh viên có enrollment ACTIVE và xác nhận đủ điều kiện được xem tin phù hợp, tải CV PDF/DOCX (V1 không có CV Builder), chọn phiên bản CV và đồng ý chia sẻ cho đúng doanh nghiệp/tin tuyển trước khi ứng tuyển.
>
> 2\. DN chỉ xem CV của người đã ứng tuyển vào tin thuộc chính DN, được lọc theo kỹ năng, lớp, ngành, trạng thái; có thể mời phỏng vấn, từ chối, chấp nhận.
>
> 3\. DN ra đề nghị tiếp nhận RESERVED với giữ chỗ tối đa 72 giờ; sinh viên CONFIRMED hoặc DECLINED trước expires_at; khoa xác nhận phù hợp mới tạo placement ACTIVE. Hết hạn tự giải phóng chỉ tiêu; quota đã được giữ phải kiểm bằng giao dịch khóa dòng trong PostgreSQL.
>
> 4\. Một enrollment chỉ có một placement ACTIVE; nếu sinh viên xác nhận nơi này thì các đề nghị nhận chỗ khác bị thu hồi/đánh dấu không còn hiệu lực nhưng giữ lịch sử. DN hết hạn liên kết không được xem CV/đăng tin mới; với placement đang hoạt động, khoa có thể cho DN gửi phiếu đánh giá qua kênh xác minh hạn chế, không tự mở lại quyền tuyển dụng.

## 4.4. D -- Sinh viên tự tìm doanh nghiệp ngoài danh sách

Sinh viên có thể tự liên hệ bất kỳ doanh nghiệp phù hợp và nộp "Phiếu đăng ký doanh nghiệp tự tìm". Trường dùng hồ sơ để xác minh trước khi chấp nhận nơi thực tập. Doanh nghiệp tự tìm không có tài khoản tuyển dụng nếu chưa được liên kết; không nên coi biểu mẫu tự khai là căn cứ cấp tài khoản tự động.

  -------------------------------------------------------------------------------------------------------------------------
  **THÔNG TIN BIỂU MẪU**                               **YÊU CẦU KIỂM TRA**
  ---------------------------------------------------- --------------------------------------------------------------------
  Sinh viên, đợt, khoa/ngành                           Lấy từ hồ sơ đăng nhập, không cho giả mạo student_id.

  Tên DN, MST (nếu có), website, địa chỉ               Kiểm tra bắt buộc, trùng lặp, định dạng, mã số thuế tham khảo.

  Người phụ trách, email, điện thoại                   Để trường liên hệ xác minh; ẩn thông tin với người không có quyền.

  Vị trí, công việc, thời gian, hình thức              Khớp chương trình đào tạo và khung thời gian đợt.

  Giấy tiếp nhận / thư xác nhận / thông tin hợp đồng   Tệp PDF/JPG/DOCX, có thể yêu cầu đóng dấu theo quy chế trường.

  Cam kết và mục đích xử lý dữ liệu                    Lưu thời điểm, phiên bản thông báo quyền riêng tư.
  -------------------------------------------------------------------------------------------------------------------------

Luồng: SUBMITTED → VERIFYING → APPROVED hoặc CHANGES_REQUESTED/REJECTED. Khi thông tin hợp lệ, tạo internship_placements với source=EXTERNAL; nếu trùng DN đã có trong danh mục có thể liên kết đến bản ghi cũ mà không cấp thêm quyền truy cập.

## 4.5. E -- Kết thúc đợt thực tập: chỉ nộp một bộ hồ sơ cuối kỳ

  ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Quy tắc bắt buộc** Không xây dựng màn hình "Báo cáo thực tập theo tuần", không nhắc nộp tuần cho phần thực tập. Chỉ gửi thông báo nhắc hạn nộp hồ sơ hoàn thành đợt thực tập.
  ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

  ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

Hồ sơ gồm (1) bản báo cáo thực tập PDF/DOCX, (2) minh chứng hoàn thành: ảnh công việc, sản phẩm, xác nhận, link tài liệu phù hợp, (3) phiếu chấm điểm/đánh giá hoàn thành của DN có xác thực. Với DN liên kết, DN có thể nhập điểm trực tuyến và đính kèm phiếu ký; với DN tự tìm, SV tải phiếu và khoa liên hệ xác minh khi cần. Phiếu do sinh viên tải lên chỉ ở trạng thái "chưa xác minh" cho đến khi được trường chấp nhận.

## 4.6. F -- Nhà trường duyệt hồ sơ và tổng hợp điểm

Chuyên viên kiểm tra tính đầy đủ, mốc thời gian, nơi thực tập, phiên bản file, xác thực phiếu DN. Nếu thiếu yêu cầu bổ sung nêu rõ hạng mục; nếu đủ, duyệt điểm TT 0--10 (hoặc chuyển đổi rubric), lưu người chấm và ngày chấm. Khi điểm TT được phê duyệt, dữ liệu chuyển sang dịch vụ tổng hợp final_grades, nhưng chưa công bố nếu ĐATN chưa đủ.

## 4.7. Ngoại lệ thực tập

  --------------------------------------------------------------------------------------------------------------------------------------------
  **TÌNH HUỐNG**                      **CÁCH XỬ LÝ**
  ----------------------------------- --------------------------------------------------------------------------------------------------------
  DN rút vị trí hoặc SV hủy nhận      Đóng placement cũ có lý do; khoa duyệt chuyển sang cơ sở khác trước hạn.

  Liên kết hết hạn giữa đợt           Giữ placement đã xác nhận, hạn chế tin mới; nhà trường rà soát tiếp tục/thay thế.

  Doanh nghiệp không trả phiếu        Gia hạn có phê duyệt, cho phép trường liên hệ xác nhận trực tiếp; chưa đủ chứng cứ thì chưa khóa điểm.

  SV nộp nhầm hoặc sai file           Cho thay phiên bản trước hạn; sau hạn cần quyết định mở khóa có audit.

  Trùng hồ sơ nhiều nơi               Chặn hai placement ACTIVE nhờ unique partial index/transaction.

  Bị từ chối nơi tự tìm               Trả lý do và cho phép nộp phiên bản điều chỉnh hoặc chọn nơi khác.
  --------------------------------------------------------------------------------------------------------------------------------------------

# 05. QUY TRÌNH NGHIỆP VỤ ĐỒ ÁN TỐT NGHIỆP

![Hình 2. Vòng đời đồ án từ đề xuất đề tài, báo cáo tuần tới bảo vệ và tổng hợp điểm.](Bao_cao_Thuc_tap_Do_an_Tot_nghiep_v1_2_assets/media/image2.png){width="3.9418405511811025in" height="7.952755905511811in"}

*Hình 2. Vòng đời đồ án từ đề xuất đề tài, báo cáo tuần tới bảo vệ và tổng hợp điểm.*

## 5.1. Mở đợt và phân công GVHD

Khoa xác định chỉ tiêu GVHD, danh mục lĩnh vực, danh sách sinh viên đủ điều kiện, lịch duyệt đề tài, tuần bắt đầu/kết thúc, hạn nộp cuối kỳ và dự kiến phiên bảo vệ. Sinh viên có thể chọn nguyện vọng GVHD (nếu trường cho phép); khoa cân đối tải hướng dẫn và chốt assignment. Một đề tài thuộc một sinh viên trong đợt, một GVHD có thể hướng dẫn nhiều sinh viên theo giới hạn cấu hình.

## 5.2. Hai cách hình thành đề tài

> 1\. SV tự đề xuất: khai tên đề tài tiếng Việt/tiếng Anh (tùy chọn), vấn đề, mục tiêu, phạm vi, sản phẩm, stack, kế hoạch sơ bộ, từ khóa; tải tệp Word DOCX trình bày chức năng, use case, yêu cầu phi chức năng và dự kiến kiểm thử.
>
> 2\. GVHD gợi ý/giao: GVHD tạo đề tài mở hoặc đề xuất trực tiếp cho sinh viên chưa có đề tài phù hợp; sinh viên xác nhận tiếp nhận và hoàn thiện đề cương.
>
> 3\. Thẩm định: GVHD phản hồi APPROVED / CHANGES_REQUESTED / REJECTED; sau ý kiến chuyên môn, khoa kiểm tra trùng lặp và phê duyệt chính thức.
>
> 4\. Chỉ khi khoa duyệt và chốt đề tài mới sinh thesis_assignment ACTIVE; việc GVHD đồng ý về chuyên môn không tự thay thế quyết định hành chính nếu khoa quy định duyệt hai cấp.

## 5.3. Thay đổi đề tài hoặc GVHD

Cho phép đề nghị thay tên, phạm vi hoặc đổi đề tài khi có lý do; phải lưu phiên bản cũ, nhận xét GVHD, quyết định khoa và ảnh hưởng lên lịch tuần/điểm quá trình. Sau mốc khóa đề tài, thao tác cần quyền đặc biệt. Không xóa đề tài đã từng được chấm hoặc có báo cáo tiến độ.

## 5.4. Kế hoạch công việc và tuần báo cáo

Hệ thống sinh tuần theo assignment và deadline trong múi giờ Asia/Ho_Chi_Minh. Bảng weekly_reports là hồ sơ CHÍNH cho mỗi (assignment_id,week_no); mỗi lần gửi tạo weekly_report_versions bất biến, tăng revision_no; bảng chính chỉ tham chiếu current_version_id. File, URL và commit gắn với phiên bản cụ thể. Độ trễ là is_late/effective_due_at riêng, không phải trạng thái thay thế REVIEWED.

  ----------------------------------------------------------------------------------------------------------
  **TRƯỜNG DỮ LIỆU**                      **Ý NGHĨA**
  --------------------------------------- ------------------------------------------------------------------
  week_no, week_start, week_end, due_at   Cột mốc tuần và hạn nộp theo múi giờ Asia/Ho_Chi_Minh

  completed_tasks                         Các đầu việc đã hoàn tất và trạng thái so với kế hoạch

  issues, next_week_plan                  Khó khăn, hướng xử lý, việc tiếp theo

  progress_percent                        Phần trăm tiến độ tự báo cáo, GVHD có thể nhận xét khác

  file evidence                           DOCX/PDF/PNG/JPG/ZIP có giới hạn; loại tập tin tùy cấu hình

  github evidence                         Repository URL, nhánh, commit SHA/PR URL; ghi nhận mốc thời gian

  submit status                           DRAFT / SUBMITTED / LATE / REVIEWED / NEEDS_REVISION
  ----------------------------------------------------------------------------------------------------------

## 5.5. GVHD kiểm tra báo cáo tuần và yêu cầu sửa

GVHD chỉ nhận xét phiên bản đã SUBMITTED, kết luận APPROVED / NEEDS_REVISION / REJECTED kèm lý do và hạn sửa. Bản sửa sinh revision mới; phản hồi luôn giữ version_id được chấm, không ghi đè lịch sử. Quá hạn đặt is_late=true, nhắc nhở; không tự động trừ điểm nếu chưa có quy tắc. Quá trình này được khóa giao dịch để tránh nhận xét trên phiên bản đã thay thế.

## 5.6. Đánh giá cuối kỳ và bảo vệ

> 1\. SV nộp báo cáo khóa luận cuối kỳ, mã nguồn/sản phẩm demo, slide, tài liệu kỹ thuật, các xác nhận cần thiết. Hệ thống chốt phiên bản nộp.
>
> 2\. GVHD rà soát hồ sơ cuối kỳ, chấm rubric và xác nhận đủ/không đủ điều kiện bảo vệ. Nếu đợt áp dụng phản biện, khoa phân một GVPB khác GVHD, GVPB nộp nhận xét ACCEPT / REVISION_REQUIRED / NOT_READY; khoa ra quyết định cuối về eligibility, lưu lý do khi khác kết luận phản biện.
>
> 3\. Khoa chỉ xếp lịch cho sinh viên READY. Lịch gồm start_at, end_at, phòng, hội đồng, danh sách giảng viên; chặn mọi khoảng giao nhau của phòng, SV, thành viên hội đồng và GVHD/GVPB theo chính sách. Hoãn/vắng/thay người tạo sự kiện lịch sử, không xóa lịch cũ.
>
> 4\. Mỗi thành viên HĐ nhập bảng tiêu chí chấm và ký/xác nhận phiên chấm. Chỉ sau khi đủ các thành viên bắt buộc mới tính trung bình HĐ.
>
> 5\. Thư ký lập defense_minutes và hội đồng xác nhận. Thiếu điểm thành viên bắt buộc thì trạng thái INCOMPLETE. Khi đầy đủ, dịch vụ điểm dùng policy snapshot để tính ĐATN và tổng học phần; phòng đào tạo duyệt → khóa → công bố, không dùng quy trình công bố trước khóa.

## 5.7. Quy tắc đề tài cá nhân

Không có bảng thesis_group_members trong V1. Một thesis_assignment ACTIVE luôn trỏ tới đúng một course_enrollment và một thesis_topic; một topic được chốt cho tối đa một enrollment trong cùng đợt. Đề tài có thể tái sử dụng tên mô tả ở năm khác nếu được khoa cho phép, nhưng cần kiểm tra đạo văn/trùng phạm vi bằng quy trình học thuật, không chỉ dựa vào unique title.

# 06. QUY TẮC NGHIỆP VỤ VÀ RÀNG BUỘC

  -----------------------------------------------------------------------------------------------------------------------------
  **MÃ**                              **QUY TẮC / ĐIỀU KIỆN BẮT BUỘC**
  ----------------------------------- -----------------------------------------------------------------------------------------
  BR-01                               Một course_enrollment duy nhất trên (offering_id, student_id, attempt_no).

  BR-02                               Một sinh viên chỉ có một placement ACTIVE trong cùng enrollment.

  BR-03                               Chỉ DN có partnership ACTIVE mới cấp tài khoản và đăng tin tuyển.

  BR-04                               DN chỉ xem CV của SV đã ứng tuyển vào tin thuộc DN của họ.

  BR-05                               DN tự tìm được khoa duyệt nhưng không tự động thành DN liên kết.

  BR-06                               Mỗi thông tin xin duyệt DN tự tìm có lịch sử quyết định và người duyệt.

  BR-07                               Không có nghiệp vụ báo cáo TT tuần; chỉ hồ sơ TT cuối kỳ.

  BR-08                               Hồ sơ TT đủ 3 nhóm: báo cáo, minh chứng, phiếu DN.

  BR-09                               Phiếu DN do SV nộp phải xác minh trước khi trường duyệt điểm.

  BR-10                               Điểm TT chỉ 0--10 và chỉ người có quyền trường được final approve.

  BR-11                               Một đề tài ACTIVE / SV / đợt; không có nhóm làm đề tài V1.

  BR-12                               Đề xuất đề tài do SV cần DOCX mô tả chức năng trong luồng tự chọn.

  BR-13                               GVHD có thể giao đề tài cho SV chưa có đề tài đạt yêu cầu.

  BR-14                               Đề tài phải được GVHD thẩm định và khoa phê duyệt chính thức.

  BR-15                               Mỗi assignment có lịch tuần; đúng 1 báo cáo tuần chính thức theo (assignment, week_no).

  BR-16                               Một báo cáo tuần có ít nhất 1 loại minh chứng file hoặc GitHub link khi nộp.

  BR-17                               GVHD có thể yêu cầu sửa, ghi rõ phản hồi và hạn sửa.

  BR-18                               Mọi lần nộp lại / sửa đổi giữ version + audit.

  BR-19                               Nếu thiếu điểm nguồn, không sinh điểm tổng kết mặc định 0.

  BR-20                               Tỷ trọng TT 40% / ĐATN 60% mặc định, độc lập với số tín chỉ 4 và 8.

  BR-21                               Điểm ĐATN = 40% GVHD + 60% HĐ theo policy version của đợt.

  BR-22                               Điểm HĐ chỉ tính khi đủ thành viên chấm bắt buộc hoặc có quyết định thay thế.

  BR-23                               Không sửa điểm đã khóa nếu thiếu yêu cầu chỉnh sửa được phê duyệt.

  BR-24                               Phiếu chấm, file đề xuất, minh chứng có quyền tải dựa trên bản ghi.

  BR-25                               Mọi deadline dùng timestamptz, trình bày theo giờ địa phương.

  BR-26                               Không xóa cứng hồ sơ đã công bố điểm và lịch sử duyệt.

  BR-27                               Khi học lại, tạo attempt mới và bảo toàn hồ sơ cũ.

  BR-28                               Các ngưỡng điểm, hạn sửa, quyền duyệt theo chính sách công bố của trường.

  BR-29                               Phải có bằng chứng đồng ý/chia sẻ CV và chính sách xóa dữ liệu.

  BR-30                               Chỉ khóa điểm tổng khi TT và ĐATN có trạng thái đủ dữ liệu, đã duyệt.
  -----------------------------------------------------------------------------------------------------------------------------

# 07. DANH MỤC USE CASE VÀ ĐIỀU KIỆN NGHIỆM THU

  ----------------------------------------------------------------------------------------------------------
  **MÃ**                  **TÁC NHÂN**            **KẾT QUẢ MONG ĐỢI**
  ----------------------- ----------------------- ----------------------------------------------------------
  UC-01                   Quản trị                Đăng nhập/đổi mật khẩu/khôi phục, RBAC, quản lý account.

  UC-02                   Đào tạo                 Mở năm học, học kỳ, đợt, thời hạn, chính sách điểm.

  UC-03                   Đào tạo                 Nhập danh sách SV, lớp/ngành, đăng ký học phần Excel.

  UC-04                   Khoa                    Lập GVHD và chỉ tiêu; phân công từng sinh viên.

  UC-05                   Khoa                    Xác thực pháp nhân/hợp đồng liên kết doanh nghiệp.

  UC-06                   Doanh nghiệp            Nhận thư mời tài khoản và quản lý người tuyển dụng.

  UC-07                   Doanh nghiệp            Đăng/sửa/đóng tin tuyển thực tập.

  UC-08                   Sinh viên               Nộp CV vào tin phù hợp.

  UC-09                   Doanh nghiệp            Lọc CV ứng viên và chọn đạt/từ chối.

  UC-10                   Sinh viên               Xác nhận trúng tuyển từ đối tác.

  UC-11                   Sinh viên               Đăng ký DN tự tìm kèm giấy tiếp nhận.

  UC-12                   Khoa                    Duyệt/từ chối/yêu cầu bổ sung DN tự tìm.

  UC-13                   Khoa                    Chốt nơi thực tập và xử lý chuyển nơi.

  UC-14                   Sinh viên               Nộp bộ hồ sơ TT cuối kỳ.

  UC-15                   Doanh nghiệp            Gửi phiếu chấm TT (DN có tài khoản).

  UC-16                   Khoa                    Kiểm chứng phiếu, duyệt điểm TT.

  UC-17                   Sinh viên               Nộp đề xuất đề tài cùng DOCX đặc tả.

  UC-18                   GVHD                    Gợi ý/giao đề tài cho SV.

  UC-19                   GVHD                    Thẩm định đề xuất, trả nhận xét.

  UC-20                   Khoa                    Duyệt chính thức / chặn trùng đề tài.

  UC-21                   GVHD                    Thiết lập mốc và tuần báo cáo.

  UC-22                   Sinh viên               Nộp, sửa báo cáo tuần kèm file excel/GitHub.

  UC-23                   GVHD                    Xem minh chứng, nhận xét, yêu cầu sửa.

  UC-24                   Hệ thống                Nhắc tuần chậm/nộp sắp đến hạn.

  UC-25                   Sinh viên               Nộp báo cáo, mã nguồn, slide cuối kỳ.

  UC-26                   GVHD                    Chấm rubric và xét điều kiện bảo vệ.

  UC-27                   Khoa                    Thành lập HĐ, xếp lịch/địa điểm.

  UC-28                   Hội đồng                Nhập điểm từng thành viên/tiêu chí.

  UC-29                   Thư ký                  Chốt biên bản và điểm HĐ.

  UC-30                   Đào tạo                 Tính điểm, khóa/công bố bảng điểm.

  UC-31                   Sinh viên               Xem điểm và yêu cầu phúc khảo.

  UC-32                   Đào tạo                 Xử lý phúc khảo, điều chỉnh hợp lệ.

  UC-33                   Quản trị                Xuất Excel/PDF, dashboard và thống kê.

  UC-34                   Quản trị                Audit, log bảo mật, backup, lưu trữ.

  UC-35                   Khoa                    Xuất danh sách DN, số lượng và kết quả TT.

  UC-36                   Khoa                    Xem quá hạn tiến độ/tiến độ từng GVHD.
  ----------------------------------------------------------------------------------------------------------

## 7.1. Đặc tả UC quan trọng -- tuyển thực tập

Tiền điều kiện: DN liên kết ACTIVE, tin tuyển PUBLISHED, SV có enrollment ACTIVE, không có placement khác ACTIVE. Luồng chính: SV xem tin → chọn CV → gửi đơn → DN đọc đơn thuộc tin → DN chọn ACCEPTED → SV đồng ý vị trí → khoa xác nhận hợp lệ → placement ACTIVE. Hậu điều kiện: mọi bước có lịch sử và thông báo. Ngoại lệ: DN hết hạn, quá quota, SV rút đơn, thời gian tuyển đóng hoặc có placement khác.

## 7.2. Đặc tả UC quan trọng -- đề xuất đề tài

Tiền điều kiện: SV được phân GVHD hoặc có cơ chế tiếp nhận đề xuất; chưa có thesis_assignment ACTIVE. SV điền tên, mục tiêu, phạm vi, tải DOCX chức năng → gửi GVHD → GVHD phản biện và duyệt chuyên môn hoặc yêu cầu sửa → khoa phê duyệt hành chính → tạo topic và assignment. Không phát sinh đề tài chính thức nếu còn trạng thái DRAFT/PENDING/NEEDS_REVISION.

## 7.3. Đặc tả UC quan trọng -- nộp báo cáo tuần

Tiền điều kiện: tuần được mở, assignment ACTIVE. Sinh viên tạo bản nháp, ghi kết quả/khó khăn/kế hoạch, thêm file hoặc URL GitHub, chọn Gửi. API kiểm tra tuần, evidence, tính đúng chủ thể, trạng thái và hạn; tạo bản version=1 hoặc tăng version nếu sửa. GVHD nhận, ghi nhận xét và trạng thái. Nếu NEEDS_REVISION, sinh viên có thể tải bản sửa và xem lịch sử theo từng lần.

## 7.4. Đặc tả UC quan trọng -- khóa điểm

Điều kiện: đủ nguồn điểm TT, GVHD, các thành viên HĐ; không có bất thường mở; chính sách phiên bản đã được gắn. Hệ thống tính chính xác, hiển thị bản xem trước cho khoa/đào tạo, người có thẩm quyền duyệt rồi khóa. Sau khóa chỉ thao tác "Yêu cầu điều chỉnh" tạo phiên bản grade mới, không UPDATE âm thầm dữ liệu cũ.

# 08. MÔ HÌNH TRẠNG THÁI VÀ CÁC NGOẠI LỆ

  --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **ĐỐI TƯỢNG**           **TRẠNG THÁI GỢI Ý**                                                                                                    **CHUYỂN TRẠNG THÁI CẦN CHẶN**
  ----------------------- ----------------------------------------------------------------------------------------------------------------------- --------------------------------------------------------------------------------------------------
  Partnership             DRAFT → VERIFYING → ACTIVE → EXPIRED / SUSPENDED                                                                        ACTIVE nếu chưa xác minh người đại diện/hợp đồng.

  Internship posting      DRAFT → PENDING → PUBLISHED → CLOSED / EXPIRED                                                                          PUBLISHED khi partnership không ACTIVE.

  Ứng tuyển               SUBMITTED → SCREENING → INTERVIEW → ACCEPTED / REJECTED / WITHDRAWN                                                     Đọc CV ứng viên thuộc DN khác.

  DN tự tìm               DRAFT → SUBMITTED → VERIFYING → APPROVED / REJECTED / CHANGES_REQUESTED                                                 Tạo placement EXTERNAL khi chưa APPROVED.

  Placement               PENDING → ACTIVE → COMPLETED / CANCELLED / TRANSFERRED                                                                  2 ACTIVE cho 1 enrollment.

  Hồ sơ TT                DRAFT → SUBMITTED → CHANGES_REQUESTED → VERIFIED → GRADED                                                               GRADED nếu thiếu phiếu DN đã kiểm chứng.

  Đề xuất đề tài          DRAFT → SUBMITTED → ADVISOR_APPROVED → FACULTY_APPROVED / REJECTED / REVISION                                           Tạo assignment từ đề xuất chưa chốt.

  Báo cáo tuần            DRAFT → SUBMITTED → APPROVED / NEEDS_REVISION / REJECTED; is_late tính riêng theo hạn nộp.                              Không ghi đè weekly_report_versions đã nộp; GVHD không duyệt bản đã hết hiệu lực.

  Hồ sơ bảo vệ            NOT_READY → READY → SCHEDULED → DEFENDED / ABSENT / POSTPONED                                                           SCHEDULED nếu GVHD chưa xác nhận đủ điều kiện.

  Bảng điểm               INCOMPLETE → CALCULATED → APPROVED → LOCKED → PUBLISHED; khi phúc khảo hợp lệ tạo version mới qua yêu cầu đính chính.   Không PUBLISHED khi chưa LOCKED; không ghi đè phiên bản LOCKED/PUBLISHED; không tính NULL như 0.
  --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

## 8.1. Giao dịch, đồng thời và kiểm soát trùng

Các hành động "nhận chỗ", "chốt đề tài", "khóa điểm" phải dùng transaction DB với kiểm tra tính hợp lệ ở cùng giao dịch, khóa hàng khi cần (SELECT \... FOR UPDATE). Frontend disable nút không đủ thay thế ràng buộc DB. Mỗi action quan trọng có idempotency_key hoặc logic chống nhấn gửi trùng; API trả 409 CONFLICT nếu trạng thái đã thay đổi từ lần tải trang.

## 8.2. Nhật ký duyệt và lý do từ chối

Mọi quyết định duyệt lưu: actor_id, vai trò, entity_type, entity_id, action, status_before/after, reason, created_at. Đây là cơ sở giải trình khi sinh viên khiếu nại, công ty thắc mắc kết quả tuyển hoặc GVHD yêu cầu làm rõ phiên bản báo cáo.

# 09. KIẾN TRÚC HỆ THỐNG VÀ CÔNG NGHỆ

![Hình 3. Kiến trúc đề xuất: frontend SPA, API FastAPI, các module nghiệp vụ và tầng dữ liệu.](Bao_cao_Thuc_tap_Do_an_Tot_nghiep_v1_2_assets/media/image3.png){width="6.102362204724409in" height="3.918273184601925in"}

*Hình 3. Kiến trúc đề xuất: frontend SPA, API FastAPI, các module nghiệp vụ và tầng dữ liệu.*

## 9.1. Stack đề xuất và nguyên nhân lựa chọn

  --------------------------------------------------------------------------------------------------------------------------------------------------------------
  **TẦNG**                **CÔNG NGHỆ**                             **LÝ DO / QUY TẮC DÙNG**
  ----------------------- ----------------------------------------- --------------------------------------------------------------------------------------------
  API                     Python 3.12 + FastAPI                     OpenAPI tự động, validation type hints, REST rõ ràng.

  ORM                     SQLAlchemy 2.0 sync + psycopg             Đơn giản, session theo request; endpoints truy cập DB sử dụng def sync để chạy threadpool.

  Schema                  Pydantic v2                               Kiểm tra request/response; DTO riêng không trả lộ mật khẩu/tokens.

  Migrations              Alembic                                   Quản lý version schema; review thủ công autogenerate trước khi chạy.

  Auth                    PyJWT + pwdlib\[argon2\]                  Access JWT ngắn hạn, refresh token quay vòng; Argon2id cho mật khẩu mới.

  DB                      PostgreSQL 17/18                          Ràng buộc, transaction, indexes, timestamptz, JSONB khi thật cần.

  Frontend                React + Vite + TypeScript                 Bảng biểu, form, dashboard; module độc lập.

  UI                      Tailwind + shadcn/ui hoặc AntD            Chọn một bộ chính, tránh trộn thiết kế; AntD làm CRUD nhanh.

  Data fetch              Axios + TanStack Query                    Interceptor JWT, cache query, invalidation và error state.

  Forms                   React Hook Form + Zod                     Client-side validation; server luôn kiểm tra lại bằng Pydantic.

  File                    FastAPI UploadFile + MinIO/S3             Lưu object riêng, DB lưu metadata/quyền; hỗ trợ dung lượng lớn.

  Báo cáo                 openpyxl + ReportLab/HTML print           Xuất Excel, phiếu điểm, biên bản, thống kê.

  Ops                     Docker Compose, GitHub, Postman, Pytest   Tái lập môi trường, kiểm thử, quy trình CI cơ bản.
  --------------------------------------------------------------------------------------------------------------------------------------------------------------

## 9.2. Kiểu kiến trúc

Khuyến nghị modular monolith thay vì microservices cho quy mô đồ án. Một FastAPI app chia router/service/repository/domain theo nghiệp vụ, một PostgreSQL, một storage. Cách này giảm chi phí giao tiếp và vận hành, vẫn đủ khả năng tách module sau này. SQLAlchemy Session không dùng chung qua concurrent requests; mỗi request lấy một Session riêng từ dependency, đóng cuối request.

## 9.3. Cấu trúc backend

  -----------------------------------------------------------------------
  backend/\
  app/\
  main.py \# FastAPI, CORS, middleware\
  core/{config,security,permissions,exceptions}.py\
  db/{base,session}.py\
  modules/\
  auth/ academic/ enterprises/ internships/\
  topics/ weekly_reports/ defenses/ grading/\
  files/ notifications/ analytics/\
  router.py schemas.py service.py repository.py models.py\
  tasks/{deadlines,email_jobs}.py\
  alembic/ tests/ scripts/ pyproject.toml Dockerfile
  -----------------------------------------------------------------------

  -----------------------------------------------------------------------

## 9.4. Cấu trúc frontend

  ---------------------------------------------------------------------------
  frontend/src/\
  app/{router,providers,layouts}/\
  features/{auth,students,enterprises,internships,theses,defenses,grades}/\
  pages/{dashboard,student,enterprise,advisor,faculty,training,council}/\
  components/{ui,forms,data-table,files,notifications}/\
  lib/{api-client,query-client,permissions,validators}/\
  types/ hooks/ styles/
  ---------------------------------------------------------------------------

  ---------------------------------------------------------------------------

## 9.5. Nguyên tắc API với sync DB

Endpoint truy cập DB nên định nghĩa def (để FastAPI chạy qua threadpool) hoặc đẩy đoạn truy cập sync vào worker thread. Không chạy truy vấn SQLAlchemy sync kéo dài trực tiếp trong async def làm chặn event loop. Riêng thao tác UploadFile có async API để đọc/lưu theo chunk hoặc truy cập .file trong endpoint sync. Scheduler tạo session mới cho từng job.

## 9.6. Thành phần triển khai Docker Compose

Bản đơn giản có services: db (PostgreSQL + volume), minio (file object + volume), api (FastAPI/Uvicorn + Alembic migration), web (Vite dev hoặc Nginx phục vụ React build), smtp_test (Mailpit -- tùy chọn). Không để token và mật khẩu trong git. Sử dụng biến môi trường + file .env.example, healthcheck và volume. Khi production tách reverse proxy HTTPS và cơ chế sao lưu.

# 10. THIẾT KẾ CƠ SỞ DỮ LIỆU VÀ ERD

## 10.1. Nguyên tắc mô hình hóa

Dùng khóa chính UUID (gen_random_uuid() hoặc tạo tại ứng dụng), timestamptz cho mốc thời gian; tên cột snake_case; foreign key bắt buộc, CHECK cho điểm và số lượng, unique và partial unique index. Điểm dùng NUMERIC(5,2), trọng số NUMERIC(5,4). Không lưu mật khẩu dạng rõ. Tệp lưu object_key thay vì binary trực tiếp trong PostgreSQL. Các bảng nghiệp vụ có created_at/updated_at và created_by khi cần. "Xóa" bằng trạng thái/archive với dữ liệu phải bảo toàn.

## 10.2. ERD theo nhóm thực tập

![Hình 4. ERD tóm lược nhóm doanh nghiệp -- tuyển dụng -- hồ sơ thực tập.](Bao_cao_Thuc_tap_Do_an_Tot_nghiep_v1_2_assets/media/image4.png){width="5.984251968503937in" height="1.7950273403324584in"}

*Hình 4. ERD tóm lược nhóm doanh nghiệp -- tuyển dụng -- hồ sơ thực tập.*

## 10.3. ERD theo nhóm đồ án

![Hình 5. ERD tóm lược nhóm đề tài -- báo cáo tuần -- hội đồng -- điểm.](Bao_cao_Thuc_tap_Do_an_Tot_nghiep_v1_2_assets/media/image5.png){width="5.984251968503937in" height="2.550586176727909in"}

*Hình 5. ERD tóm lược nhóm đề tài -- báo cáo tuần -- hội đồng -- điểm.*

Hình 4--5 là ERD tóm lược của bản 1.1. Bản V1.2 gồm 49 bảng nền tảng và 8 bảng bổ sung (57 bảng logic); danh mục, kiểu dữ liệu, ràng buộc và quan hệ chuẩn để code xem PHỤ LỤC F. Sơ đồ tóm lược không thay thế lược đồ chính thức.

## 10.4. Danh mục bảng -- phân chia theo domain

### Nền tảng -- 3 bảng gốc + 3 bảng auth mới (mục 10.8)

  -------------------------------------------------------------------------------------------
  **BẢNG**                            **KHÓA/CỘT CHÍNH VÀ RÀNG BUỘC NỔI BẬT**
  ----------------------------------- -------------------------------------------------------
  users                               id PK; email UQ; password_hash; status; last_login_at

  roles                               id PK; code UQ; name

  user_roles                          user_id FK; role_id FK; UNIQUE(user_id,role_id)
  -------------------------------------------------------------------------------------------

### Học vụ -- 9 bảng

  -----------------------------------------------------------------------------------------------------------
  **BẢNG**                            **KHÓA/CỘT CHÍNH VÀ RÀNG BUỘC NỔI BẬT**
  ----------------------------------- -----------------------------------------------------------------------
  faculties                           id PK; code UQ; name

  programs                            id PK; faculty_id FK; code UQ; name

  student_classes                     id PK; program_id FK; code; cohort

  student_profiles                    user_id PK/FK; student_code UQ; class_id FK; full_name; status

  staff_profiles                      user_id PK/FK; staff_code UQ; faculty_id FK; title

  academic_terms                      id PK; academic_year; semester; start_date; end_date

  course_offerings                    id PK; term_id FK; faculty_id FK; name; deadline config; status

  course_enrollments                  id PK; offering_id FK; student_id FK; attempt_no; status

  grading_policies                    id PK; offering_id FK; version; credits_tt=4; credits_datn=8; weights
  -----------------------------------------------------------------------------------------------------------

### Doanh nghiệp -- 3 bảng

  ------------------------------------------------------------------------------------------------------
  **BẢNG**                            **KHÓA/CỘT CHÍNH VÀ RÀNG BUỘC NỔI BẬT**
  ----------------------------------- ------------------------------------------------------------------
  enterprises                         id PK; tax_code UQ nullable; legal_name; address; contact

  enterprise_partnerships             id PK; enterprise_id FK; valid_from/to; status; document_file_id

  enterprise_members                  id PK; enterprise_id FK; user_id FK; member_role; active
  ------------------------------------------------------------------------------------------------------

### Thực tập -- 9 bảng

  ---------------------------------------------------------------------------------------------------------------------
  **BẢNG**                            **KHÓA/CỘT CHÍNH VÀ RÀNG BUỘC NỔI BẬT**
  ----------------------------------- ---------------------------------------------------------------------------------
  internship_postings                 id PK; partnership_id FK; title; quota; due_at; status

  student_cvs                         id PK; student_id FK; file_id FK; version; visibility

  internship_applications             id PK; posting_id FK; enrollment_id FK; cv_id FK; status

  external_company_requests           id PK; enrollment_id FK; enterprise_id FK; evidence_file_id; status

  internship_placements               id PK; enrollment_id FK; enterprise_id FK; application_id?; request_id?; status

  internship_submissions              id PK; placement_id FK; report_file_id; submitted_at; status

  internship_evidences                id PK; submission_id FK; file_id?; url?; evidence_type

  company_evaluations                 id PK; placement_id FK; score; signed_file_id; verified_by; status

  internship_grades                   id PK; placement_id FK; score; approver_id; status
  ---------------------------------------------------------------------------------------------------------------------

### Đồ án -- 10 bảng

  --------------------------------------------------------------------------------------------------------------------------------------------------
  **BẢNG**                            **KHÓA/CỘT CHÍNH VÀ RÀNG BUỘC NỔI BẬT**
  ----------------------------------- --------------------------------------------------------------------------------------------------------------
  thesis_topics                       id PK; title; description; creator_id; scope; status

  topic_proposals                     id PK; enrollment_id FK; advisor_id FK; current_version_id FK; status; phiên bản ở topic_proposal_versions

  thesis_assignments                  id PK; enrollment_id FK; topic_id FK; advisor_id FK; start/end; status

  thesis_milestones                   id PK; assignment_id FK; title; due_at; completion

  weekly_reports                      id PK; assignment_id FK; week_no; current_version_id FK; UNIQUE(assignment_id,week_no); version ở bảng riêng

  weekly_report_evidences             id PK; report_version_id FK; file_id?; github_url?; commit_sha?

  weekly_reviews                      id PK; report_id FK; report_version_id FK; reviewer_id FK; decision; comment; reviewed_at

  revision_requests                   id PK; report_id FK; review_id FK; due_at; status; resolved_at

  thesis_submissions                  id PK; assignment_id FK; current_version_id FK; status; phiên bản ở thesis_submission_versions

  advisor_evaluations                 id PK; assignment_id FK; score; rubric_json; evaluator_id; status
  --------------------------------------------------------------------------------------------------------------------------------------------------

### Bảo vệ -- 5 bảng

  ----------------------------------------------------------------------------------------------------------------------
  **BẢNG**                            **KHÓA/CỘT CHÍNH VÀ RÀNG BUỘC NỔI BẬT**
  ----------------------------------- ----------------------------------------------------------------------------------
  defense_panels                      id PK; offering_id FK; name; location; session_at; status

  panel_members                       id PK; panel_id FK; staff_id FK; role; required_flag

  defense_schedules                   id PK; panel_id FK; assignment_id FK; start_at; end_at; room; attempt_no; status

  council_scores                      id PK; schedule_id FK; member_id FK; score; status

  council_score_items                 id PK; council_score_id FK; criterion_code; raw_score; weight
  ----------------------------------------------------------------------------------------------------------------------

### Điểm -- 2 bảng

  -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **BẢNG**                            **KHÓA/CỘT CHÍNH VÀ RÀNG BUỘC NỔI BẬT**
  ----------------------------------- -------------------------------------------------------------------------------------------------------------------------------------------------
  thesis_grades                       id PK; assignment_id FK; advisor_score; council_score; final_score; policy_version

  final_grades                        id PK; enrollment_id FK; policy_version; policy_snapshot; điểm nguồn; final_display_score; is_current; status; locked_at; published_at; version
  -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

### Hỗ trợ -- 5 bảng

  -----------------------------------------------------------------------------------------------------------------------------------------------------------
  **BẢNG**                            **KHÓA/CỘT CHÍNH VÀ RÀNG BUỘC NỔI BẬT**
  ----------------------------------- -----------------------------------------------------------------------------------------------------------------------
  files                               id PK; owner_id FK; object_key UQ; sha256; mime_type; size_bytes; status QUARANTINED/READY/BLOCKED/FAILED; visibility

  notifications                       id PK; recipient_id FK; type; subject; read_at; payload_json

  approval_events                     id PK; entity_type; entity_id; action; actor_id FK; reason

  audit_logs                          id PK; actor_id FK; entity; entity_id; before_json; after_json; ip

  grade_appeals                       id PK; enrollment_id FK; grade_type; reason; decision; status
  -----------------------------------------------------------------------------------------------------------------------------------------------------------

## 10.5. Quan hệ quan trọng và nguyên tắc toàn vẹn

-   faculties 1--N programs; programs 1--N student_classes; student_classes 1--N student_profiles; course_offerings 1--N course_enrollments.

-   enterprises 1--N enterprise_partnerships và enterprise_members; enterprise_partnerships 1--N internship_postings; postings 1--N applications.

-   course_enrollments 1--N internship_applications, nhưng chỉ 0--1 internship_placements ACTIVE; placement 0--N submissions versions và 0--1 điểm TT đã phê duyệt.

-   course_enrollments 0--N topic_proposals, 0--1 thesis_assignments ACTIVE; topic_proposals có nhiều topic_proposal_versions. Mỗi assignment có 1 weekly_reports duy nhất cho mỗi tuần và nhiều weekly_report_versions bất biến; mọi nhận xét/thành phần minh chứng trỏ chính xác tới version đã gửi.

-   defense_panels N--N staff_profiles thông qua panel_members; mỗi defense_schedule có 1 assignment và N council_scores tương ứng thành viên HĐ.

-   course_enrollments 0--1 final_grades current và nhiều lịch sử grade version; grade_appeals tham chiếu enrollment và loại điểm.

## 10.6. Cấu trúc trường chi tiết của 8 bảng cốt lõi

### course_enrollments

id UUID PK; offering_id UUID FK NOT NULL; student_id UUID FK NOT NULL; attempt_no SMALLINT DEFAULT 1; status VARCHAR(25); enrolled_at TIMESTAMPTZ; UNIQUE(offering_id,student_id,attempt_no).

### enterprise_partnerships

id UUID PK; enterprise_id UUID FK; reference_no VARCHAR(80); signed_at DATE; valid_from DATE; valid_to DATE; status VARCHAR(25); verified_by UUID FK; document_file_id UUID FK; CHECK(valid_to \>= valid_from).

### internship_applications

id UUID PK; posting_id UUID FK; enrollment_id UUID FK; cv_id UUID FK; cover_letter TEXT; status VARCHAR(25); applied_at TIMESTAMPTZ; decided_at TIMESTAMPTZ; UNIQUE(posting_id,enrollment_id).

### internship_placements

id UUID PK; enrollment_id UUID FK; enterprise_id UUID FK; source VARCHAR(15); application_id UUID NULL; request_id UUID NULL; supervisor_name TEXT; start_date DATE; end_date DATE; status VARCHAR(25); CHECK((source=PARTNER AND application_id IS NOT NULL) OR (source=EXTERNAL AND request_id IS NOT NULL)).

### topic_proposals

id UUID PK; enrollment_id UUID FK; advisor_id UUID FK; current_version_id UUID FK NULL; status VARCHAR(30). Tên/mục tiêu/phạm vi/tệp DOCX được lưu ở topic_proposal_versions; mỗi lần nộp là một phiên bản bất biến.

### weekly_reports

id UUID PK; assignment_id UUID FK NOT NULL; week_no SMALLINT NOT NULL; week_start/end DATE; due_at TIMESTAMPTZ; current_version_id UUID FK NULL; status VARCHAR(30); UNIQUE(assignment_id,week_no). Trường completed_tasks, issues, next_plan, progress_percent, submitted_at và is_late chuyển vào weekly_report_versions.

### council_scores

id UUID PK; schedule_id UUID FK; member_id UUID FK; final_score NUMERIC(5,2); notes TEXT; submitted_at TIMESTAMPTZ; status VARCHAR(20); UNIQUE(schedule_id,member_id); CHECK(final_score BETWEEN 0 AND 10).

### final_grades

id UUID PK; enrollment_id UUID FK; policy_version INT; policy_snapshot JSONB; tt_score, advisor_score, council_score, datn_score, final_score NUMERIC(8,4); final_display_score NUMERIC(3,1); grade_status VARCHAR(20); is_current BOOLEAN; locked_at, published_at TIMESTAMPTZ; version INT. Unique partial (enrollment_id) WHERE is_current; nội dung điểm phiên bản LOCKED/PUBLISHED bất biến, chỉ được cập nhật status LOCKED→PUBLISHED và published_at.

## 10.7. Chỉ mục và CHECK khuyến nghị

  -----------------------------------------------------------------------
  CREATE UNIQUE INDEX uq_placement_active\
  ON internship_placements(enrollment_id) WHERE status = \'ACTIVE\';\
  \
  CREATE UNIQUE INDEX uq_thesis_assignment_active\
  ON thesis_assignments(enrollment_id) WHERE status = \'ACTIVE\';\
  \
  CREATE UNIQUE INDEX uq_week_report_current\
  ON weekly_reports(assignment_id, week_no) WHERE is_current = TRUE;\
  \
  CREATE INDEX ix_application_status_post\
  ON internship_applications(posting_id, status);\
  \
  CREATE INDEX ix_weekly_due_status\
  ON weekly_reports(due_at, status);\
  \
  CREATE INDEX ix_audit_entity_time\
  ON audit_logs(entity, entity_id, created_at DESC);
  -----------------------------------------------------------------------

  -----------------------------------------------------------------------

Quyết định V1.2: bắt buộc tách bảng phiên bản topic_proposal_versions, weekly_report_versions, thesis_submission_versions; bảng chính giữ một dòng định danh, current_version_id và trạng thái tổng hợp. Các FK của weekly_reviews, weekly_report_evidences và approval_events phải ghi version_id đã đánh giá. Ràng buộc DDL, index và transaction ở PHỤ LỤC F; không dùng phương án is_current cho nhiều dòng weekly_reports.

## 10.8. Mở rộng cơ sở dữ liệu: đăng nhập, phiên, hồ sơ và đặt lại mật khẩu

Tái sử dụng users, roles, user_roles, student_profiles, staff_profiles, enterprise_members, files và audit_logs. Ba bảng auth được bổ sung là auth_sessions, auth_action_tokens, user_settings. V1.1 có 49 bảng logic; V1.2 bổ sung 8 bảng học vụ/phiên bản/phản biện/biên bản/điều chỉnh điểm, tổng 57 bảng logic. Thống nhất models, migration và API theo PHỤ LỤC F--H.

  --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **BẢNG / PHẦN MỞ RỘNG**     **CỘT ĐỀ XUẤT (KIỂU DỮ LIỆU) & RÀNG BUỘC**
  --------------------------- ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  users (mở rộng)             id uuid PK; email citext UNIQUE (hoặc unique lower(email)); username varchar UNIQUE; password_hash text; status varchar; email_verified_at timestamptz; password_changed_at timestamptz; failed_login_count int; locked_until timestamptz; last_login_at timestamptz; avatar_file_id uuid FK NULL.

  auth_sessions (mới)         id uuid PK; user_id uuid FK → users; refresh_token_hash char(64); family_id uuid; created_at, expires_at, last_seen_at, revoked_at timestamptz; ip_address inet NULL; user_agent varchar; revoke_reason varchar; UNIQUE refresh_token_hash.

  auth_action_tokens (mới)    id uuid PK; user_id uuid FK → users; token_hash char(64) UNIQUE; purpose enum/varchar \[RESET_PASSWORD, ACCOUNT_INVITE, VERIFY_EMAIL, CHANGE_EMAIL\]; expires_at, used_at, created_at timestamptz; metadata_json jsonb; requested_ip inet.

  user_settings (mới)         user_id uuid PK/FK → users; preferred_language varchar(10); theme varchar(12); email_notifications boolean; security_notifications boolean; timezone varchar(64); updated_at timestamptz.

  profiles (giữ nguyên)       student_profiles quản lý mã SV, lớp/ngành; staff_profiles quản lý mã cán bộ/khoa; enterprise_members quản lý vai trò trong DN. Trường liên hệ được phép sửa đặt tại bảng hồ sơ phù hợp hoặc users tùy một nguồn dữ liệu thống nhất.

  audit_logs, notifications   Tái dùng cho lịch sử đăng nhập, thay đổi hồ sơ, gửi thư đặt lại, sự kiện thu hồi phiên; tuyệt đối không ghi raw token/mật khẩu/secret vào payload log.
  --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

### 10.8.1. Ràng buộc và truy vấn đề xuất

-   Mỗi username/email là duy nhất, được chuẩn hóa chữ thường trước khi tìm; email thay đổi chỉ có hiệu lực sau xác minh, không cho trùng với email tài khoản khác.

-   Token hành động có expiry, used_at và purpose; thay mật khẩu dùng UPDATE \... WHERE used_at IS NULL AND expires_at \> now() trong transaction để đảm bảo dùng một lần.

-   auth_sessions.revoked_at có thể nullable; token refresh bị thu hồi hoặc hết hạn tuyệt đối không thể cấp access mới. Dùng chỉ mục (user_id, revoked_at, expires_at).

-   Một tài khoản có thể có nhiều roles; quyền đặc biệt theo khoa/học phần/DN tra từ bảng quan hệ nghiệp vụ, không tin giá trị role hiển thị ở client.

  -------------------------------------------------------------------------
  \-- DDL tối giản minh họa bổ sung (PostgreSQL, tên cột tùy migration):\
  CREATE TABLE auth_sessions (\
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),\
  user_id uuid NOT NULL REFERENCES users(id),\
  refresh_token_hash char(64) NOT NULL UNIQUE,\
  family_id uuid NOT NULL,\
  created_at timestamptz NOT NULL DEFAULT now(),\
  expires_at timestamptz NOT NULL,\
  last_seen_at timestamptz,\
  revoked_at timestamptz,\
  ip_address inet,\
  user_agent varchar(500),\
  revoke_reason varchar(40),\
  CONSTRAINT ck_session_dates CHECK (expires_at \> created_at)\
  );\
  CREATE INDEX ix_auth_sessions_user_active\
  ON auth_sessions(user_id, revoked_at, expires_at);\
  CREATE TABLE auth_action_tokens (\
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),\
  user_id uuid NOT NULL REFERENCES users(id),\
  token_hash char(64) NOT NULL UNIQUE,\
  purpose varchar(25) NOT NULL\
  CHECK (purpose IN (\'RESET_PASSWORD\',\'ACCOUNT_INVITE\',\
  \'VERIFY_EMAIL\',\'CHANGE_EMAIL\')),\
  created_at timestamptz NOT NULL DEFAULT now(),\
  expires_at timestamptz NOT NULL,\
  used_at timestamptz,\
  metadata_json jsonb NOT NULL DEFAULT \'{}\'::jsonb\
  );\
  CREATE INDEX ix_action_tokens_user_purpose\
  ON auth_action_tokens(user_id, purpose, expires_at);
  -------------------------------------------------------------------------

  -------------------------------------------------------------------------

Triển khai Alembic theo 2 bước: (1) thêm bảng/column nullable và backfill username/email; (2) kiểm tra trùng, tạo UNIQUE/CHECK và chuyển required column sang NOT NULL. Kiểm thử migration trên cơ sở dữ liệu giả lập có sinh viên đã có tài khoản và doanh nghiệp liên kết.

# 11. THIẾT KẾ REST API VÀ PAYLOAD

## 11.1. Quy ước chung

API prefix /api/v1; token qua Authorization: Bearer; các đường dẫn danh sách hỗ trợ ?page=&page_size=&sort=&status=&search=. Response thống nhất {data, meta}, lỗi {error:{code,message,details,request_id}}; 400 cho input nghiệp vụ sai, 401 chưa đăng nhập, 403 thiếu quyền, 404 không thuộc phạm vi/không tồn tại, 409 tranh chấp trạng thái, 422 không hợp lệ schema, 429 quá giới hạn. Xác thực owner/department tại service trước khi query tải file.

## 11.2. Catalog endpoint

  ----------------------------------------------------------------------------------------------------------------------------------------------------------------
  **METHOD**              **ENDPOINT VÍ DỤ**                                                                   **QUYỀN CHÍNH**
  ----------------------- ------------------------------------------------------------------------------------ ---------------------------------------------------
  POST                    /auth/login; /auth/refresh; /auth/logout                                             Auth

  GET/PATCH               /me; POST /me/change-password; GET/PATCH /me/settings                                Tài khoản

  GET/POST                /admin/users; /academic/terms; /academic/offerings                                   Admin/Đào tạo

  GET/POST                /academic/enrollments/import; /academic/enrollments                                  Đào tạo

  GET/POST                /enterprises; /enterprise-partnerships                                               Khoa

  PATCH                   /enterprise-partnerships/{id}/approve                                                Khoa

  GET/POST                /internship-postings                                                                 DN/SV

  PATCH                   /internship-postings/{id}/submit; /internship-postings/{id}/moderate                 DN gửi duyệt; Khoa APPROVE/REJECT trước công khai

  POST                    /internship-postings/{id}/apply                                                      SV

  GET                     /internship-postings/{id}/applications                                               DN

  PATCH                   /internship-applications/{id}/decision                                               DN

  POST                    /internship-applications/{id}/confirm                                                SV

  POST                    /external-company-requests                                                           SV

  PATCH                   /external-company-requests/{id}/review                                               Khoa

  GET/POST                /internship-placements; /internship-placements/{id}/transfer                         Khoa

  POST                    /internship-placements/{id}/final-submission                                         SV

  POST                    /internship-placements/{id}/evaluation                                               DN/Khoa

  PATCH                   /internship-submissions/{id}/verify                                                  Khoa

  POST                    /internship-placements/{id}/grade                                                    Khoa

  GET/POST                /thesis/topics; /thesis/proposals                                                    SV/GVHD

  PATCH                   /thesis/proposals/{id}/advisor-review                                                GVHD

  PATCH                   /thesis/proposals/{id}/faculty-approve                                               Khoa

  POST                    /thesis/assignments; /thesis/assignments/{id}/change-request                         Khoa/SV

  GET                     /thesis/assignments/{id}/weekly-calendar                                             SV/GVHD

  PUT                     /thesis/assignments/{id}/weekly-reports/{week_no}                                    SV

  POST                    /weekly-reports/{id}/submit                                                          SV

  POST                    /weekly-reports/{id}/review                                                          GVHD

  POST                    /weekly-reports/{id}/versions; /weekly-reports/{id}/submit                           SV

  POST                    /thesis/assignments/{id}/submissions; /thesis/submissions/{id}/submit                SV

  POST                    /thesis/assignments/{id}/advisor-evaluation                                          GVHD

  GET/POST                /defense/panels; /defense/schedules                                                  Khoa

  POST                    /defense/schedules/{id}/scores                                                       HĐ

  PATCH                   /defense/schedules/{id}/close                                                        Thư ký/Khoa

  POST                    /grades/recalculate; /grades/{id}/approve; /grades/{id}/lock; /grades/{id}/publish   Đào tạo -- theo state machine V1.2

  GET                     /grades/me; /grades/exports.xlsx                                                     SV/Đào tạo

  POST                    /grades/{id}/appeals                                                                 SV

  PATCH                   /grade-appeals/{id}/resolve                                                          Đào tạo

  POST                    /files/upload                                                                        Vai trò hợp lệ

  GET                     /files/{id}/download                                                                 Chủ sở hữu/được ủy quyền

  GET                     /dashboard/{role}; /reports/overview                                                 Theo vai trò
  ----------------------------------------------------------------------------------------------------------------------------------------------------------------

## 11.3. Ví dụ payload: sinh viên tự đăng ký doanh nghiệp

  -----------------------------------------------------------------------------------
  POST /api/v1/external-company-requests\
  {\
  \"enrollment_id\": \"uuid\",\
  \"company\": {\"name\": \"Công ty ABC\", \"tax_code\": \"\...\",\
  \"address\": \"\...\", \"contact_name\": \"\...\", \"contact_email\": \"\...\"},\
  \"position\": \"Thực tập lập trình viên\",\
  \"start_date\": \"2027-02-01\", \"end_date\": \"2027-04-30\",\
  \"acceptance_file_id\": \"uuid\",\
  \"work_description\": \"Xây dựng và kiểm thử ứng dụng\"\
  }\
  → 201 {\"data\": {\"id\": \"uuid\", \"status\": \"SUBMITTED\"}}
  -----------------------------------------------------------------------------------

  -----------------------------------------------------------------------------------

## 11.4. Ví dụ payload: nộp báo cáo tuần

  ------------------------------------------------------------------------------
  PUT /api/v1/thesis/assignments/{id}/weekly-reports/3\
  {\
  \"completed_tasks\": \"Đã hoàn thành API đăng nhập và phân quyền\",\
  \"issues\": \"Cần tối ưu hóa truy vấn báo cáo\",\
  \"next_plan\": \"Viết kiểm thử và giao diện dashboard\",\
  \"progress_percent\": 32,\
  \"evidences\": \[\
  {\"type\": \"GITHUB\", \"url\": \"https://github.com/\.../commit/abc123\"},\
  {\"type\": \"FILE\", \"file_id\": \"uuid\"}\
  \]\
  }\
  → 200 {\"data\": {\"id\": \"uuid\", \"status\": \"DRAFT\", \"version\": 1}}\
  POST /api/v1/weekly-reports/{id}/submit → SUBMITTED
  ------------------------------------------------------------------------------

  ------------------------------------------------------------------------------

## 11.5. Ví dụ response điểm

  -----------------------------------------------------------------------
  GET /api/v1/grades/me\
  {\
  \"data\": {\
  \"internship_credits\": 4, \"thesis_credits\": 8,\
  \"internship_weight\": 0.40, \"thesis_weight\": 0.60,\
  \"advisor_weight\": 0.40, \"council_weight\": 0.60,\
  \"internship_score\": 8.00, \"advisor_score\": 9.00,\
  \"council_score\": 7.50, \"thesis_score\": 8.10,\
  \"final_score\": 8.10, \"status\": \"PUBLISHED\",\
  \"policy_version\": 1\
  }\
  }
  -----------------------------------------------------------------------

  -----------------------------------------------------------------------

## 11.6. REST API: xác thực, hồ sơ và khôi phục mật khẩu

  --------------------------------------------------------------------------------------------------------------------------------------------------
  **METHOD**   **ENDPOINT**                **ĐẦU VÀO / ĐẦU RA, QUYỀN**
  ------------ --------------------------- ---------------------------------------------------------------------------------------------------------
  POST         /auth/login                 {identifier, password} → {access_token, token_type, expires_in}; set refresh cookie, tạo auth_sessions.

  POST         /auth/refresh               Refresh cookie + CSRF protection khi áp dụng → JWT mới + refresh cookie quay vòng.

  POST         /auth/logout                Revoke phiên hiện tại, clear cookie; cần xác thực hoặc cookie refresh hợp lệ.

  POST         /auth/logout-all            Revoke toàn bộ phiên của tài khoản; yêu cầu đăng nhập và xác thực lại nếu nhạy cảm.

  POST         /auth/forgot-password       {identifier} → 202 + thông báo chung; không trả token/link hoặc tiết lộ tài khoản.

  POST         /auth/reset-password        {token, new_password, confirm_password} → reset mật khẩu dùng token một lần.

  POST         /auth/accept-invitation     {token, new_password} → kích hoạt INVITED; kiểm tra purpose=ACCOUNT_INVITE.

  GET          /me                         Thông tin người dùng, hồ sơ vai trò, scopes, field_editable; không trả bí mật.

  PATCH        /me                         Cập nhật whitelist: phone, avatar_file_id, bio, preferred_contact; không nhận quyền/học vụ.

  POST         /me/change-password         {current_password, new_password} → thay đổi + revoke phiên theo policy.

  GET          /me/sessions                Danh sách phiên của chính mình; không trả refresh_token_hash.

  DELETE       /me/sessions/{session_id}   Chỉ thu hồi phiên có user_id trùng chủ tài khoản.

  GET/PATCH    /me/settings                Đọc/sửa theme, language, notification preferences.

  POST         /me/request-email-change    Yêu cầu xác minh email mới, không sửa trực tiếp trường email chính.

  POST         /auth/verify-email          {token} → xác minh email theo purpose, dùng một lần.
  --------------------------------------------------------------------------------------------------------------------------------------------------

### 11.6.1. Ví dụ payload và phản hồi

  --------------------------------------------------------------------------------
  POST /api/v1/auth/login\
  {\"identifier\":\"sv20260001\", \"password\":\"\<password\>\"}\
  HTTP 200\
  {\"access_token\":\"\<jwt\>\", \"token_type\":\"bearer\", \"expires_in\":900}\
  Set-Cookie: refresh_token=\<opaque\>; HttpOnly; Secure; SameSite=Lax\
  \
  POST /api/v1/auth/forgot-password\
  {\"identifier\":\"sinhvien@truong.edu.vn\"}\
  HTTP 202\
  {\"message\":\"Nếu thông tin hợp lệ, hướng dẫn đã được gửi.\"}\
  \
  PATCH /api/v1/me\
  Authorization: Bearer \<access_token\>\
  {\"phone\":\"09xxxxxxxx\", \"bio\":\"Quan tâm hệ thống thông tin\"}\
  HTTP 200\
  {\"id\":\"\<uuid\>\", \"phone\":\"09xxxxxxxx\", \"bio\":\"\...\"}
  --------------------------------------------------------------------------------

  --------------------------------------------------------------------------------

Mã lỗi chuẩn: 400 VALIDATION_ERROR; 401 INVALID_CREDENTIALS/TOKEN_INVALID; 403 FORBIDDEN; 409 CONFLICT (email đã dùng/đụng phiên); 429 TOO_MANY_REQUESTS. Không phân biệt "email không tồn tại" và "tài khoản bị khóa" trong response công khai. OpenAPI phải đánh dấu endpoint public/protected đúng với quyền thực tế.

# 12. THIẾT KẾ GIAO DIỆN VÀ TRẢI NGHIỆM

## 12.1. Hệ thống điều hướng theo vai trò

  ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **CỔNG**                **MÀN HÌNH CHÍNH**                                                                                   **TÁC VỤ NỔI BẬT**
  ----------------------- ---------------------------------------------------------------------------------------------------- ----------------------------------------------------------
  Sinh viên               Dashboard; cơ hội TT; CV và đơn ứng tuyển; DN tự tìm; hồ sơ TT; đề tài; báo cáo tuần; bảo vệ; điểm   Nút hành động tiếp theo, deadline, upload, xem phản hồi.

  Doanh nghiệp            Dashboard; hồ sơ pháp nhân; tin tuyển; ứng viên; phỏng vấn/tuyển chọn; danh sách SV TT; phiếu điểm   Chỉ tin và CV do DN sở hữu.

  GVHD                    Dashboard; danh sách SV; đề tài cần duyệt; timeline báo cáo tuần; hồ sơ cuối kỳ; phiếu chấm          Lọc theo tuần, trạng thái đạt/chưa đạt, tải GitHub/file.

  Khoa                    Dashboard; duyệt DN; doanh nghiệp liên kết; phân công GVHD; đề tài; hội đồng; điểm; thống kê         Hàng đợi duyệt, lịch bảo vệ, cảnh báo quá hạn.

  Đào tạo                 Đợt, điều kiện học phần, danh sách nhập, grading policies, khóa công bố điểm, phúc khảo              Đối soát mọi thành phần trước khi phát hành.

  Hội đồng                Lịch bảo vệ; hồ sơ được giao; rubric chấm; biên bản; ký xác nhận                                     Chấm độc lập, chỉ thấy SV trong phiên được phân.

  Admin                   Tài khoản, vai trò, cấu hình, audit, backup, giám sát                                                Không mặc nhiên chấm thay học vụ.
  ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

## 12.2. Dashboard sinh viên (ưu tiên thiết kế)

Hiển thị 2 thẻ tiến độ độc lập: "THỰC TẬP" (nơi tiếp nhận, hồ sơ cuối kỳ, điểm) và "ĐỒ ÁN" (đề tài, GVHD, tuần hiện tại, nhận xét chờ sửa, lịch bảo vệ). Không đặt báo cáo tuần trong thẻ thực tập. Thanh tiến trình là biểu diễn trạng thái, không dùng phần trăm dựa trên số file đã tải.

## 12.3. Tính năng bảng biểu

-   Bảng danh sách có phân trang máy chủ, lọc khoa/ngành/lớp/đợt/trạng thái, xuất bảng hiện tại hoặc toàn đợt theo quyền.

-   Upload nhiều file có progress, hiển thị tên/size/checksum, xem trước PDF/ảnh và tải DOCX; thông báo rõ khi từ chối tệp.

-   Form trình bày lỗi theo trường, cảnh báo rời trang khi chưa lưu, xác nhận trước duyệt/từ chối/khóa điểm.

-   Timeline phản hồi hằng tuần và lịch sử các lần sửa; thông báo hai chiều, đánh dấu đã đọc.

-   Accessibility cơ bản: tương phản, điều hướng bàn phím, nhãn form, phân biệt trạng thái bằng cả chữ và màu.

## 12.4. Component gợi ý

Shared: AppShell, RoleGuard, StatusBadge, DataTable, EntityDrawer, ApprovalModal, FileUploadDropzone, FilePreview, Timeline, RubricForm, GradeBreakdown, DeadlineCountdown, AuditHistory, EmptyState, ConfirmDialog. Trang báo cáo tuần gồm editor văn bản, evidence list, nút Save Draft/Submit và panel nhận xét GVHD.

## 12.5. Thiết kế màn hình đăng nhập, hồ sơ và quên mật khẩu

  --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **ROUTE / MÀN HÌNH**                  **THÀNH PHẦN VÀ TƯƠNG TÁC**
  ------------------------------------- ------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  /login -- Đăng nhập                   Logo trường; tiêu đề hệ thống; identifier, password, show/hide, nút Đăng nhập, Quên mật khẩu; thông báo lỗi chung; trạng thái loading; không tự điền password vào URL.

  /forgot-password -- Yêu cầu đặt lại   Email/mã định danh; thông báo chung sau gửi; liên kết quay về đăng nhập; cooldown gửi lại để hạn chế spam.

  /reset-password -- Đặt lại            Nhập mật khẩu mới + xác nhận; hiển thị yêu cầu mật khẩu; kiểm tra token hợp lệ phía server; báo link hết hạn và hướng dẫn gửi lại.

  /account/activate -- Kích hoạt        Trang mở từ email lời mời: đặt mật khẩu lần đầu, chấp nhận điều khoản; không cho đổi quyền hoặc doanh nghiệp liên kết.

  /me -- Hồ sơ của tôi                  Avatar, họ tên, mã SV/mã cán bộ, khoa/lớp hoặc DN; nhãn readonly; các trường chỉnh sửa; nút Lưu / Hủy / Gửi xác minh email.

  /me/security -- Bảo mật               Đổi mật khẩu; đăng xuất các thiết bị; danh sách phiên; thông báo hoạt động đăng nhập bất thường nếu có.

  /me/settings -- Cài đặt               Ngôn ngữ, chủ đề màu, nhận thông báo tiến độ đồ án/nhắc hạn; không có lựa chọn báo cáo thực tập tuần.
  --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

Điều hướng đề xuất: mọi dashboard có avatar/menu tài khoản ở góc phải → "Hồ sơ cá nhân", "Bảo mật", "Đăng xuất". Các route /me/\* là protected route; khi JWT hết hạn, TanStack Query xóa cache người dùng và chuyển về /login. Form dùng React Hook Form + Zod; Axios interceptor gửi Bearer access token trong bộ nhớ và chỉ thử refresh một lần, tránh vòng lặp 401. Route reset không tự động đăng nhập người dùng sau khi đổi mật khẩu.

# 13. QUẢN LÝ FILE, GITHUB, XUẤT NHẬP

## 13.1. Phân loại tệp

  --------------------------------------------------------------------------------------------------------------------------------------
  **LOẠI**                **ĐỊNH DẠNG ĐỀ XUẤT**                                                           **GIỚI HẠN BAN ĐẦU**
  ----------------------- ------------------------------------------------------------------------------- ------------------------------
  CV                      PDF, DOCX                                                                       10 MB/tệp

  Đề xuất đề tài          DOCX (yêu cầu theo đề bài), PDF xem trước (tùy chọn)                            20 MB/tệp

  Phiếu doanh nghiệp      PDF, PNG, JPG, DOCX                                                             15 MB/tệp

  Báo cáo TT/ĐATN         PDF, DOCX                                                                       30 MB/tệp

  Minh chứng tuần         PDF, DOCX, PNG/JPG; ZIP chỉ khi cần                                             30 MB/tệp, số lượng cấu hình

  Mã nguồn, video demo    Ưu tiên repository URL / link riêng tư có kiểm soát, link google drive public   Không lưu video lớn trong DB
  --------------------------------------------------------------------------------------------------------------------------------------

Các giới hạn là giá trị đề xuất để cấu hình. Xác thực nội dung và MIME thực, chống phần mở rộng kép, kiểm tra virus nếu khả thi, giới hạn kích thước/count, đổi tên object bằng UUID; không phục vụ trực tiếp file riêng tư qua thư mục public. Các biện pháp này phù hợp khuyến nghị OWASP \[3\].

## 13.2. Luồng upload và download

Client upload multipart → API xác thực/phân quyền/size/MIME → files.status=QUARANTINED, files.object_key (MinIO/S3) → kiểm tra nội dung/virus → files.status=READY → tham chiếu file_id trong nghiệp vụ. Tệp bị từ chối giữ BLOCKED/FAILED theo thời hạn bảo lưu. Download chỉ được cấp URL ký ngắn hạn sau khi kiểm tra quan hệ nghiệp vụ; không cấp công khai object_key hoặc đường dẫn tĩnh.

## 13.3. GitHub minh chứng đồ án

Ở MVP, lưu URL repository/commit/PR, commit_sha, branch, thời điểm nộp, ghi chú công việc. Kiểm tra URL hợp lệ thuộc host được phép, chống SSRF nếu có tính năng fetch metadata. Chỉ sử dụng GitHub API/token khi người dùng chủ động kết nối và được quyền; không mặc định có thể xem private repository. Đánh giá định tính của GVHD dựa trên cả bài báo cáo và nội dung minh chứng, không suy luận công sức chỉ từ số commit.

## 13.4. Nhập Excel và xuất báo cáo

Nhập sinh viên/lớp/đợt từ template .xlsx: xem thử (preview) → báo lỗi mã SV trùng/sai ngành → xác nhận commit. openpyxl sinh template, import và xuất bảng điểm. Xuất PDF: báo cáo thống kê và phiếu điểm bằng ReportLab hoặc HTML → PDF trình duyệt. Mọi tệp điểm xuất có thời điểm, bộ lọc, người xuất, phiên bản policy. Quyền xem CV không mở rộng theo quyền xuất bảng điểm.

# 14. BẢO MẬT, QUYỀN RIÊNG TƯ VÀ NHẬT KÝ

## 14.1. Đăng nhập -- xác thực -- phân quyền

-   Hash mật khẩu bằng Argon2id (pwdlib\[argon2\]); hỗ trợ bcrypt/passlib để chuyển đổi hash cũ nếu cần. Không lưu mật khẩu thô.

-   Access JWT ngắn hạn (ví dụ 15 phút), refresh token trong HttpOnly + Secure cookie và quay vòng/revoke, kiểm tra exp/iss/aud/jti, chống CSRF cho luồng cookie.

-   Rate-limit đăng nhập/khôi phục, khóa tạm sau nhiều lần sai, xác nhận email, MFA tùy chọn cho quản trị/đào tạo.

-   RBAC kiểm tra role và quyền cấp khoa/DN/đề tài; mọi API download và GET-by-ID phải kiểm object ownership.

-   Audit mọi hành động xem/tải CV nhạy cảm, duyệt hồ sơ, sửa điểm, xuất dữ liệu hàng loạt; hạn chế ghi email/phone/token trong logs.

## 14.2. Luật bảo vệ dữ liệu cá nhân và dữ liệu tuyển dụng

Tài liệu thiết kế cần xét Luật Bảo vệ dữ liệu cá nhân số 91/2025/QH15 có hiệu lực từ 01/01/2026 và Nghị định 356/2025/NĐ-CP cùng ngày \[5\]\[6\]. Thông tin CV, liên hệ sinh viên, điểm học tập và phiếu đánh giá có liên quan dữ liệu cá nhân. Cần thông báo mục đích xử lý; ghi nhận việc chia sẻ CV đúng tin tuyển; cho phép người có quyền yêu cầu truy cập/chỉnh sửa/xóa theo quy định và chính sách lưu trữ có căn cứ; hạn chế việc DN dùng CV vào mục đích khác. Bộ phận phụ trách pháp chế/đào tạo cần rà soát nghĩa vụ cụ thể trước khi vận hành thực tế.

## 14.3. Quy tắc riêng tư cho CV và tài khoản doanh nghiệp

DN không được duyệt toàn bộ danh sách SV của trường, không được tải CV từ tìm kiếm chung và không có quyền truy cập điểm, đề tài hoặc phiếu của nơi khác. Nếu SV rút ứng tuyển, hệ thống cần áp dụng chính sách lưu trữ và thu hồi truy cập phù hợp; không hứa xóa hoàn toàn ngay lập tức khi vẫn tồn tại nghĩa vụ lưu chứng từ. Trường có quyền kiểm tra nhật ký truy cập CV.

## 14.4. Sao lưu, khôi phục và giám sát

Đề xuất: PostgreSQL pg_dump mỗi ngày, test khôi phục định kỳ, retention theo chính sách; object storage có versioning và backup riêng; không nhầm backup database với backup các file. Tách dev/test/prod và bí mật môi trường. Theo dõi số lỗi API, latency, số job nhắc hạn thất bại, dung lượng storage, lỗi nhập bảng điểm. PostgreSQL hướng dẫn nhiều hình thức sao lưu/khôi phục \[7\].

## 14.5. Kiểm soát riêng cho đăng nhập, hồ sơ và đặt lại mật khẩu

  ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **NGUY CƠ**                         **KIỂM SOÁT BẮT BUỘC**
  ----------------------------------- ------------------------------------------------------------------------------------------------------------------------------------------------------------
  Dò tài khoản (enumeration)          Thông báo và HTTP public tương đối đồng nhất ở forgot-password; lỗi đăng nhập chung. Hạn chế khác biệt thời gian xử lý dễ khai thác.

  Brute force / credential stuffing   Rate limit theo IP + identifier, khóa tạm có giới hạn, log đăng nhập sai, captcha theo rủi ro; không khóa vĩnh viễn từ yêu cầu của kẻ lạ.

  Rò token / session hijack           Access token thời hạn ngắn; refresh token chỉ lưu hash trên DB và cookie HttpOnly+Secure; không lưu localStorage; revoke khi logout, reset hoặc đổi quyền.

  CSRF / XSS                          SameSite phù hợp, CSRF token hoặc Origin check khi refresh/logout dùng cookie; encode/escape dữ liệu hồ sơ; CSP theo môi trường.

  Sửa hồ sơ vượt quyền                Pydantic schema tách ProfileRead/ProfileUpdate; whitelist field và kiểm object ownership bằng current_user.id.

  Chiếm quyền qua email               Xác minh email mới trước khi đổi; gửi cảnh báo email cũ; không cho cập nhật trực tiếp quyền, mã SV hoặc email xác thực chỉ bằng PATCH /me.

  Lộ PII qua nhật ký                  Ghi sự kiện, người thao tác và thời điểm; không ghi password, access/refresh token, raw reset token, nội dung CV trong audit.

  Token reset dùng lại                Hash + purpose + expires_at + used_at; cập nhật trong transaction; reset thành công phải thu hồi tất cả refresh sessions cũ.
  ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

Nguồn tham khảo kỹ thuật: OWASP Authentication Cheat Sheet (https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html), OWASP Forgot Password Cheat Sheet (https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html), OWASP Session Management Cheat Sheet (https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html). Các thời hạn 15/20 phút và ngưỡng giới hạn là đề xuất cấu hình cho đồ án, cần xác nhận trước vận hành thực tế.

# 15. YÊU CẦU PHI CHỨC NĂNG VÀ VẬN HÀNH

  -----------------------------------------------------------------------------------------------------------------------------------------------------------
  **MÃ**                  **YÊU CẦU PHI CHỨC NĂNG**   **TIÊU CHÍ ĐỀ XUẤT / CÁCH ĐO**
  ----------------------- --------------------------- -------------------------------------------------------------------------------------------------------
  NFR-01                  Hiệu năng                   P95 API đọc thông thường \< 800 ms ở 100 người dùng đồng thời trong môi trường kiểm thử đã chuẩn hóa.

  NFR-02                  Độ tin cậy                  Upload không nhân đôi bản ghi; mọi giao dịch điểm có rollback khi lỗi.

  NFR-03                  Sẵn sàng                    Mục tiêu 99,5% trong giờ hành chính; công bố rõ cửa sổ bảo trì.

  NFR-04                  Quyền riêng tư              100% file CV và điểm kiểm object-level authorization.

  NFR-05                  Lưu vết                     100% quyết định duyệt và cập nhật điểm có audit trail.

  NFR-06                  Sao lưu                     Sao lưu mỗi ngày; diễn tập phục hồi ít nhất mỗi học kỳ.

  NFR-07                  Quốc tế hóa                 UI tiếng Việt chính; timezone Asia/Ho_Chi_Minh; DB dùng UTC/timestamptz.

  NFR-08                  Quan sát                    Request ID, structured logging, health/readiness checks.

  NFR-09                  Truy cập                    Trang chính dùng được với bàn phím, responsive laptop/mobile.

  NFR-10                  Bảo trì                     DB schema qua Alembic; API có version; OpenAPI mô tả đủ endpoints.

  NFR-11                  Chất lượng dữ liệu          Chặn dữ liệu điểm ngoài 0--10, ngày kết thúc trước ngày bắt đầu.

  NFR-12                  Khả năng mở rộng            Phân trang server-side, index các hàng đợi và lịch; storage không nằm trong DB.
  -----------------------------------------------------------------------------------------------------------------------------------------------------------

## 15.1. Scheduler và notification

Các job chạy mỗi ngày: nhắc doanh nghiệp hết hạn liên kết; nhắc deadline nộp hồ sơ thực tập cuối đợt; nhắc SV nộp báo cáo ĐATN tuần; nhắc GVHD báo cáo chờ duyệt; nhắc phiên hội đồng sắp diễn ra; tổng hợp dashboard đợt. Chạy idempotent, lưu notification deliveries và retry/backoff khi SMTP lỗi. Không gửi nhắc báo cáo tuần thực tập.

## 15.2. Tác vụ quản trị dữ liệu

Phân quyền import theo ngành/khoa, quy trình đối soát mã sinh viên, đối chiếu số lượng hồ sơ và điểm đã công bố; cảnh báo DN trùng MST; báo cáo SV chưa có placement và chưa có đề tài; đánh dấu dữ liệu hết thời gian retention để xử lý theo chính sách. Dashboard nên có thống kê theo kỳ và biểu đồ tỉ lệ duyệt/nộp đúng hạn.

# 16. KIỂM THỬ VÀ TIÊU CHÍ CHẤP NHẬN

## 16.1. Chiến lược kiểm thử

Pytest cho unit business rules và service; integration với PostgreSQL test container; API contract thông qua FastAPI TestClient và Postman/Newman; E2E trình duyệt bằng Playwright nếu còn thời gian. Seed dữ liệu gồm khoa, SV, GVHD, DN liên kết ACTIVE/EXPIRED, DN tự tìm, đề tài, report tuần và HĐ. Dùng fixture cố định thời gian để kiểm tra deadline.

  --------------------------------------------------------------------------------------------------------------------------
  **TEST**                **TÌNH HUỐNG**                             **KẾT QUẢ KỲ VỌNG**
  ----------------------- ------------------------------------------ -------------------------------------------------------
  TC-01                   DN chưa liên kết đăng nhập / đăng tin      Bị từ chối 403 hoặc không có account.

  TC-02                   DN ACTIVE đăng tin và đóng tuyển           Đăng thành công, SV nhìn đúng tin.

  TC-03                   DN A xem CV của ứng viên tin DN B          403/404, audit truy cập bất thường.

  TC-04                   SV tự khai DN và nộp giấy tiếp nhận        Khoa nhận hàng đợi xác minh.

  TC-05                   SV tự khai DN được duyệt                   Placement EXTERNAL được tạo; DN vẫn không có account.

  TC-06                   SV tự khai DN bị từ chối                   Không được tạo placement.

  TC-07                   SV được DN tuyển nhưng chưa xác nhận       Chưa tạo placement ACTIVE.

  TC-08                   SV đăng ký 2 nơi thực tập ACTIVE           Giao dịch thứ hai bị 409 + DB unique.

  TC-09                   SV đang thực tập không nộp báo cáo tuần    Không tồn tại deadline báo cáo TT tuần.

  TC-10                   Nộp báo cáo TT thiếu phiếu DN              Không cho thẩm định COMPLETED/GRADED.

  TC-11                   Phiếu DN do SV tải lên chưa xác minh       Chưa cho khóa điểm TT.

  TC-12                   SV nộp đủ 3 loại hồ sơ TT                  Khoa duyệt và chấm được.

  TC-13                   SV đề xuất đề tài thiếu DOCX               422/400 theo schema.

  TC-14                   GVHD yêu cầu sửa đề tài                    SV được sửa, lưu lịch sử version.

  TC-15                   GVHD giao đề tài thay SV tự đề xuất        Khoa chốt 1 assignment ACTIVE.

  TC-16                   SV được gán hai đề tài cùng đợt            Từ chối 409/unique partial index.

  TC-17                   SV nộp báo cáo tuần với file hoặc GitHub   Ghi đúng week_no, evidence, version.

  TC-18                   SV gửi báo cáo tuần không minh chứng       API từ chối submit.

  TC-19                   GVHD yêu cầu sửa báo cáo tuần              Sinh revision_requests; SV xem được nhận xét.

  TC-20                   GVHD nhận bản sửa                          Giữ version cũ, thay bản current có audit.

  TC-21                   SV không nộp tuần đúng hạn                 Đánh LATE/nhắc; không tự động trừ điểm.

  TC-22                   Thiếu điểm 1 thành viên HĐ bắt buộc        ĐATN INCOMPLETE; chưa xuất FINAL.

  TC-23                   Tính TT=8, GVHD=9, HĐ=7,5                  ĐATN=8,10; tổng=8,06→8,1.

  TC-24                   Trọng số policy thay đổi sau khóa          Bảng điểm cũ không tự đổi.

  TC-25                   Sửa điểm đã LOCKED không qua phúc khảo     Bị 403/409 và có log nếu thử.

  TC-26                   Phúc khảo hợp lệ                           Tạo bản grade version mới, lưu người duyệt.

  TC-27                   SV tải CV bạn không liên quan              403/404.

  TC-28                   Upload file .pdf.exe hoặc quá giới hạn     Từ chối, không ghi storage READY.

  TC-29                   Token hết hạn / refresh bị thu hồi         401, không còn quyền dữ liệu.

  TC-30                   Import Excel có student_code trùng         Hiển thị preview lỗi, không commit nửa vời.
  --------------------------------------------------------------------------------------------------------------------------

## 16.2. Definition of Done cho MVP

-   Đã chạy hết 8 luồng xuyên suốt: DN liên kết, tuyển CV, DN tự tìm, TT hoàn thành, đề tài, báo cáo tuần, bảo vệ, tính điểm.

-   Cơ sở dữ liệu có migration, seed và sơ đồ ERD; 30 test case trên được chạy hoặc có bằng chứng kiểm thử thủ công tương đương.

-   Có ít nhất 6 vai trò chính đăng nhập và các trang dashboard tương ứng.

-   Có Docker Compose chạy được các thành phần; README hướng dẫn khởi động; Postman collection hoặc OpenAPI docs.

-   Có kiểm thử phân quyền CV, điểm và file; có screenshot minh họa, video demo và số liệu mẫu (không dùng dữ liệu thật).

## 16.3. Bộ kiểm thử chức năng tài khoản (bổ sung TC-31 đến TC-48)

  ----------------------------------------------------------------------------------------------------------------------------------------------
  **TEST**   **TÌNH HUỐNG**                                                 **KẾT QUẢ MONG ĐỢI**
  ---------- -------------------------------------------------------------- --------------------------------------------------------------------
  TC-31      Sinh viên ACTIVE đăng nhập bằng mã SV/email và mật khẩu đúng   200, tạo phiên, đúng role và dashboard.

  TC-32      Đăng nhập bằng email không có hoặc mật khẩu sai                Cùng thông báo chung 401; không lộ email có tồn tại.

  TC-33      Tài khoản DN chưa liên kết/đình chỉ truy cập tuyển dụng        Không được đăng tin/xem CV; quyền còn hiệu lực được kiểm server.

  TC-34      Người dùng đa vai trò chọn ngữ cảnh khác                       Không có hành động ngoài scopes được cấp.

  TC-35      Gửi forgot-password cho email tồn tại và không tồn tại         202 cùng nội dung, không trả token/đường dẫn.

  TC-36      Reset với token hợp lệ trước hạn                               Mật khẩu mới hoạt động, token đánh dấu used, session cũ bị revoke.

  TC-37      Reset bằng token đã hết hạn hoặc đã dùng                       Bị từ chối, giữ nguyên mật khẩu.

  TC-38      Hai request reset đồng thời với cùng token                     Tối đa 1 request thành công trong transaction.

  TC-39      Tài khoản bị SUSPENDED thực hiện reset password                Không mở khóa hoặc kích hoạt ngoài quy trình.

  TC-40      Sinh viên PATCH /me sửa phone và bio                           Lưu đúng hồ sơ của SV; có audit.

  TC-41      Sinh viên PATCH /me gán role=ADMIN hoặc sửa student_code       403/422 hoặc bỏ trường theo policy, dữ liệu gốc không đổi.

  TC-42      DN A PATCH /me hoặc GET session của DN B                       403/404, không lộ thông tin.

  TC-43      Đổi email chưa xác thực qua link mới                           Email đăng nhập cũ vẫn hoạt động; chưa thay email chính.

  TC-44      Đổi mật khẩu sai current_password                              Không đổi hash, trả lỗi phù hợp.

  TC-45      Logout rồi dùng lại refresh token                              Không refresh được, yêu cầu đăng nhập lại.

  TC-46      Reuse refresh token sau rotation                               Phát hiện sử dụng lại, revoke session/family.

  TC-47      Đổi quyền quản trị khi người dùng đang đăng nhập               Phiên cũ không còn quyền cao, backend trả 403.

  TC-48      Nhập file avatar giả MIME, quá dung lượng                      Bị chặn, không lưu tệp lạ như avatar hợp lệ.
  ----------------------------------------------------------------------------------------------------------------------------------------------

Kiểm thử tự động: Pytest cho auth_service và validators, FastAPI TestClient với PostgreSQL test DB, kiểm tra transaction reset đồng thời; React Testing Library/Vitest cho form; Postman collection cho /auth/\* và /me/\*; Playwright E2E cho login → profile → logout và forgot → reset → login. Bổ sung fixture users ACTIVE/INVITED/SUSPENDED, DN liên kết ACTIVE/EXPIRED, token expired/used và nhiều phiên cùng tài khoản.

# 17. KẾ HOẠCH TRIỂN KHAI, MVP VÀ MỞ RỘNG

## 17.1. Lộ trình tham khảo 16 tuần

  ------------------------------------------------------------------------------------------------------------------------------
  **THỜI GIAN**           **CÔNG VIỆC**                                                    **SẢN PHẨM**
  ----------------------- ---------------------------------------------------------------- -------------------------------------
  Tuần 1--2               Chốt yêu cầu, BPMN/use case, cấu hình Git/Docker, schema V1      Tài liệu SRS, ERD, backlog, repo

  Tuần 3--4               Auth/RBAC, khoa/lớp/SV/GVHD, học kỳ/đợt, import Excel            Admin/đào tạo + seed dữ liệu

  Tuần 5--6               DN liên kết, đăng tuyển, CV, ứng tuyển, duyệt hồ sơ              Luồng DN đối tác chạy đủ

  Tuần 7--8               DN tự tìm, placement, nộp TT cuối đợt, xác thực phiếu, điểm TT   Hoàn thành module thực tập

  Tuần 9--10              Đề tài SV, GVHD giao, duyệt 2 cấp, tiến độ & tuần                Hoàn thành đề tài và weekly reports

  Tuần 11--12             GVHD review tuần, yêu cầu sửa; nộp cuối kỳ và chấm GVHD          Module GVHD kiểm thử được

  Tuần 13--14             Hội đồng, lịch, rubric, điểm HĐ, tổng hợp/khóa/công bố           Luồng điểm xuyên suốt

  Tuần 15                 Dashboard, Excel/PDF, audit, bảo mật, test e2e                   Bản release candidate

  Tuần 16                 Tài liệu triển khai, demo, tối ưu, dự phòng lỗi, báo cáo         Bản bàn giao và thuyết minh
  ------------------------------------------------------------------------------------------------------------------------------

## 17.2. Ưu tiên MVP / giai đoạn 2

  -------------------------------------------------------------------------------------------------------
  **MVP BẮT BUỘC**                                 **GIAI ĐOẠN 2 / NÂNG CAO**
  ------------------------------------------------ ------------------------------------------------------
  Auth/RBAC + học vụ tối thiểu                     SSO/SIS tích hợp chính thức

  Quan hệ DN liên kết, tuyển dụng, CV, DN tự tìm   Tích hợp lịch phỏng vấn, gợi ý tin thực tập

  Nộp TT cuối kỳ và phiếu DN                       Tích hợp ký số/kiểm chứng doanh nghiệp tự động

  Đề tài cá nhân, đề xuất/giao/duyệt               AI nhận dạng trùng đề tài theo ngữ nghĩa

  Báo cáo tuần, minh chứng, feedback               GitHub OAuth + phân tích commit và chất lượng CI

  Hội đồng, chấm điểm, Excel và kiểm thử           Điều phối lịch tối ưu tự động, dashboard BI nâng cao
  -------------------------------------------------------------------------------------------------------

## 17.3. Ước lượng khối lượng

Đồ án làm cá nhân nên ưu tiên tối đa 6--8 nhóm chức năng MVP và các luồng demo có dữ liệu thật giả lập. Các module nâng cao như AI, SSO và phân tích repository không nên đi trước phần nghiệp vụ lõi. Chỉ triển khai cơ chế chính sách điểm có thể cấu hình ở mức vừa đủ; chuẩn hóa thuật toán tính và khóa điểm trước khi thiết kế báo cáo thống kê nâng cao.

# 18. RỦI RO, GIẢ ĐỊNH VÀ QUYẾT ĐỊNH CẦN CHỐT

  ----------------------------------------------------------------------------------------------------------------------------------
  **RỦI RO / GIẢ ĐỊNH**                     **ẢNH HƯỞNG**                     **GIẢI PHÁP**
  ----------------------------------------- --------------------------------- ------------------------------------------------------
  Trường thay tỷ trọng hoặc điều kiện đạt   Điểm có thể sai nếu hard-code     Policy version + snapshot theo đợt.

  Phiếu đánh giá DN tự tìm khó xác thực     Điểm TT thiếu tin cậy             Bằng chứng tiếp nhận + kiểm tra thủ công + audit.

  Công ty liên kết hết hạn giữa đợt         Tranh chấp quyền lợi SV           Không xóa placement cũ; quyết định tiếp tục/chuyển.

  Đề tài bị đổi muộn                        Mất liên kết báo cáo tuần cũ      Phiên bản hóa đề tài và quy trình đổi được duyệt.

  Hội đồng không đủ thành viên              Điểm không thể tính               Trạng thái INCOMPLETE và cơ chế thay thế thành viên.

  File quá lớn / mã độc                     Gián đoạn dịch vụ/rò rỉ           Storage riêng + whitelist/MIME/size/virus scan.

  Xem CV vượt thẩm quyền                    Rò rỉ dữ liệu cá nhân             Object-level checks và log mọi download.

  Thời gian phát triển hạn chế              MVP dàn trải, ít chức năng chạy   Chia milestone theo luồng ưu tiên.

  Hệ thống chấm điểm thay quy chế trường    Sai vận hành thực tế              Họp xác nhận và ban hành policy trước UAT.
  ----------------------------------------------------------------------------------------------------------------------------------

## 18.1. Bộ mặc định triển khai V1.2 (cấu hình và cần trường phê duyệt trước dùng thực tế)

> 1\. Điểm TT = điểm trên phiếu DN được khoa xác minh và phê duyệt, thang 0--10; không cộng điểm khoa riêng trong mặc định V1.2.
>
> 2\. Mặc định thành phần: TT 40%, ĐATN 60%; nội bộ ĐATN: GVHD 40%, hội đồng 60%; policy snapshot theo offering.
>
> 3\. Ngưỡng mẫu TT, ĐATN, HĐ và FINAL: ≥ 5,0 sau làm tròn một chữ số HALF_UP. Vắng có lý do được hoãn; vắng không lý do chỉ ghi 0 sau quyết định; tối đa 1 lượt bảo vệ lại/đợt, có thể cấu hình.
>
> 4\. Duyệt đề tài hai cấp: GVHD duyệt chuyên môn, khoa duyệt chính thức; một sinh viên một assignment ACTIVE, mỗi topic tối đa một assignment ACTIVE/đợt.
>
> 5\. Báo cáo theo lịch tuần; mặc định cho tối đa 3 lần nộp sửa/tuần và 7 ngày sau nhận xét; gia hạn do GVHD đề xuất, khoa xác nhận nếu vượt mốc chung; trễ không tự cấm bảo vệ.
>
> 6\. Hội đồng mặc định 3 người bắt buộc; điểm HĐ là trung bình ba phiếu đủ rubric. Thiếu thành viên: tạm hoãn chốt hoặc khoa phân người thay thế, có lịch sử.
>
> 7\. Biểu mẫu CV, đề xuất DOCX, báo cáo TT, phiếu DN, rubric GVHD/HĐ định nghĩa template version; các tệp đã nộp luôn giữ template version gốc.
>
> 8\. CV ứng tuyển lưu 24 tháng sau kết thúc đợt (mặc định đề xuất), sau đó ẩn/xóa theo quy chế dữ liệu; bảng điểm/biên bản học vụ lưu theo quy định trường; quyền xem CV hết khi đóng đợt hoặc DN mất quyền.

# 19. KẾT LUẬN VÀ NGUỒN THAM KHẢO

Thiết kế đề xuất đảm bảo hệ thống quản lý được một học phần tích hợp trong khi vẫn có hai hành trình chuyên môn khác nhau: thực tập ưu tiên minh chứng kết thúc đợt và điểm đánh giá doanh nghiệp; đồ án ưu tiên đề tài cá nhân, tiến độ tuần, phản hồi GVHD, hội đồng và chấm điểm đa nguồn. Cấu trúc quan hệ rõ ràng, cơ chế quyền theo đối tượng, lưu vết và cấu hình trọng số giúp hệ thống có thể phát triển từ đồ án môn học thành nền tảng thử nghiệm thực tế.

## 19.1. Tài liệu tham khảo chính

**\[1\] FastAPI -- Request Files ---** https://fastapi.tiangolo.com/tutorial/request-files/

**\[2\] FastAPI -- OAuth2 with Password, JWT and Argon2 ---** https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/

**\[3\] OWASP -- File Upload Cheat Sheet ---** https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html

**\[4\] SQLAlchemy -- Using the Session, ORM 2.x ---** https://docs.sqlalchemy.org/en/20/orm/session.html

**\[5\] Luật số 91/2025/QH15 -- Luật Bảo vệ dữ liệu cá nhân ---** https://vanban.chinhphu.vn/?classid=1&docid=214590&orggroupid=1&pageid=27160

**\[6\] Nghị định 356/2025/NĐ-CP -- Hướng dẫn Luật BVDLCN ---** https://vanban.chinhphu.vn/?classid=1&docid=216387&pageid=27160&typegroupid=4

**\[7\] PostgreSQL -- Backup and Restore ---** https://www.postgresql.org/docs/current/backup.html

**\[8\] Alembic -- Autogenerate Migrations ---** https://alembic.sqlalchemy.org/en/latest/autogenerate.html

**\[9\] Pydantic -- Documentation ---** https://docs.pydantic.dev/latest/

**\[10\] React -- Documentation ---** https://react.dev/

**\[11\] TanStack Query -- Documentation ---** https://tanstack.com/query/latest

**\[12\] PostgreSQL -- Official Documentation ---** https://www.postgresql.org/docs/

Ngày tham chiếu: 13/11/2026. Chính sách điểm và quy trình hành chính là phương án phân tích, cần kiểm chứng với quy chế chính thức của đơn vị triển khai.

# PHỤ LỤC A. BIỂU MẪU NGHIỆP VỤ ĐỀ XUẤT

## A.1. Phiếu đăng ký doanh nghiệp tự tìm

  --------------------------------------------------------------------------------------------------------------
  **NHÓM**                            **TRƯỜNG THÔNG TIN TRONG FORM**
  ----------------------------------- --------------------------------------------------------------------------
  Sinh viên                           Mã SV, họ tên, lớp, ngành, email, điện thoại (tự lấy từ hồ sơ).

  Doanh nghiệp                        Tên đầy đủ, MST, website, địa chỉ trụ sở, địa chỉ TT, lĩnh vực.

  Người phụ trách                     Họ tên, chức vụ, email công ty, số điện thoại.

  Thực tập                            Vị trí, mô tả công việc, thời gian bắt đầu/kết thúc, hình thức làm việc.

  Minh chứng                          File tiếp nhận, thư mời, đơn xác nhận, nguồn xác minh.

  Cam kết                             Đồng ý xác minh thông tin và chấp thuận chính sách quyền riêng tư.
  --------------------------------------------------------------------------------------------------------------

## A.2. Biểu mẫu đề xuất đề tài

Tên đề tài; lĩnh vực; bối cảnh/vấn đề; mục tiêu; đối tượng sử dụng; chức năng chính; chức năng nâng cao; phạm vi không làm; công nghệ dự kiến; cấu trúc dữ liệu sơ bộ; kế hoạch 12--16 tuần; tiêu chí nghiệm thu; tệp Word đặc tả chức năng (.docx); tuyên bố độc lập và đạo đức học thuật.

## A.3. Phiếu báo cáo ĐATN theo tuần

Tuần số; khoảng thời gian; mục tiêu tuần; công việc hoàn thành; liên kết issue/task; minh chứng bằng file hoặc URL GitHub; tỷ lệ tiến độ; khó khăn; hướng khắc phục; kế hoạch tuần tiếp; người nộp/thời điểm. GVHD có ô nhận xét, kết luận, danh sách yêu cầu sửa và hạn xử lý.

## A.4. Phiếu đánh giá thực tập của doanh nghiệp

Thông tin SV/đơn vị/bộ phận/người đánh giá; thời gian thực tập; mức hoàn thành nhiệm vụ; kỹ năng, kỷ luật, thái độ; điểm tổng 0--10 hoặc rubric quy đổi; nhận xét; ngày xác nhận; chữ ký/dấu hoặc chứng cứ xác thực. Sinh viên nộp bản scan được phép, nhưng trường đánh dấu cần xác minh.

# PHỤ LỤC B. SQL DDL MINH HỌA

Đoạn DDL dưới đây minh họa các ràng buộc then chốt; không phải bộ migration hoàn chỉnh cho toàn bộ bảng trong danh mục ở Chương 10.

  -----------------------------------------------------------------------
  CREATE EXTENSION IF NOT EXISTS pgcrypto;\
  CREATE TABLE course_enrollments (\
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),\
  offering_id uuid NOT NULL REFERENCES course_offerings(id),\
  student_id uuid NOT NULL REFERENCES student_profiles(user_id),\
  attempt_no smallint NOT NULL DEFAULT 1 CHECK (attempt_no \> 0),\
  status varchar(24) NOT NULL DEFAULT \'ACTIVE\',\
  created_at timestamptz NOT NULL DEFAULT now(),\
  UNIQUE(offering_id, student_id, attempt_no)\
  );\
  \
  CREATE TABLE grading_policies (\
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),\
  offering_id uuid NOT NULL REFERENCES course_offerings(id),\
  version int NOT NULL CHECK(version \> 0),\
  internship_credits smallint NOT NULL DEFAULT 4,\
  thesis_credits smallint NOT NULL DEFAULT 8,\
  internship_weight numeric(5,4) NOT NULL DEFAULT 0.4000,\
  thesis_weight numeric(5,4) NOT NULL DEFAULT 0.6000,\
  advisor_weight numeric(5,4) NOT NULL DEFAULT 0.4000,\
  council_weight numeric(5,4) NOT NULL DEFAULT 0.6000,\
  UNIQUE(offering_id, version),\
  CHECK (internship_weight + thesis_weight = 1.0000),\
  CHECK (advisor_weight + council_weight = 1.0000)\
  );
  -----------------------------------------------------------------------

  -----------------------------------------------------------------------

## B.1. Vì sao không nhập điểm "NULL thành 0"?

SQL NULL biểu diễn "chưa có dữ liệu", khác với điểm 0 thực sự. Điều kiện final_grade phải kiểm tra nguồn điểm đã được duyệt, cộng thêm trạng thái của placement/assignment/defense. Nếu mới có TT mà chưa chấm HĐ, không thể đưa 0 vào công thức và công bố điểm sai.

# PHỤ LỤC C. MÃ GIẢ VÀ NGUYÊN TẮC TÍNH ĐIỂM

  ---------------------------------------------------------------------------------------
  from decimal import Decimal, ROUND_HALF_UP\
  \
  def compute_final(tt, advisor, council, policy):\
  if any(v is None for v in (tt, advisor, council)):\
  return None \# INCOMPLETE; không thay NULL bằng 0\
  d = lambda x: Decimal(str(x))\
  thesis = d(policy.advisor_weight)\*d(advisor) + d(policy.council_weight)\*d(council)\
  total = d(policy.internship_weight)\*d(tt) + d(policy.thesis_weight)\*thesis\
  published = total.quantize(Decimal(\"0.1\"), rounding=ROUND_HALF_UP)\
  return {\"thesis_raw\": thesis, \"final_raw\": total, \"published\": published}
  ---------------------------------------------------------------------------------------

  ---------------------------------------------------------------------------------------

Trước khi gọi compute_final, server phải kiểm trạng thái thẩm định của TT, GVHD, HĐ, điều kiện bảo vệ, danh sách thành viên hội đồng cần điểm và phiên bản policy được gắn với enrollment/grade. Python Decimal tránh sai lệch số thực nhị phân thường gặp khi xử lý điểm.

## C.1. Quy tắc lấy điểm hội đồng

Mỗi thành viên HĐ cho điểm trên rubric tiêu chí 0--10 với tổng trọng số tiêu chí bằng 1. Điểm thành viên = tổng (criterion_score × criterion_weight). Điểm HĐ = trung bình cộng điểm thành viên bắt buộc đã nộp và chốt; nếu chưa đủ người thì INCOMPLETE. Có thể đặt cơ chế bỏ điểm cao/thấp hoặc trọng số chủ tịch theo quy chế trường, nhưng mặc định dùng trung bình cộng để đơn giản, minh bạch.

# PHỤ LỤC D. CHECKLIST BÀN GIAO VÀ KỊCH BẢN DEMO

-   Khởi động docker compose up -d; truy cập giao diện, /docs, pgAdmin/DBeaver; xác nhận migrations chạy thành công.

-   Đăng nhập quản trị tạo đợt với credits 4+8 và weights 40/60; nhập SV, GVHD, doanh nghiệp liên kết.

-   Vào vai DN tạo tin; SV nộp CV; DN xem đúng CV và chấp nhận; trường xác nhận vị trí thực tập.

-   Vào vai SV khác tự khai DN ngoài hệ thống; khoa duyệt; chứng minh DN này không có tài khoản tuyển.

-   Kết thúc thực tập: nộp báo cáo, minh chứng và phiếu doanh nghiệp; nhà trường kiểm chứng rồi nhập điểm.

-   GVHD gợi ý đề tài hoặc SV nộp DOCX tự đề xuất; GVHD phản hồi; khoa duyệt chính thức.

-   SV nộp tuần 1, tuần 2, đính kèm GitHub/file; GVHD yêu cầu sửa tuần 2; SV sửa và GVHD duyệt.

-   SV nộp báo cáo cuối kỳ; GVHD chấm; hội đồng 3 người chấm; hệ thống tính và công bố điểm.

-   Thử dữ liệu TT=8, GVHD=9, HĐ=7,5 và chụp bảng điểm tổng kết 8,1.

-   Thử DN trái quyền xem CV, upload sai MIME, sửa điểm sau khóa để chứng minh bảo mật.

-   Xuất Excel điểm; mở dashboard khoa; nộp yêu cầu phúc khảo và xem lịch sử.

# PHỤ LỤC E. QUYẾT ĐỊNH THIẾT KẾ V1.2 -- 12 VẤN ĐỀ ĐÃ ĐƯỢC GIẢI QUYẾT

PHẦN BỔ SUNG CÓ HIỆU LỰC ƯU TIÊN: Các quy tắc và schema ở Phụ lục E--I là tiêu chuẩn triển khai phiên bản 1.2. Những con số liên quan đào tạo là cấu hình MẶC ĐỊNH ĐỀ XUẤT, không đại diện quy chế chính thức của một trường cụ thể.

  -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **ID/ưu tiên**   **Quyết định chốt**                                                                                           **Hệ quả phải có trong code**
  ---------------- ------------------------------------------------------------------------------------------------------------- ------------------------------------------------------------------------------------
  D01 -- P0        Điểm khóa trước công bố; thay điểm bằng version mới sau yêu cầu đã duyệt.                                     GradeService kiểm transition, audit, snapshot, unique bản hiện hành.

  D02 -- P0        Partial unique enrollment ACTIVE, placement ACTIVE, assignment ACTIVE, current grade; khóa giao dịch quota.   PostgreSQL UNIQUE partial + SELECT FOR UPDATE + transaction.

  D03 -- P0        Một phản biện độc lập/GVHD khác người; kết luận phản biện có quy trình khoa quyết.                            reviewer_assignments, reviewer_evaluations, API phản biện.

  D04 -- P0        Master + versions bất biến cho đề tài/tuần/bài cuối kỳ; trễ là thuộc tính.                                    topic_proposal_versions, weekly_report_versions, thesis_submission_versions.

  D05 -- P1        RBAC + object/row scope, quyền thao tác tách read/create/update/submit/review/approve/download/export.        permission dependencies, truy vấn lọc theo faculty/enterprise/offering/assignment.

  D06 -- P1        Giữ chỗ 72 giờ; kiểm quota nguyên tử; hết liên kết khóa tuyển mới, trường có ngoại lệ đánh giá lịch sử.       status RESERVED, reserved_until; transaction, scheduler expiry.

  D07 -- P1        Đủ điều kiện từ import và quyết định của đào tạo, không suy luận từ profile.                                  student_eligibility_checks theo offering, reviewed_by, reason, evidence.

  D08 -- P1        files.object_key và files.status là chuẩn; route API chuẩn /api/v1.                                           Enum file status; OpenAPI và error-code nhất quán.

  D09 -- P1        Dùng \[start_at,end_at) cho lịch; chống giao giờ SV/giảng viên/phòng; có lịch sử hoãn.                        transaction lock, exclusion/range logic, defense_minutes.

  D10 -- P1        JWT chứa sid, jti; API kiểm phiên ACTIVE và token_version/role trên server.                                   Thu hồi phiên tức thì, refresh rotation, auth cache TTL ngắn.

  D11 -- P2        MVP CV upload và phiên bản, không làm CV Builder.                                                             student_cvs + files; tách tính năng dựng CV sang giai đoạn 2.

  D12 -- P2        57 bảng được khai báo, schema + API + test đồng bộ.                                                           Phụ lục F: data dictionary; G: API; H: quyền; I: test & DoD.
  -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

## E.1. Điểm, ngưỡng đạt và quy trình học lại

  ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Thuộc tính**         **Mặc định kỹ thuật V1.2**
  ---------------------- ----------------------------------------------------------------------------------------------------------------------------------------------------------
  Học phần               TT: 4 tín chỉ -- 40% điểm; ĐATN: 8 tín chỉ -- 60%; ĐATN = GVHD 40% + hội đồng 60%.

  Điểm nguồn             Rubric 0--10, mỗi trọng số đúng 1.0000; nguồn thiếu = NULL, không coi là 0.

  Làm tròn               Tính với Decimal 8,4; chỉ làm tròn điểm công bố 1 chữ số ROUND_HALF_UP; lưu giá trị nguyên tính toán và giá trị hiển thị.

  Ngưỡng đạt             TT, ĐATN, HĐ và FINAL sau làm tròn phải ≥ 5,0. Thay đổi được qua policy version theo offering.

  Điều kiện bảo vệ       Đề tài ACTIVE; bài cuối kỳ SUBMITTED/VERIFIED; GVHD READY; kết luận phản biện đã xử lý; khoa READY; không có quyết định đình chỉ.

  Vắng có lý do          ABSENT_EXCUSED: không nhập 0, xếp lịch mới khi được duyệt.

  Vắng không lý do       ABSENT_UNEXCUSED: chưa tự ghi 0; sau quyết định chính thức của khoa/đào tạo chốt trạng thái FAIL_ABSENT và điểm HĐ 0 theo policy.

  Bảo vệ lại             Mặc định 1 lần trong đợt, chỉ cho sau quyết định; defense_schedules.attempt_no tăng, giữ toàn bộ điểm/lịch/biên bản lần cũ.

  Học lại                Nếu hết số lần bảo vệ trong đợt hoặc TT không đạt: tạo enrollment mới ở offering sau, attempt_no tăng theo lịch sử; không sửa điểm cũ.

  Đóng điểm              INCOMPLETE → CALCULATED → APPROVED → LOCKED → PUBLISHED; PUBLISHED là công bố của bản đã khóa, không phải quyền sửa.

  Đính chính/phúc khảo   SV tạo grade_appeals; người có thẩm quyền quyết định; nếu đổi điểm dùng grade_change_requests → grade version mới và công bố lại, old version immutable.
  ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

Chính sách bản chụp: \`grading_policies\` lưu cấu hình theo offering, có trường policy_json, version, effective_at và trạng thái FROZEN. Khi một kết quả chuyển LOCKED, final_grades lưu policy_version và policy_snapshot JSONB; không hồi tố khi quản trị sửa cấu hình cho đợt mới.

## E.2. Ràng buộc enrollment, đề tài và phiên bản

-   Một sinh viên có tối đa 01 enrollment ACTIVE trên cùng offering; nhiều attempt được lưu nếu attempt cũ đã kết thúc. Kiểm eligibility theo (offering_id, student_id) trước, rồi mới cấp enrollment ACTIVE.

-   Một enrollment tối đa 01 placement ACTIVE, tối đa 01 thesis_assignment ACTIVE; một topic không được gắn hai assignment ACTIVE trong cùng offering. Mọi thao tác chốt phải khóa hàng liên quan trong transaction.

-   topic_proposals là master; topic_proposal_versions chứa title/objectives/scope/docx_file_id/revision_no/created_by/created_at; chỉ có bản current được nộp tiếp. Khi GVHD nhận xét phải ghi version_id.

-   weekly_reports có UNIQUE(assignment_id, week_no), status và current_version_id; weekly_report_versions bất biến, có submitted_at/effective_due_at/is_late; weekly_reviews trỏ report_version_id; khi sửa báo cáo, thêm version chứ không UPDATE.

-   thesis_submissions có current_version_id và thesis_submission_versions lưu tệp, URL, SHA256 và thời điểm nộp; khi hết hạn chỉ mở lại bằng quyết định có log.

## E.3. Phản biện và điều kiện bảo vệ

1\. Khoa xác định reviewer_required trong offering/policy và phân công một GVPB không trùng advisor_id; trạng thái reviewer_assignments=ASSIGNED.

2\. Sau khi đề tài/bài cuối kỳ đủ hồ sơ, GVPB xem đúng phiên bản được phân, tải file qua file authorization, gửi reviewer_evaluations có rubric, nhận xét và kết luận ACCEPT / REVISION_REQUIRED / NOT_READY.

3\. Kết luận REVISION_REQUIRED trả lại sinh viên nộp bản sửa, GVPB đánh giá lần nữa; NOT_READY chuyển khoa xem xét. Phản biện không được tự ý ghi điểm hội đồng hay tự khóa hồ sơ.

4\. Khoa đưa ra defense_eligibility READY / NOT_READY kèm reason; khi khác đề nghị GVHD/GVPB phải có giải trình và audit. Chỉ READY mới được xếp lịch.

5\. Phản biện riêng không tự trở thành thành viên hội đồng; nếu đồng thời tham gia hội đồng thì cần phân công panel_members độc lập.

## E.4. Quota tuyển dụng, xác minh nơi thực tập và doanh nghiệp hết liên kết

1\. DN tạo tin DRAFT → PENDING_REVIEW. Khoa APPROVE để PUBLISHED; tin sửa những điều kiện cốt lõi phải duyệt lại.

2\. Sinh viên nộp CV, doanh nghiệp có quyền thuộc DN xét hồ sơ; khi chọn được ứng viên, hệ thống khóa dòng internship_postings để kiểm quota đã chốt + slot còn đang RESERVED \< quota.

3\. DN offer RESERVED trong 72 giờ; SV CONFIRMED hoặc DECLINED; scheduler tự EXPIRED nếu hết thời gian và giải phóng slot.

4\. SV CONFIRMED chưa làm phát sinh placement ACTIVE: khoa xét phù hợp chuyên ngành, thời gian, địa điểm rồi CONFIRMED_BY_FACULTY; placement mới tạo trong cùng transaction.

5\. Sinh viên đã có placement ACTIVE không xác nhận nơi khác. Nếu muốn đổi nơi, khoa duyệt TRANSFER trước, lưu lịch sử, không xóa minh chứng cũ.

6\. DN EXPIRED/SUSPENDED bị chặn đăng tuyển và xem CV mới. Placement đang ACTIVE vẫn được nhà trường quản lý; chấp nhận phiếu đánh giá qua kênh hạn chế do trường xác minh, không cấp lại tài khoản tuyển.

## E.5. Eligibility học vụ và mô hình quyền

Đào tạo import danh sách eligible từ hệ thống học vụ hoặc Excel, có tùy chọn kiểm tra tín chỉ tích lũy/GPA/tiên quyết như cảnh báo. Nguồn sự thật duy nhất là student_eligibility_checks.status=APPROVED (hoặc OVERRIDDEN có lý do) do người có quyền xác nhận. Không cho profile tự khai đạt điều kiện.

Quyền gồm role action + phạm vi dữ liệu. Role có thể nhiều, nhưng mọi request bắt buộc kiểm sở hữu, phân công, offering, khoa hoặc enterprise. Quyền danh mục/tác vụ cụ thể được quy định trong PHỤ LỤC H; ẩn nút trên React không thay thế kiểm tra backend.

## E.6. Lịch bảo vệ và đồng thời

Mỗi defense_schedules lưu start_at TIMESTAMPTZ, end_at TIMESTAMPTZ, timezone Asia/Ho_Chi_Minh, room, attempt_no, status. Khoảng lịch sử dụng nửa mở \[start_at, end_at), end_at \> start_at. Khi thêm/sửa lịch hệ thống kiểm overlap đồng thời cho phòng, assignment/SV, panel_members và GVHD/GVPB nếu bắt buộc dự phiên. Khoa điều chỉnh lịch phải lưu status_previous, reason, actor và tạo notifications. Biên bản lưu defense_minutes kèm thành viên xác nhận.

Nếu một thành viên HĐ vắng, lịch được POSTPONED hoặc khoa thay người trước khi khóa điểm; phiếu người cũ vẫn lưu và không được dùng khi không còn thuộc danh sách chấm bắt buộc hiện hành. Hội đồng mặc định 3 thành viên bắt buộc; thay đổi số lượng theo offering policy.

## E.7. Auth, file và quy tắc tên API

Access JWT 15 phút chứa sub, sid, jti, exp, iss, aud và authz_version. Mỗi request tra session sid chưa revoked, user.status ACTIVE, quyền thực tế theo DB; quyền bị thu hồi có hiệu lực ngay. Refresh token lưu hash, rotation phát hiện reuse; cookie HttpOnly/Secure/SameSite phù hợp và CSRF cho endpoint phụ thuộc cookie. Quên mật khẩu dùng token một lần 20 phút; đổi/reset mật khẩu thu hồi tất cả phiên.

Tệp thống nhất files.object_key, files.status={QUARANTINED,SCANNING,READY,BLOCKED,FAILED,DELETED}, files.visibility, files.owner_id. Không tồn tại cột bucket_key. API có prefix /api/v1; POST /me/change-password; POST /internship-postings/{id}/submit; PATCH /internship-postings/{id}/moderate; POST /grades/{id}/lock trước /publish.

MVP chỉ có CV upload; CV Builder, dịch vụ kiểm tra đạo văn tự động, SSO/SIS hai chiều và ký số được chuyển sang roadmap sau MVP.

# PHỤ LỤC F. DATA DICTIONARY V1.2 -- 57 BẢNG LOGIC

Quy ước: PK UUID, FK UUID, thời gian TIMESTAMPTZ UTC, ghi chú hiển thị múi giờ Asia/Ho_Chi_Minh. Các bảng nghiệp vụ có id PK (trừ bảng profile dùng user_id), created_at, updated_at; audit bắt buộc với quyết định. Các cột ghi dưới đây là tối thiểu cần triển khai; NOT NULL theo các field bắt buộc; NULL chỉ khi ghi rõ dấu ?. Không áp dụng ON DELETE CASCADE cho bảng điểm/duyệt/phiếu/biên bản. Index trên FK và (status,created_at) khi có nhu cầu lọc.

## F.1. Tài khoản và học vụ (15 bảng)

  --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Bảng**             **Các trường cốt lõi (với kiểu dữ liệu)**                                                                                                                                                                                                     **Ràng buộc và sử dụng**
  -------------------- --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- -------------------------------------------------------------------------------------------
  users                id UUID PK; email CITEXT UQ; username CITEXT UQ; password_hash TEXT; status VARCHAR(20); authz_version INT DEFAULT 1; password_changed_at TIMESTAMPTZ?; last_login_at TIMESTAMPTZ?                                                            Email/username duy nhất; account không tự đăng ký; soft disable; không lưu token thô.

  roles                id UUID PK; code VARCHAR(40) UQ; name VARCHAR(120); description TEXT?                                                                                                                                                                         Seed: ADMIN, TRAINING, FACULTY, ADVISOR, REVIEWER, PANEL, STUDENT, ENTERPRISE.

  user_roles           user_id UUID FK; role_id UUID FK; faculty_id UUID FK?; offering_id UUID FK?; valid_from/to TIMESTAMPTZ?                                                                                                                                       PK tổ hợp phù hợp phạm vi; user có thể đa vai trò; scope tùy role.

  auth_sessions        id UUID PK; user_id UUID FK; refresh_token_hash CHAR(64); family_id UUID; expires_at TIMESTAMPTZ; revoked_at TIMESTAMPTZ?; last_seen_at TIMESTAMPTZ?; user_agent TEXT?; ip_address INET?                                                      refresh token hash unique; verify sid mỗi request; rotation atomically.

  auth_action_tokens   id UUID PK; user_id UUID FK; token_hash CHAR(64) UQ; purpose VARCHAR(30); expires_at TIMESTAMPTZ; used_at TIMESTAMPTZ?; metadata_json JSONB?                                                                                                  RESET_PASSWORD / ACCOUNT_INVITE / VERIFY_EMAIL / CHANGE_EMAIL; dùng một lần.

  user_settings        user_id UUID PK/FK; theme VARCHAR(15); preferred_language VARCHAR(10); timezone VARCHAR(64); email_notifications BOOLEAN DEFAULT TRUE                                                                                                         1:1 user; không lưu học vụ/role trùng vào đây.

  faculties            id UUID PK; code VARCHAR(30) UQ; name VARCHAR(200); status VARCHAR(20)                                                                                                                                                                        Không xóa cứng khoa có SV/đợt.

  programs             id UUID PK; faculty_id UUID FK; code VARCHAR(30) UQ; name VARCHAR(200)                                                                                                                                                                        Faculty 1:N programs.

  student_classes      id UUID PK; program_id UUID FK; code VARCHAR(50); cohort VARCHAR(30)                                                                                                                                                                          UNIQUE(program_id, code, cohort).

  student_profiles     user_id UUID PK/FK; student_code VARCHAR(30) UQ; class_id UUID FK; full_name VARCHAR(200); status VARCHAR(20); phone VARCHAR(20)?                                                                                                             Mã SV/khoa/lớp/điểm chỉ cán bộ học vụ đổi.

  staff_profiles       user_id UUID PK/FK; staff_code VARCHAR(30) UQ; faculty_id UUID FK; title VARCHAR(100)?; max_supervisions INT?                                                                                                                                 GVHD/GVPB/HĐ lấy từ bảng này, không tạo user trùng.

  academic_terms       id UUID PK; academic_year VARCHAR(12); semester SMALLINT; start_date DATE; end_date DATE                                                                                                                                                      UNIQUE(academic_year,semester); end_date\>=start_date.

  course_offerings     id UUID PK; term_id UUID FK; faculty_id UUID FK; name VARCHAR(180); start_at/end_at TIMESTAMPTZ; enrollment_deadline TIMESTAMPTZ; status VARCHAR(20)                                                                                          Mỗi đợt thuộc học kỳ/khoa; deadline cấu hình.

  course_enrollments   id UUID PK; offering_id UUID FK; student_id UUID FK(users); attempt_no SMALLINT; status VARCHAR(20); enrolled_at TIMESTAMPTZ                                                                                                                  UNIQUE(offering_id,student_id,attempt_no); partial unique ACTIVE theo offering + student.

  grading_policies     id UUID PK; offering_id UUID FK; version INT; credits_tt SMALLINT; credits_datn SMALLINT; weight_tt NUMERIC(5,4); weight_datn NUMERIC(5,4); advisor_weight NUMERIC(5,4); council_weight NUMERIC(5,4); policy_json JSONB; status VARCHAR(20)   UNIQUE(offering_id,version); CHECK tổng trọng số = 1 và mỗi trọng số \[0,1\].
  --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

## F.2. Doanh nghiệp và thực tập (12 bảng)

  ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Bảng**                    **Các trường cốt lõi (với kiểu dữ liệu)**                                                                                                                                                           **Ràng buộc và sử dụng**
  --------------------------- --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- ----------------------------------------------------------------------------------------------
  enterprises                 id UUID PK; tax_code VARCHAR(30)?; legal_name VARCHAR(255); address TEXT; email VARCHAR(250)?; phone VARCHAR(30)?; verified_at TIMESTAMPTZ?                                                         UNIQUE tax_code when not null; external DN không mặc nhiên có login.

  enterprise_partnerships     id UUID PK; enterprise_id UUID FK; reference_no VARCHAR(80); valid_from DATE; valid_to DATE; status VARCHAR(20); document_file_id UUID FK?                                                          ACTIVE chỉ khi verified; valid_to \>= valid_from; cho tra lịch sử hợp đồng.

  enterprise_members          id UUID PK; enterprise_id UUID FK; user_id UUID FK; member_role VARCHAR(30); active BOOLEAN; invited_at TIMESTAMPTZ?                                                                                UNIQUE(enterprise_id,user_id); status partnership ảnh hưởng quyền tuyển.

  internship_postings         id UUID PK; partnership_id UUID FK; title VARCHAR(255); quota INT; due_at TIMESTAMPTZ; status VARCHAR(25); published_at TIMESTAMPTZ?; moderated_by UUID FK?                                         quota\>0; PENDING_REVIEW trước PUBLISHED; status liên kết phải ACTIVE tại thời điểm đăng.

  student_cvs                 id UUID PK; student_id UUID FK; file_id UUID FK; version INT; visibility VARCHAR(20); created_at TIMESTAMPTZ                                                                                        UNIQUE(student_id,version); upload PDF/DOCX, không CV Builder.

  internship_applications     id UUID PK; posting_id UUID FK; enrollment_id UUID FK; cv_id UUID FK; status VARCHAR(25); row_version INT; applied_at TIMESTAMPTZ; reserved_until TIMESTAMPTZ?; student_confirmed_at TIMESTAMPTZ?   UNIQUE(posting_id,enrollment_id); RESERVED làm tiêu tốn quota đến khi hết hạn/giải phóng.

  external_company_requests   id UUID PK; enrollment_id UUID FK; enterprise_id UUID FK; evidence_file_id UUID FK; status VARCHAR(25); reviewed_by UUID FK?; decision_reason TEXT?                                                 Chỉ APPROVED mới được tạo placement EXTERNAL; không cấp DN login.

  internship_placements       id UUID PK; enrollment_id UUID FK; enterprise_id UUID FK; source VARCHAR(15); application_id UUID FK?; request_id UUID FK?; start_date/end_date DATE; status VARCHAR(25)                            Partial UNIQUE(enrollment_id) ACTIVE; source=PARTNER XOR EXTERNAL; không xóa lịch sử chuyển.

  internship_submissions      id UUID PK; placement_id UUID FK; report_file_id UUID FK; version INT; submitted_at TIMESTAMPTZ; status VARCHAR(25)                                                                                 UNIQUE(placement_id,version); chỉ hoàn thành khi có đánh giá DN verified.

  internship_evidences        id UUID PK; submission_id UUID FK; file_id UUID FK?; url TEXT?; evidence_type VARCHAR(30)                                                                                                           CHECK một trong file_id/url; chỉ xem theo placement.

  company_evaluations         id UUID PK; placement_id UUID FK; score NUMERIC(5,2)?; signed_file_id UUID FK; status VARCHAR(25); verified_by UUID FK?; verified_at TIMESTAMPTZ?                                                   CHECK 0..10 khi có score; chữ ký/phiếu DN cần kiểm chứng; chỉ verified mới cấp điểm TT.

  internship_grades           id UUID PK; placement_id UUID FK; score NUMERIC(5,2)?; approver_id UUID FK?; status VARCHAR(20); approved_at TIMESTAMPTZ?                                                                           Điểm được khoa duyệt; unique current placement bằng status hoặc is_current nếu cần lịch sử.
  ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

## F.3. Đồ án, báo cáo, phản biện (17 bảng)

  ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Bảng**                     **Các trường cốt lõi (với kiểu dữ liệu)**                                                                                                                                                                                        **Ràng buộc và sử dụng**
  ---------------------------- -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- ----------------------------------------------------------------------------------------------------------------------
  thesis_topics                id UUID PK; offering_id UUID FK; title VARCHAR(300); description TEXT?; creator_id UUID FK; scope TEXT?; status VARCHAR(25)                                                                                                      Một topic ở một offering; không cấp cùng topic cho hai assignment ACTIVE.

  topic_proposals              id UUID PK; enrollment_id UUID FK; advisor_id UUID FK?; current_version_id UUID FK?; status VARCHAR(25)                                                                                                                          Master đề xuất, phiên bản nội dung ở topic_proposal_versions.

  topic_proposal_versions      id UUID PK; proposal_id UUID FK; revision_no INT; proposed_title VARCHAR(300); objectives TEXT; scope TEXT; docx_file_id UUID FK; submitted_at TIMESTAMPTZ?                                                                      UNIQUE(proposal_id,revision_no), immutable sau submit; nhận xét tham chiếu bản cụ thể.

  thesis_assignments           id UUID PK; enrollment_id UUID FK; offering_id UUID FK; topic_id UUID FK; advisor_id UUID FK; status VARCHAR(25); defense_eligibility VARCHAR(25)?; start_at/end_at TIMESTAMPTZ                                                  Partial unique enrollment ACTIVE; unique (offering_id,topic_id) WHERE ACTIVE; FK đồng đợt cần xác minh.

  thesis_milestones            id UUID PK; assignment_id UUID FK; title VARCHAR(255); due_at TIMESTAMPTZ; completion NUMERIC(5,2)                                                                                                                               CHECK completion BETWEEN 0 AND 100; đổi kế hoạch phải log.

  weekly_reports               id UUID PK; assignment_id UUID FK; week_no SMALLINT; due_at TIMESTAMPTZ; current_version_id UUID FK?; status VARCHAR(25)                                                                                                         UNIQUE(assignment_id,week_no); master không tự sinh bản mới khi SV nộp lại.

  weekly_report_versions       id UUID PK; report_id UUID FK; revision_no INT; status VARCHAR(25); completed_tasks TEXT; issues TEXT; next_plan TEXT; progress_percent NUMERIC(5,2); submitted_at TIMESTAMPTZ?; effective_due_at TIMESTAMPTZ; is_late BOOLEAN   UNIQUE(report_id,revision_no); immutable; is_late được tính tại submit.

  weekly_report_evidences      id UUID PK; report_version_id UUID FK; file_id UUID FK?; github_url TEXT?; commit_sha VARCHAR(64)?                                                                                                                               Mỗi evidence thuộc đúng 1 revision; CHECK có file hoặc URL.

  weekly_reviews               id UUID PK; report_version_id UUID FK; reviewer_id UUID FK; decision VARCHAR(25); comment TEXT; reviewed_at TIMESTAMPTZ                                                                                                          Chỉ GVHD của assignment; không review version đã bị thay thế trừ mục đích audit.

  revision_requests            id UUID PK; report_id UUID FK; review_id UUID FK; due_at TIMESTAMPTZ; status VARCHAR(25); resolved_at TIMESTAMPTZ?                                                                                                               Một yêu cầu sửa mở/phiên bản theo policy; hết hạn tạo cảnh báo.

  thesis_submissions           id UUID PK; assignment_id UUID FK; current_version_id UUID FK?; status VARCHAR(25)                                                                                                                                               Master bài cuối kỳ; UNIQUE(assignment_id) cho 1 hồ sơ chính/đợt.

  thesis_submission_versions   id UUID PK; submission_id UUID FK; revision_no INT; report_file_id UUID FK; product_url TEXT?; slide_file_id UUID FK?; submitted_at TIMESTAMPTZ                                                                                  UNIQUE(submission_id,revision_no); immutable khi nộp; reviewer nhìn phiên bản assigned.

  advisor_evaluations          id UUID PK; assignment_id UUID FK; evaluator_id UUID FK; score NUMERIC(5,2); rubric_json JSONB; status VARCHAR(25)                                                                                                               CHECK 0..10; chỉ GVHD assigned; ký/chốt trước tính điểm.

  reviewer_assignments         id UUID PK; assignment_id UUID FK; reviewer_id UUID FK; submission_version_id UUID FK; status VARCHAR(25); assigned_at TIMESTAMPTZ                                                                                               UNIQUE(assignment_id,reviewer_id,submission_version_id); reviewer khác advisor.

  reviewer_evaluations         id UUID PK; reviewer_assignment_id UUID FK; conclusion VARCHAR(25); comments TEXT; rubric_json JSONB?; submitted_at TIMESTAMPTZ?                                                                                                 ACCEPT/REVISION_REQUIRED/NOT_READY; lịch sử mỗi lần đánh giá, không tự chấm HĐ.

  thesis_grades                id UUID PK; assignment_id UUID FK; advisor_score NUMERIC(8,4); council_score NUMERIC(8,4); final_score NUMERIC(8,4); policy_version INT; status VARCHAR(20)                                                                      Không tính nếu thiếu điểm GVHD hoặc thành viên HĐ required.

  student_eligibility_checks   id UUID PK; enrollment_id UUID FK?; offering_id UUID FK; student_id UUID FK; source VARCHAR(20); status VARCHAR(25); reviewed_by UUID FK?; reviewed_at TIMESTAMPTZ?; reason TEXT?; evidence_file_id UUID FK?                     UNIQUE(offering_id,student_id); enrollment_id nullable liên kết sau khi duyệt; APPROVED/REJECTED/OVERRIDDEN/PENDING.
  ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

## F.4. Bảo vệ và chấm điểm (9 bảng)

  ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Bảng**                **Các trường cốt lõi (với kiểu dữ liệu)**                                                                                                                                                                                                                                                  **Ràng buộc và sử dụng**
  ----------------------- ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ ---------------------------------------------------------------------------------------------------------------
  defense_panels          id UUID PK; offering_id UUID FK; name VARCHAR(180); location TEXT?; session_at TIMESTAMPTZ; status VARCHAR(20)                                                                                                                                                                             Hội đồng thuộc đợt; lịch thành viên lấy từ panel_members.

  panel_members           id UUID PK; panel_id UUID FK; staff_id UUID FK; role VARCHAR(25); required_flag BOOLEAN; active BOOLEAN                                                                                                                                                                                    UNIQUE(panel_id,staff_id); chỉ 1 chủ tịch/1 thư ký khi policy yêu cầu.

  defense_schedules       id UUID PK; panel_id UUID FK; assignment_id UUID FK; start_at/end_at TIMESTAMPTZ; room VARCHAR(120); attempt_no SMALLINT; status VARCHAR(25)                                                                                                                                               end_at\>start_at; không overlap người/phòng/SV; lịch điều chỉnh có audit.

  council_scores          id UUID PK; schedule_id UUID FK; member_id UUID FK; final_score NUMERIC(5,2)?; status VARCHAR(25)                                                                                                                                                                                          UNIQUE(schedule_id,member_id); member phải thuộc panel active; required đủ mới tính.

  council_score_items     id UUID PK; council_score_id UUID FK; criterion_code VARCHAR(40); raw_score NUMERIC(5,2); weight NUMERIC(5,4)                                                                                                                                                                              UNIQUE(council_score_id,criterion_code); total weights 1 tại service.

  defense_minutes         id UUID PK; schedule_id UUID FK; created_by UUID FK; signed_file_id UUID FK?; conclusion VARCHAR(30); attendance_json JSONB; confirmed_at TIMESTAMPTZ?                                                                                                                                     UNIQUE(schedule_id); phiên chấm đóng khi đủ biên bản và điểm.

  final_grades            id UUID PK; enrollment_id UUID FK; policy_version INT; policy_snapshot JSONB; tt_score/advisor_score/council_score/datn_score/final_score NUMERIC(8,4); final_display_score NUMERIC(3,1); is_current BOOLEAN; version INT; grade_status VARCHAR(20); locked_at/published_at TIMESTAMPTZ?   UNIQUE(enrollment_id,version); partial UNIQUE(enrollment_id) WHERE is_current; bản LOCKED/PUBLISHED bất biến.

  grade_appeals           id UUID PK; enrollment_id UUID FK; grade_type VARCHAR(20); reason TEXT; status VARCHAR(20); decision TEXT?; requested_at TIMESTAMPTZ                                                                                                                                                       SV chỉ phúc khảo điểm của mình; deadline cấu hình.

  grade_change_requests   id UUID PK; appeal_id UUID FK?; enrollment_id UUID FK; old_grade_id UUID FK; reason TEXT; requested_by UUID FK; approved_by UUID FK?; status VARCHAR(25)                                                                                                                                   APPROVED mới tạo grade version mới; old grade giữ nguyên; audit log.
  ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

## F.5. Hỗ trợ hệ thống (4 bảng)

  -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Bảng**          **Các trường cốt lõi (với kiểu dữ liệu)**                                                                                                                         **Ràng buộc và sử dụng**
  ----------------- ----------------------------------------------------------------------------------------------------------------------------------------------------------------- -----------------------------------------------------------------------------
  files             id UUID PK; owner_id UUID FK; object_key TEXT UQ; sha256 CHAR(64); mime_type VARCHAR(150); size_bytes BIGINT; status VARCHAR(20); visibility VARCHAR(20)          QUARANTINED→SCANNING→READY/BLOCKED/FAILED; private mặc định; size_bytes\>0.

  notifications     id UUID PK; recipient_id UUID FK; type VARCHAR(60); subject TEXT; payload_json JSONB; read_at TIMESTAMPTZ?                                                        Index(recipient_id,read_at); payload không chứa token/mật khẩu.

  approval_events   id UUID PK; entity_type VARCHAR(60); entity_id UUID; entity_version_id UUID?; action VARCHAR(40); actor_id UUID FK; reason TEXT?; before_json/after_json JSONB?   Append-only; lưu state transition ở lớp service.

  audit_logs        id UUID PK; actor_id UUID FK?; entity VARCHAR(60); entity_id UUID?; before_json/after_json JSONB?; ip INET?; created_at TIMESTAMPTZ                               Chặn sửa/xóa thường, loại bỏ thông tin mật/tệp CV khỏi payload.
  -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

## F.6. Ràng buộc PostgreSQL quyết định

Các câu lệnh dưới đây thể hiện các quy tắc quan trọng. Áp dụng sau migration thêm các cột tương ứng và kiểm tra dữ liệu trùng; những ràng buộc liên bảng không thể chứng minh bằng CHECK đơn bảng phải kiểm ở service/transaction hoặc thiết kế composite FK.

  -----------------------------------------------------------------------
  CREATE UNIQUE INDEX uq_active_enrollment\
  ON course_enrollments(offering_id, student_id)\
  WHERE status = \'ACTIVE\';\
  CREATE UNIQUE INDEX uq_active_placement\
  ON internship_placements(enrollment_id)\
  WHERE status = \'ACTIVE\';\
  CREATE UNIQUE INDEX uq_active_thesis_enrollment\
  ON thesis_assignments(enrollment_id)\
  WHERE status = \'ACTIVE\';\
  CREATE UNIQUE INDEX uq_active_thesis_topic_offering\
  ON thesis_assignments(offering_id, topic_id)\
  WHERE status = \'ACTIVE\';\
  CREATE UNIQUE INDEX uq_current_grade\
  ON final_grades(enrollment_id)\
  WHERE is_current = TRUE;\
  CREATE UNIQUE INDEX uq_grade_version\
  ON final_grades(enrollment_id, version);\
  CREATE UNIQUE INDEX uq_weekly_master\
  ON weekly_reports(assignment_id, week_no);\
  CREATE UNIQUE INDEX uq_weekly_revision\
  ON weekly_report_versions(report_id, revision_no);\
  CREATE UNIQUE INDEX uq_topic_revision\
  ON topic_proposal_versions(proposal_id, revision_no);\
  ALTER TABLE defense_schedules ADD CONSTRAINT ck_defense_time\
  CHECK (end_at \> start_at);\
  ALTER TABLE internship_postings ADD CONSTRAINT ck_quota\
  CHECK (quota \> 0);
  -----------------------------------------------------------------------

  -----------------------------------------------------------------------

Ví dụ khóa quota (trong cùng giao dịch DB): SELECT \... FROM internship_postings WHERE id=:posting_id FOR UPDATE; sau đó đếm các application đã ACCEPTED/CONFIRMED và các RESERVED chưa hết hạn; chỉ được tạo reservation nếu tổng nhỏ hơn quota. Không dùng hai truy vấn độc lập ngoài transaction.

Chống overlap: khóa phòng theo dòng resources/khóa tư vấn theo advisory transaction lock hoặc áp dụng PostgreSQL EXCLUDE USING gist cho các lịch trong cùng phòng (cần btree_gist). Đồng thời phải kiểm xung đột lịch SV và giảng viên ở service với advisory locks có khóa theo người. Lịch CANCELLED/POSTPONED không chiếm tài nguyên; lịch SCHEDULED/IN_PROGRESS chiếm.

  -----------------------------------------------------------------------
  \-- Ví dụ phòng cùng thời điểm (nếu room là tên định danh ổn định)\
  CREATE EXTENSION IF NOT EXISTS btree_gist;\
  ALTER TABLE defense_schedules ADD CONSTRAINT ex_no_room_overlap\
  EXCLUDE USING gist (\
  room WITH =,\
  tstzrange(start_at, end_at, \'\[)\') WITH &&\
  ) WHERE (status IN (\'SCHEDULED\',\'IN_PROGRESS\'));\
  \-- Không thể dùng constraint này để tự kiểm lịch mọi thành viên:\
  \-- phải giữ kiểm tra transaction và/hoặc bảng resource reservations.
  -----------------------------------------------------------------------

  -----------------------------------------------------------------------

Đối với tên phòng khác nhau viết cùng một phòng (P301 / Phòng 301), nên chuẩn hóa phòng thành room_id FK trong triển khai thực tế. DDL room VARCHAR ở bảng trên là phiên bản MVP; nếu quy mô nhiều phòng, tạo rooms(id, code) và sửa exclusion trên room_id, đồng thời cập nhật đếm bảng logic.

## F.7. Quy tắc dữ liệu chéo và xóa mềm

-   \`thesis_assignments.offering_id\` phải bằng course_enrollments.offering_id và thesis_topics.offering_id; xác minh trong transaction, ưu tiên composite FK nếu schema được chuẩn hóa tương ứng.

-   \`weekly_reports.current_version_id\` phải thuộc cùng weekly_reports.id; \`topic_proposals.current_version_id\` thuộc cùng proposal. Dùng service/trigger hoặc composite FK để ngăn FK trỏ version của người khác.

-   \`final_grades.policy_snapshot\` lưu JSON đầy đủ: credits, weights, thresholds, round_mode, reviewer_required, council_required_count, rubric_version, chính sách vắng/bảo vệ lại.

-   \`files\` chỉ chuyển READY khi kiểm tra thành công; tệp đang QUARANTINED/BLOCKED/FAILED không được dùng trong CV, đề xuất, minh chứng hay điểm.

-   Tài khoản, quyết định, hồ sơ thi, điểm, phiếu DN, file đã chốt chỉ archive/soft-delete theo chính sách, không ON DELETE CASCADE dữ liệu học vụ.

-   Các thao tác tạo placement, assignment, grade lock, offer giữ chỗ, submit version dùng idempotency key hoặc unique constraints cùng transaction.

# PHỤ LỤC G. API CONTRACT V1.2 VÀ LỖI NGHIỆP VỤ

Tất cả đường dẫn sau có prefix /api/v1. REST trả {\"data\": \... , \"meta\": \...}; lỗi trả {\"error\": {\"code\": \"\...\", \"message\": \"\...\", \"details\": {}, \"request_id\": \"\...\"}}. 401 khi chưa xác thực/phiên thu hồi; 403 sai quyền; 404 không thuộc scope hoặc không tồn tại; 409 status/unique/quota/race; 422 lỗi schema; 429 rate limit. Mutation state dùng trường expected_version hoặc If-Match để chống nhấn đồng thời. Các API download chỉ trả URL có hạn sau object-level authorization.

## G.1. Auth, tài khoản, học vụ

  -------------------------------------------------------------------------------------------------------------
  **Method**   **Endpoint**                        **Quyền**     **Điều kiện/hành vi**
  ------------ ----------------------------------- ------------- ----------------------------------------------
  POST         /auth/login                         PUBLIC        {identifier,password} → JWT + refresh cookie

  POST         /auth/refresh                       SESSION       Refresh rotation, CSRF

  POST         /auth/logout                        LOGIN         Thu hồi sid hiện hành

  POST         /auth/logout-all                    LOGIN         Thu hồi toàn bộ session

  POST         /auth/forgot-password               PUBLIC        Phản hồi chung 202

  POST         /auth/reset-password                PUBLIC        Token reset 1 lần, thu hồi phiên

  POST         /auth/accept-invitation             PUBLIC        Token mời 1 lần

  GET          /me                                 LOGIN         Profile + permissions/scopes

  PATCH        /me                                 OWNER         Whitelist field editable

  POST         /me/change-password                 OWNER         Xác minh mật khẩu hiện tại

  GET          /me/sessions                        OWNER         Phiên đăng nhập

  DELETE       /me/sessions/{sid}                  OWNER         Thu hồi phiên cùng user

  GET/PATCH    /me/settings                        OWNER         Tùy chọn hiển thị/thông báo

  GET/POST     /academic/offerings                 TRAINING      Mở đợt + policy

  POST         /academic/enrollments/import        TRAINING      Preview → validate → commit

  POST         /academic/eligibility/import        TRAINING      Import điều kiện tham gia

  PATCH        /academic/eligibility/{id}/review   TRAINING      APPROVE/REJECT/OVERRIDE và reason

  GET          /academic/eligibility/me            STUDENT       Kết quả đủ điều kiện của mình
  -------------------------------------------------------------------------------------------------------------

## G.2. Liên kết, tuyển dụng và thực tập

  -----------------------------------------------------------------------------------------------------------------------
  **Method**   **Endpoint**                                   **Quyền**            **Điều kiện/hành vi**
  ------------ ---------------------------------------------- -------------------- --------------------------------------
  POST         /enterprises                                   FACULTY              Tạo DN, không cấp user tự động

  POST         /enterprise-partnerships                       FACULTY              Nộp tài liệu liên kết

  PATCH        /enterprise-partnerships/{id}/approve          FACULTY              ACTIVE sau kiểm chứng

  POST         /enterprise-partnerships/{id}/invite-member    FACULTY              Mời người đại diện đã xác minh

  GET/POST     /internship-postings                           ENTERPRISE           Danh sách theo scope / tạo tin DRAFT

  POST         /internship-postings/{id}/submit               ENTERPRISE_OWNER     PENDING_REVIEW

  PATCH        /internship-postings/{id}/moderate             FACULTY              PUBLISH/REJECT có lý do

  POST         /student-cvs                                   STUDENT_OWNER        Upload CV PDF/DOCX version mới

  POST         /internship-postings/{id}/apply                STUDENT              Chọn cv_id, đồng ý chia sẻ

  GET          /internship-postings/{id}/applications         ENTERPRISE_OWNER     Chỉ ứng viên tin thuộc DN

  PATCH        /internship-applications/{id}/decision         ENTERPRISE_OWNER     REJECT/RESERVE, khóa quota

  POST         /internship-applications/{id}/confirm          STUDENT_OWNER        CONFIRM/DECLINE trong 72 giờ

  PATCH        /internship-applications/{id}/faculty-review   FACULTY              CONFIRM và tạo placement ACTIVE

  POST         /external-company-requests                     STUDENT              Tự tìm DN, evidence file

  PATCH        /external-company-requests/{id}/review         FACULTY              APPROVED mới tạo EXTERNAL placement

  POST         /internship-placements/{id}/transfer-request   STUDENT              Đề nghị đổi nơi, lý do

  PATCH        /internship-placements/{id}/transfer-review    FACULTY              Duyệt chuyển nơi

  POST         /internship-placements/{id}/final-submission   STUDENT_OWNER        Báo cáo và minh chứng cuối kỳ

  POST         /internship-placements/{id}/evaluation         ENTERPRISE/FACULTY   Nộp phiếu DN phù hợp quyền

  PATCH        /internship-submissions/{id}/verify            FACULTY              Yêu cầu sửa/verified

  PATCH        /company-evaluations/{id}/verify               FACULTY              Xác minh phiếu ký

  POST         /internship-placements/{id}/grade              FACULTY              Điểm TT verified → approved
  -----------------------------------------------------------------------------------------------------------------------

## G.3. Đề tài, tuần, phản biện

  --------------------------------------------------------------------------------------------------------------------------------
  **Method**   **Endpoint**                                                 **Quyền**           **Điều kiện/hành vi**
  ------------ ------------------------------------------------------------ ------------------- ----------------------------------
  POST         /thesis/proposals                                            STUDENT             Tạo master DRAFT

  POST         /thesis/proposals/{id}/versions                              STUDENT_OWNER       Nộp phiên bản DOCX mới

  PATCH        /thesis/proposals/{id}/advisor-review                        ADVISOR_ASSIGNED    Chấm version và decision

  PATCH        /thesis/proposals/{id}/faculty-approve                       FACULTY             Chốt đề tài, tạo assignment

  POST         /thesis/assignments/{id}/change-request                      STUDENT/ADVISOR     Yêu cầu đổi tên/đề tài/GVHD

  PATCH        /thesis/change-requests/{id}/review                          FACULTY             Duyệt và giữ lịch sử

  GET          /thesis/assignments/{id}/weekly-calendar                     STUDENT/ADVISOR     Tuần và due_at

  POST         /thesis/assignments/{id}/weekly-reports/{week_no}/versions   STUDENT_OWNER       Tạo revision bất biến

  POST         /weekly-report-versions/{id}/submit                          STUDENT_OWNER       SUBMITTED tính is_late

  POST         /weekly-report-versions/{id}/review                          ADVISOR_ASSIGNED    APPROVE/NEEDS_REVISION/REJECT

  POST         /thesis/assignments/{id}/submissions                         STUDENT_OWNER       Master bài cuối kỳ

  POST         /thesis/submissions/{id}/versions                            STUDENT_OWNER       Version bài cuối kỳ

  POST         /thesis/assignments/{id}/advisor-evaluation                  ADVISOR_ASSIGNED    Rubric GVHD và đề nghị READY

  POST         /reviewer-assignments                                        FACULTY             Phân GVPB khác GVHD

  GET          /reviewer-assignments/me                                     REVIEWER            Danh sách được phân

  POST         /reviewer-assignments/{id}/evaluation                        REVIEWER_ASSIGNED   Kết luận + nhận xét có phiên bản

  PATCH        /thesis/assignments/{id}/defense-eligibility                 FACULTY             READY/NOT_READY có reason
  --------------------------------------------------------------------------------------------------------------------------------

## G.4. Hội đồng, điểm và phúc khảo

  --------------------------------------------------------------------------------------------------------------------
  **Method**   **Endpoint**                          **Quyền**                **Điều kiện/hành vi**
  ------------ ------------------------------------- ------------------------ ----------------------------------------
  POST         /defense/panels                       FACULTY                  Tạo HĐ + thành viên required

  POST         /defense/schedules                    FACULTY                  Xét READY + không overlap

  PATCH        /defense/schedules/{id}/reschedule    FACULTY                  Hoãn/đổi lịch và notify

  POST         /defense/schedules/{id}/scores        PANEL_MEMBER             Phiếu rubric của chính thành viên

  POST         /defense/schedules/{id}/minutes       PANEL_SECRETARY          Biên bản + attendance

  PATCH        /defense/schedules/{id}/close         PANEL_CHAIR/FACULTY      Chốt khi đủ điểm và biên bản

  POST         /grades/recalculate                   TRAINING                 Tính theo policy snapshot

  POST         /grades/{id}/approve                  TRAINING                 CALCULATED → APPROVED

  POST         /grades/{id}/lock                     TRAINING                 APPROVED → LOCKED

  POST         /grades/{id}/publish                  TRAINING                 LOCKED → PUBLISHED

  GET          /grades/me                            STUDENT                  Chỉ xem điểm đã công bố của mình

  GET          /grades/exports.xlsx                  TRAINING/FACULTY_SCOPE   Export theo khoa/đợt đúng quyền

  POST         /grades/{id}/appeals                  STUDENT_OWNER            Phúc khảo trong thời hạn

  PATCH        /grade-appeals/{id}/resolve           TRAINING                 Kết luận phúc khảo

  POST         /grade-change-requests                TRAINING                 Yêu cầu đính chính version mới

  PATCH        /grade-change-requests/{id}/approve   TRAINING_APPROVER        Duyệt có phân tách nhiệm vụ

  POST         /grade-change-requests/{id}/apply     TRAINING                 Tạo final_grades mới; không update old
  --------------------------------------------------------------------------------------------------------------------

## G.5. File, notification, dashboard

  --------------------------------------------------------------------------------------------------
  **Method**   **Endpoint**               **Quyền**               **Điều kiện/hành vi**
  ------------ -------------------------- ----------------------- ----------------------------------
  POST         /files/upload              AUTHORIZED              Quarantine → READY mới dùng

  GET          /files/{id}/download       OBJECT_OWNER/ASSIGNEE   URL ký 5 phút sau kiểm scope

  GET          /notifications             OWNER                   Thông báo của tôi

  PATCH        /notifications/{id}/read   OWNER                   Đánh dấu đã đọc

  GET          /dashboard/{role}          ROLE_AND_SCOPE          Dashboard theo quyền và offering

  GET          /reports/overview          FACULTY/TRAINING        Thống kê đúng khoa/đợt
  --------------------------------------------------------------------------------------------------

## G.6. Payload chuẩn minh họa và phản hồi

  -------------------------------------------------------------------------------------------------------------------------------------------
  POST /api/v1/internship-applications/{id}/confirm\
  {\"decision\":\"CONFIRM\",\"expected_version\":2}\
  → 200 {\"data\":{\"status\":\"STUDENT_CONFIRMED\",\"requires_faculty_review\":true}}\
  → 409 {\"error\":{\"code\":\"RESERVATION_EXPIRED\",\"message\":\"Đề nghị tiếp nhận đã hết hạn\",\"details\":{},\"request_id\":\"\...\"}}\
  \
  POST /api/v1/weekly-report-versions/{id}/review\
  {\"decision\":\"NEEDS_REVISION\",\"comment\":\"Bổ sung test API\",\"revision_due_at\":\"2026-12-18T17:00:00+07:00\"}\
  → 200 {\"data\":{\"review_id\":\"uuid\",\"revision_required\":true}}\
  \
  POST /api/v1/grades/{id}/lock\
  {\"expected_version\":3,\"reason\":\"Bảng điểm đã được duyệt\"}\
  → 200 {\"data\":{\"status\":\"LOCKED\",\"locked_at\":\"\...\",\"policy_version\":1}}\
  \
  POST /api/v1/reviewer-assignments/{id}/evaluation\
  {\"conclusion\":\"REVISION_REQUIRED\",\"comments\":\"Bổ sung giới hạn và kiểm thử\",\"reviewed_version_id\":\"uuid\"}\
  → 201 {\"data\":{\"status\":\"SUBMITTED\",\"faculty_review_required\":true}}
  -------------------------------------------------------------------------------------------------------------------------------------------

  -------------------------------------------------------------------------------------------------------------------------------------------

Lỗi domain đề xuất: ELIGIBILITY_NOT_APPROVED, POSTING_NOT_PUBLISHED, POSTING_QUOTA_FULL, RESERVATION_EXPIRED, PLACEMENT_ALREADY_ACTIVE, TOPIC_ALREADY_ASSIGNED, ADVISOR_SCOPE_DENIED, REVISION_OUTDATED, DEFENSE_TIME_CONFLICT, DEFENSE_NOT_READY, MISSING_REQUIRED_COUNCIL_SCORE, GRADE_NOT_LOCKED, GRADE_VERSION_IMMUTABLE, FILE_NOT_READY, SESSION_REVOKED. Không trả dữ liệu ngoài scope dưới các thông báo lỗi này nếu điều đó làm lộ sự tồn tại của đối tượng.

# PHỤ LỤC H. MA TRẬN PHÂN QUYỀN CHI TIẾT VÀ KIỂM SOÁT PHẠM VI

Viết tắt: SV sinh viên; DN doanh nghiệp; GVHD hướng dẫn; GVPB phản biện; Khoa quản lý khoa; ĐT đào tạo; HĐ hội đồng; AD quản trị. Ký hiệu C tạo, R xem, U cập nhật, S nộp, V thẩm định, A duyệt, X xuất, D tải file, -- không cấp. Một vai trò có chữ cái nhưng đối tượng không thuộc scope vẫn bị từ chối (403/404).

  -----------------------------------------------------------------------------------------------------------------------------------------------------------------------
  **Tài nguyên/nhóm chức năng**   **Thao tác cho phép**                             **Ràng buộc scope kiểm ở backend**
  ------------------------------- ------------------------------------------------- -------------------------------------------------------------------------------------
  Tài khoản/role                  AD: CRUD; ĐT: tạo SV/GV                           AD toàn hệ thống; ĐT chỉ đơn vị được ủy quyền

  Hồ sơ cá nhân                   Mỗi role: R/U giới hạn                            Chỉ user_id chính mình; trường học vụ read-only

  Tạo/nhận cơ hội thực tập        DN: C/U/S; Khoa: V/A; SV: R                       DN phải có membership active + partnership ACTIVE; SV đủ điều kiện

  CV và đơn tuyển                 SV: C/U/S/D bản thân; DN: R/D giới hạn            DN chỉ ứng viên tin thuộc DN; không export CV hàng loạt mặc định

  Tự tìm doanh nghiệp             SV: C/U/S; Khoa: R/V/A                            SV đúng enrollment; chỉ khoa của đợt có quyền duyệt

  Hồ sơ thực tập cuối kỳ          SV: C/S/D; DN: S phiếu; Khoa: R/V/A               SV placement của mình; DN đúng placement đang quản lý; khoa đúng scope

  Đề xuất đề tài                  SV: C/U/S; GVHD: R/V; Khoa: A                     GVHD được phân; khoa đúng offering; version được duyệt

  Báo cáo tuần                    SV: C/U/S; GVHD: R/V; Khoa: R                     SV đúng assignment, GVHD assigned; không UPDATE bản SUBMITTED

  Bài cuối kỳ                     SV: C/S; GVHD: R/D/V; GVPB: R/D/V                 GVPB phải được reviewer_assignment, bản đã được phân cụ thể

  Hội đồng/lịch                   Khoa: C/U/A; HĐ: R                                Khoa cùng offering; thành viên xem lịch mình được giao

  Chấm điểm GVHD                  GVHD: C/U/S; Khoa: R                              Đúng assignment và chưa khóa; không chấm thay hội đồng

  Chấm HĐ và biên bản             HĐ: C/S/V theo vị trí; Khoa: R/A                  Chỉ lịch và member được phân; thư ký chỉ lập biên bản, chủ tịch xác nhận

  Tính/khóa/công bố điểm          ĐT: C/A/X; Khoa: R/X trong scope                  Tách người nhập và duyệt điểm nếu triển khai 2-person rule

  Phúc khảo/đính chính            SV: C/R bản thân; ĐT: V/A                         Chỉ bảng điểm đã công bố, chỉ trong deadline; phiên bản mới có audit

  Xuất dữ liệu                    ĐT: X; Khoa: X trong scope; DN: không xuất điểm   Cần log truy xuất, giới hạn dữ liệu, che thông tin không cần

  Tải tài liệu nhạy cảm           Chủ bản ghi/được phân: D                          Không dùng files.owner_id đơn lẻ; xét liên kết đến placement/assignment/application

  Cấu hình hệ thống và log        AD: R/U; ĐT: cấu hình học vụ hạn chế              AD không mặc nhiên thay đổi kết quả đã LOCKED; mọi override cần nghiệp vụ
  -----------------------------------------------------------------------------------------------------------------------------------------------------------------------

## H.1. Chính sách backend (pseudocode)

  ---------------------------------------------------------------------------------------
  def ensure_can_review_weekly(user, report_version, db):\
  require_active_session(user.sid)\
  assignment = load_assignment_from_report_version(report_version.id)\
  require_role(user, \'ADVISOR\')\
  require(assignment.advisor_id == user.id, 403)\
  require(assignment.status == \'ACTIVE\', 409)\
  require(report_version.id == assignment_weekly_current_version(report_version), 409)\
  require(report_version.status == \'SUBMITTED\', 409)\
  \
  \# SQL SELECT/UPDATE luôn lọc theo tenant đơn trường,\
  \# faculty_id, offering_id, enterprise_id, assignment_id.\
  \# Không tin các id do frontend truyền nếu chưa chứng minh quan hệ.
  ---------------------------------------------------------------------------------------

  ---------------------------------------------------------------------------------------

# PHỤ LỤC I. KIỂM THỬ NGHIỆM THU V1.2, LỘ TRÌNH VÀ CHECKLIST CODE

Nhóm TC-01 đến TC-48 trong tài liệu gốc giữ nguyên, ngoại trừ kỳ vọng liên quan trạng thái đã sửa theo quy tắc V1.2. Bổ sung kiểm thử TC-49 đến TC-86; khi automate dùng Pytest (API/service) và Playwright (UI), seed dữ liệu ít nhất 2 khoa, 2 DN, 2 offering, 2 advisor và 3 thành viên HĐ để phát hiện lỗi truy cập chéo.

  -----------------------------------------------------------------------------------------------------------------------------------------------
  **Mã**   **Kịch bản kiểm thử**                                      **Kết quả bắt buộc**
  -------- ---------------------------------------------------------- ---------------------------------------------------------------------------
  TC-49    Tạo 2 enrollment ACTIVE cùng offering/SV khác attempt_no   409 và partial unique chặn ngay tại DB

  TC-50    Học lại ở offering khác                                    Tạo enrollment attempt mới; điểm kỳ cũ không đổi

  TC-51    Chốt một topic cho 2 SV trong cùng offering                Giao dịch thứ hai 409; không tạo assignment

  TC-52    Chốt cùng topic vào offering khác                          Có thể tạo nếu khoa duyệt và topic thuộc offering đó/clone topic hợp lệ

  TC-53    Đổi báo cáo tuần lần 3                                     Bản cũ tồn tại, phiên bản mới current, tăng revision_no

  TC-54    GVHD duyệt bản không còn current                           409 REVISION_OUTDATED

  TC-55    Nộp báo cáo sau deadline                                   status SUBMITTED; is_late TRUE; không tự REJECTED

  TC-56    Báo cáo có evidence thuộc bản cũ                           Download/review đúng version, bản sửa không tráo file

  TC-57    Đề tài DOCX revision được phê duyệt                        Approval tham chiếu đúng proposal_version_id

  TC-58    Thay đề tài sau khi có điểm                                Bị chặn hoặc có quyết định đặc biệt + phiên bản/audit

  TC-59    Khoa gán GVPB chính là GVHD                                422/409, không tạo assignment phản biện

  TC-60    GVPB chưa phân truy cập đề tài                             403/404; không cho xem file

  TC-61    GVPB yêu cầu sửa, SV nộp bản mới                           Bản GVPB đã nhận vẫn tồn tại; khoa thấy chuỗi đánh giá

  TC-62    GVPB NOT_READY nhưng khoa đồng ý cho bảo vệ                Yêu cầu lý do override và người có quyền duyệt

  TC-63    Hai DN recruiter cùng nhận slot cuối                       Chỉ 1 RESERVED thành công; cái kia 409

  TC-64    RESERVED quá 72 giờ                                        Scheduler EXPIRED, quota được giải phóng

  TC-65    SV DECLINED lời mời                                        Không tạo placement; giải phóng quota

  TC-66    DN liên kết EXPIRED giữa kỳ                                Không đăng tuyển/xem CV mới; placement cũ không bị xóa

  TC-67    DN đã hết liên kết nộp phiếu cho placement cũ              Chỉ kênh trường xác minh đặc biệt, không mở role tuyển

  TC-68    SV chưa APPROVED eligibility nộp đơn                       403/409, giải thích lý do cho chính SV

  TC-69    Đào tạo OVERRIDE eligibility                               Có reason, reviewer, timestamp và audit

  TC-70    Upload file chưa SCANNED/READY vào CV                      409 FILE_NOT_READY

  TC-71    API file trả object_key từ client đoán                     403/404, không truy cập trực tiếp storage

  TC-72    Tạo lịch trùng phòng hoàn toàn/đè một phần                 409 DEFENSE_TIME_CONFLICT

  TC-73    Lịch sát nhau: kết thúc 9:00 bắt đầu 9:00                  Được vì \[start,end) không chồng

  TC-74    Trùng thành viên hội đồng ở 2 phòng                        409, không thể bỏ qua chỉ vì khác phòng

  TC-75    HĐ thay người do vắng                                      Lưu member cũ, biên bản và lịch sử; không dùng điểm cũ không còn required

  TC-76    Vắng bảo vệ có giấy phép                                   POSTPONED/ABSENT_EXCUSED; điểm HĐ NULL, không 0

  TC-77    Thiếu 1 phiếu hội đồng required                            INCOMPLETE; không tính/khóa

  TC-78    Đăng điểm chưa LOCKED                                      409 GRADE_NOT_LOCKED

  TC-79    Từ LOCKED sửa trực tiếp final_score                        403/409; dữ liệu giữ nguyên

  TC-80    Phúc khảo được duyệt                                       Tạo grade version+1, old preserved, is_current chuyển nguyên tử

  TC-81    Áp dụng policy mới sau khóa                                Điểm đã khóa không thay đổi vì policy_snapshot

  TC-82    Làm tròn 8.05 bằng HALF_UP                                 Giá trị hiển thị 8.1 theo policy, không dùng float nhị phân

  TC-83    Đăng xuất JWT vẫn còn 12 phút                              API phải trả 401 ngay vì sid revoked

  TC-84    Tài khoản đổi role qua nhiều tab                           Access cũ không dùng quyền bị thu hồi

  TC-85    DN A thử lấy CV DN B qua download                          403/404, audit và signed URL không cấp

  TC-86    Import hai đợt có cùng mã SV                               Không tạo hai user; ghi enrollment theo offering đúng
  -----------------------------------------------------------------------------------------------------------------------------------------------

## I.1. Định nghĩa hoàn thành MVP theo module

-   Auth/học vụ: tạo user theo import/mời, JWT revoke hiệu lực ngay, mô hình role-scope, eligibility xác nhận, migration chạy sạch.

-   DN & tuyển: hoạt động với 2 DN thuộc 2 khoa/đợt; quota concurrency test thành công; CV không lộ chéo; tin cần khoa duyệt.

-   Thực tập: 2 luồng partner/external hợp nhất ở placement; SV chỉ nộp cuối kỳ; phiếu DN xác minh trước điểm.

-   Đồ án: đề xuất hoặc GVHD giao; master+version; báo cáo tuần có minh chứng; phản biện riêng; xét READY.

-   Bảo vệ & điểm: lịch không overlap; HĐ 3 thành viên; mọi thành phần đầy đủ; APPROVED→LOCKED→PUBLISHED; phúc khảo sinh version.

-   Chất lượng: migration Alembic, Pytest cases P0/P1, OpenAPI export, Docker compose healthchecks, logs không lộ token/file, seed dữ liệu demo.

## I.2. Lộ trình 16 tuần tinh gọn

  ---------------------------------------------------------------------------------------------------------------------------
  **Tuần**   **Phạm vi**                                                    **Sản phẩm kiểm chứng**
  ---------- -------------------------------------------------------------- -------------------------------------------------
  1--2       Chốt policy và ERD 57 bảng; migration theo domain; auth core   Migrate sạch + đăng nhập/role-scope/eligibility

  3--4       Mở đợt, import lớp/SV, hồ sơ, token phiên, quên mật khẩu       Demo tài khoản đủ vai trò

  5--6       DN liên kết, moderation tin, CV upload, reserve quota          Demo DN đăng tin → SV ứng tuyển → nhận chỗ

  7--8       External DN, placement, hồ sơ cuối kỳ, phiếu DN                Demo đủ 2 luồng thực tập và duyệt điểm TT

  9--10      Đề tài, phân GVHD, phiên bản đề xuất, kế hoạch tuần            Demo nộp DOCX đề tài và 2 tuần báo cáo

  11--12     Báo cáo/nhận xét tuần, bài cuối kỳ, phản biện, xét READY       Demo GVPB yêu cầu sửa và khoa chốt điều kiện

  13--14     HĐ, lịch xung đột, biên bản, rubric, điểm/lock/publish         Demo 3 thành viên chấm và xuất bảng điểm

  15--16     Phúc khảo, audit, phân quyền, kiểm thử concurrency, tài liệu   Bộ TC-01..TC-86, Docker compose, bàn giao
  ---------------------------------------------------------------------------------------------------------------------------

## I.3. Danh mục quyết định cấu hình bắt buộc trước dữ liệu production

  ----------------------------------------------------------------------------------------------------------------------------------------
  **Khóa cấu hình**                      **Giá trị V1.2 đề xuất**                               **Nơi sử dụng**
  -------------------------------------- ------------------------------------------------------ ------------------------------------------
  credits_tt / credits_datn              4 / 8                                                  grading_policies

  weight_tt / weight_datn                0.40 / 0.60                                            grading_policies

  weight_advisor / weight_council        0.40 / 0.60                                            grading_policies

  min_pass_tt / datn / council / final   5.0 / 5.0 / 5.0 / 5.0                                  grading_policies.policy_json

  round_mode / digits                    ROUND_HALF_UP / 1                                      grading_policies.policy_json

  required_panel_members                 3                                                      grading_policies.policy_json

  reviewer_required                      true                                                   course_offerings / policy_json

  offer_reservation_hours                72                                                     course_offerings / enterprise settings

  max_weekly_revisions / revision_days   3 / 7                                                  course_offerings / assignment exceptions

  max_redefenses_in_offering             1                                                      grading_policies.policy_json

  cv_retention_after_offering_months     24 (chỉ mặc định tham khảo, tùy quy định về lưu trữ)   privacy/data retention policy

  jwt_minutes / reset_minutes            15 / 20                                                auth settings
  ----------------------------------------------------------------------------------------------------------------------------------------
