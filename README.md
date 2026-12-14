# Air Quality Forecast Platform (Beijing Multi-Site PM2.5 Telemetry)

Nền tảng giám sát và dự báo nồng độ bụi mịn **PM2.5** theo thời gian thực cho **12 trạm quan trắc tại Bắc Kinh**, xây dựng bằng **FastAPI**, **scikit-learn / joblib** (`rf-ensemble-v1`), **SQLite**, xác thực **JWT + Cookie** và giao diện **Cyber-Atmospheric Dashboard** sử dụng **Chart.js**[cite: 2, 3, 4].

- **Live Web (Render):** `https://air-quality-forecast-platform.onrender.com/` và `https://air-quality-forecast-platform-lg7a.onrender.com/login`[cite: 4, 7]
- **GitHub Repository:** `https://github.com/LGprovip/air-quality-forecast-platform.git`[cite: 7]

---

## 1. Tổng quan & Tính năng chính

- **Thu thập dữ liệu quan trắc thời gian thực (`consumer.py`):** Luồng nền tiếp nhận dữ liệu từ 12 trạm, theo dõi trạng thái kết nối, `source_session_id`, `last_sequence` và bộ đệm 24 giờ cho từng trạm trước khi tạo dự báo[cite: 2, 5].
- **Dự báo PM2.5 theo khung giờ (`model_service.py` & `feature_builder.py`):** Nạp mô hình `rf-ensemble-v1` (`artifacts/model.joblib`), danh sách cột đặc trưng (`artifacts/feature_columns.json`) và chỉ số đánh giá (`artifacts/metrics.json`: RMSE, MAE, R²) để suy luận PM2.5[cite: 2, 4].
- **Lưu trữ & truy vấn lịch sử SQL (`db.py`):** Lưu bản ghi quan trắc và dự báo theo từng trạm vào cơ sở dữ liệu trong thư mục `data/`, phục vụ biểu đồ lịch sử, tìm kiếm/sắp xếp 12 trạm và xuất CSV[cite: 2, 3, 4].
- **Xác thực người dùng (`auth.py`, `login.html`, `register.html`):** Hỗ trợ đăng ký tài khoản mới, đăng nhập, đăng xuất và bảo vệ phiên làm việc bằng cookie[cite: 7, 8].
- **Giao diện Cyber-Atmospheric Dashboard (`dashboard.html`, `dashboard.js`, `styles.css`):** Hiển thị 4 thẻ KPI (`PM2.5 quan trắc`, `PM2.5 dự báo`, `Forecast horizon`, `Test RMSE / MAE` & `R²`), biểu đồ `Chart.js` cập nhật định kỳ (`Auto: 5s`), bảng so sánh 12 trạm và nút xuất CSV[cite: 2, 4].

---

## 2. Cấu trúc thư mục chi tiết

