# config.py

class Config:
    # Cấu hình MySQL (dành cho flask_mysqldb)
    MYSQL_HOST = 'localhost'          # hoặc '127.0.0.1'
    MYSQL_USER = 'root'               # tài khoản mặc định của XAMPP/WAMP
    MYSQL_PASSWORD = 'DNoHz137@'               # để trống nếu bạn chưa đặt mật khẩu
    MYSQL_DB = 'quanly_maugiao'       # tên database bạn đã tạo trong MySQL
    MYSQL_CURSORCLASS = 'DictCursor'  # giúp kết quả trả về dạng dictionary

    # Khóa bí mật cho Flask (dùng flash message, session)
    SECRET_KEY = 'khoabimat123'