```text
air-quality-forecast-platform/
├── .venv/                         # Môi trường ảo Python cục bộ (không đẩy lên Git)
├── .vscode/                       # Cấu hình VS Code cho workspace và debug
│   └── launch.json                # Cấu hình chạy/debug ứng dụng trong VS Code
│
├── artifacts/                     # Tài nguyên mô hình học máy đã huấn luyện
│   ├── feature_columns.json       # Danh sách và thứ tự các cột đặc trưng đầu vào
│   ├── metrics.json               # Chỉ số đánh giá mô hình (RMSE, MAE, R²) trên tập kiểm thử
│   └── model.joblib               # Tệp trọng số mô hình dự báo PM2.5 (rf-ensemble-v1)
│
├── data/                          # Dữ liệu đầu vào và cơ sở dữ liệu SQLite khi chạy ứng dụng
│
├── forecast_app/                  # Gói ứng dụng chính (FastAPI + giao diện + xử lý dữ liệu)
│   ├── static/                    # Tài nguyên tĩnh phục vụ qua /static
│   │   ├── dashboard.js           # Xử lý gọi API, vẽ biểu đồ Chart.js, lọc/sắp xếp bảng & xuất CSV
│   │   └── styles.css             # Giao diện Cyber-Atmospheric cho trang Auth và Dashboard
│   │
│   ├── templates/                 # Các tệp giao diện HTML (Jinja2)
│   │   ├── dashboard.html         # Giao diện Dashboard chính
│   │   ├── login.html             # Giao diện đăng nhập hệ thống
│   │   └── register.html          # Giao diện đăng ký tài khoản mới
│   │
│   ├── training/                  # Mã nguồn huấn luyện và đánh giá mô hình
│   ├── __init__.py                # Khai báo package forecast_app
│   ├── auth.py                    # Xử lý mật khẩu, token/cookie xác thực và thông tin người dùng
│   ├── config.py                  # Cấu hình biến môi trường, đường dẫn model/DB và tham số hệ thống
│   ├── consumer.py                # Vòng lặp nền tiêu thụ dữ liệu telemetry và cập nhật buffer trạm
│   ├── db.py                      # Khởi tạo bảng SQLite, lưu kết quả dự báo và truy vấn lịch sử
│   ├── feature_builder.py         # Xây dựng đặc trưng chuỗi thời gian cho suy luận
│   ├── main.py                    # Khởi tạo FastAPI app, lifespan, routes giao diện & REST API
│   ├── model_service.py           # Nạp model/metrics/feature_columns và dự đoán PM2.5
│   └── schemas.py                 # Các Pydantic schema cho request/response của API
│
├── .gitignore                     # Danh sách tệp/thư mục bỏ qua khi đẩy lên Git
├── requirements.txt               # Danh sách thư viện Python cần thiết
└── README.md                      # Tài liệu mô tả dự án và hướng dẫn vận hành
```

---

## 3. Các Endpoint API chính

| Phương thức | Đường dẫn | Mô tả chức năng |
| :--- | :--- | :--- |
| `GET` | `/login` | Hiển thị trang đăng nhập[cite: 7] |
| `GET` | `/register` | Hiển thị trang đăng ký tài khoản[cite: 8] |
| `GET` | `/` | Hiển thị trang Dashboard chính[cite: 2] |
| `POST` | `/api/auth/register` | Đăng ký tài khoản mới và thiết lập phiên đăng nhập[cite: 8] |
| `POST` | `/api/auth/login` | Xác thực thông tin đăng nhập và gán cookie phiên[cite: 2] |
| `POST` | `/api/auth/logout` | Đăng xuất và xóa cookie phiên |
| `GET` | `/health` | Kiểm tra trạng thái consumer, session, sequence và số trạm sẵn sàng[cite: 2] |
| `GET` | `/api/v1/model` | Lấy thông tin phiên bản mô hình, horizon và chỉ số `RMSE`, `MAE`, `R²`[cite: 2] |
| `GET` | `/api/v1/forecasts/latest` | Lấy kết quả quan trắc và dự báo mới nhất của 12 trạm[cite: 2] |
| `GET` | `/api/v1/history/forecasts` | Lấy lịch sử quan trắc & dự báo theo `station` và `limit` từ SQL[cite: 2] |

---

## 4. Các lệnh chạy Local & Đẩy code lên GitHub

### Chạy ứng dụng trên máy cục bộ (PowerShell)
```powershell
git clone [https://github.com/LGprovip/air-quality-forecast-platform.git](https://github.com/LGprovip/air-quality-forecast-platform.git)
cd air-quality-forecast-platform
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn forecast_app.main:app --reload --port 8100
```

### Đẩy code lên GitHub (để Render tự build & deploy)
```powershell
git status
git add .
git commit -m "Update README with full documentation and commands"
git push
```

---

## 5. Cấu hình triển khai trên Render

- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `uvicorn forecast_app.main:app --host 0.0.0.0 --port $PORT`