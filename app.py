from flask import Flask, render_template, request, redirect, url_for, flash, session, send_file, jsonify
from flask_mysqldb import MySQL
import MySQLdb.cursors, MySQLdb, pymysql
from config import Config
from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime, date
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import os, io
from datetime import date, datetime
import MySQLdb
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# Đăng ký font hỗ trợ tiếng Việt
pdfmetrics.registerFont(TTFont('DejaVu', 'DejaVuSans.ttf'))

# Cấu hình Flask & MySQL
app = Flask(__name__)
app.config.from_object(Config)
mysql = MySQL(app)

# Scheduler nền (nếu có sử dụng)
scheduler = BackgroundScheduler()


# -----------------------------
# TRANG CHỦ
# -----------------------------
@app.route('/')
def index():
    if 'user' not in session:
        return redirect(url_for('login'))

    role = session.get('role')
    if role == 'admin':
        return redirect(url_for('admin_home'))
    elif role == 'giaovien':
        return redirect(url_for('giaovien_home'))
    elif role == 'phuhuynh':
        return redirect(url_for('phuhuynh_dashboard'))

    return render_template('index.html', user=session['user'], role=role)


# -----------------------------
# ĐĂNG NHẬP
# -----------------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password'].strip()

        cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        cur.execute("""
            SELECT * FROM nguoi_dung 
            WHERE ten_dang_nhap = %s AND mat_khau = SHA2(%s, 256)
        """, (username, password))
        user = cur.fetchone()
        cur.close()

        if user:
            # 🔹 Xóa session cũ để tránh xung đột
            session.clear()

            # 🔹 Lưu session chuẩn
            session['loggedin'] = True
            session['user_id'] = user['id']
            session['role'] = user['vai_tro']
            session['user'] = {
                'id': user['id'],
                'ho_ten': user['ho_ten'],
                'vai_tro': user['vai_tro'],
                'ten_dang_nhap': user['ten_dang_nhap'],
                'email': user.get('email'),
                'sdt': user.get('sdt')
            }

            flash(f"🎉 Đăng nhập thành công! Xin chào {user['ho_ten']}", "success")

            # 🔹 Điều hướng theo vai trò
            if user['vai_tro'] == 'admin':
                return redirect(url_for('admin_home'))
            elif user['vai_tro'] == 'giaovien':
                return redirect(url_for('giaovien_home'))
            elif user['vai_tro'] == 'phuhuynh':
                return redirect(url_for('phuhuynh_dashboard'))
            else:
                flash("Không xác định được vai trò người dùng!", "danger")
                return redirect(url_for('login'))
        else:
            flash("❌ Sai tên đăng nhập hoặc mật khẩu!", "danger")

    return render_template('login.html')


# -----------------------------
# ĐĂNG XUẤT
# -----------------------------
@app.route('/logout')
def logout():
    session.clear()
    flash("Đã đăng xuất!", "info")
    return redirect(url_for('login'))


# -----------------------------
# TRANG ADMIN
# -----------------------------
@app.route('/admin')
def admin_home():
    if session.get('role') != 'admin':
        flash("Bạn không có quyền truy cập trang này!", "danger")
        return redirect(url_for('index'))
    return render_template('admin/admin_home.html', user=session['user'])


# -----------------------------
# QUẢN LÝ LỚP HỌC
# -----------------------------
@app.route('/admin/lop-hoc', methods=['GET', 'POST'])
def admin_lop_hoc():
    # 🔒 Kiểm tra quyền admin
    if session.get('role') != 'admin':
        flash("🚫 Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # 🔍 Lấy từ khóa tìm kiếm (nếu có)
    tu_khoa = request.form.get('tu_khoa', '').strip()

    if tu_khoa:
        # 🔹 Tìm lớp theo tên (không phân biệt hoa thường)
        cur.execute("""
            SELECT 
                l.id,
                l.ten_lop,
                l.giao_vien_chu_nhiem,
                l.si_so
            FROM lop_hoc AS l
            WHERE LOWER(l.ten_lop) LIKE LOWER(%s)
            ORDER BY l.ten_lop ASC
        """, (f"%{tu_khoa}%",))
        ds_lop = cur.fetchall()
        if not ds_lop:
            flash(f"🔍 Không tìm thấy lớp nào phù hợp với từ khóa '{tu_khoa}'!", "info")
    else:
        # 🔹 Hiển thị toàn bộ lớp
        cur.execute("""
            SELECT 
                l.id,
                l.ten_lop,
                l.giao_vien_chu_nhiem,
                l.si_so
            FROM lop_hoc AS l
            ORDER BY l.ten_lop ASC
        """)
        ds_lop = cur.fetchall()
        if not ds_lop:
            flash("⚠️ Hiện chưa có lớp học nào trong hệ thống!", "info")

    cur.close()
    return render_template('admin/quanly_lophoc.html', ds_lop=ds_lop, tu_khoa=tu_khoa, user=session.get('user'))




@app.route('/admin/lop-hoc/them', methods=['GET', 'POST'])
def admin_them_lop_hoc():
    # Kiểm tra quyền truy cập
    if session.get('role') != 'admin':
        flash("🚫 Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # 🔹 Lấy danh sách giáo viên
    cur.execute("SELECT id, ho_ten FROM nguoi_dung WHERE vai_tro = 'giaovien'")
    ds_gv = cur.fetchall()

    if not ds_gv:
        cur.close()
        flash("⚠️ Không thể tạo lớp học vì chưa có giáo viên!", "warning")
        return redirect(url_for('admin_lop_hoc'))

    # 🔹 Khi người dùng nhấn nút Thêm
    if request.method == 'POST':
        ten_lop = request.form['ten_lop'].strip()
        id_gv = request.form['id_gv']
        si_so = 0

        # ✅ Kiểm tra lớp trùng tên
        cur.execute("SELECT COUNT(*) AS count FROM lop_hoc WHERE ten_lop = %s", (ten_lop,))
        result = cur.fetchone()
        if result and result['count'] > 0:
            flash("⚠️ Tên lớp đã tồn tại, vui lòng chọn tên khác!", "warning")
            cur.close()
            return redirect(url_for('admin_them_lop_hoc'))

        # 🔹 Lấy họ tên giáo viên
        cur.execute("SELECT ho_ten FROM nguoi_dung WHERE id = %s", (id_gv,))
        gv = cur.fetchone()
        ten_gv = gv['ho_ten'] if gv else None

        # 🔹 Thực hiện thêm mới
        try:
            cur.execute("""
                INSERT INTO lop_hoc (ten_lop, id_gv, giao_vien_chu_nhiem, si_so)
                VALUES (%s, %s, %s, %s)
            """, (ten_lop, id_gv, ten_gv, si_so))
            mysql.connection.commit()
            flash("✅ Thêm lớp học thành công!", "success")
        except Exception as e:
            mysql.connection.rollback()
            flash(f"❌ Lỗi khi thêm lớp học: {str(e)}", "danger")
        finally:
            cur.close()

        return redirect(url_for('admin_lop_hoc'))

    cur.close()
    return render_template('admin/them_lop.html', ds_gv=ds_gv, user=session.get('user'))



@app.route('/admin/lop-hoc/sua/<int:id>', methods=['GET', 'POST'])
def admin_sua_lop_hoc(id):
    if session.get('role') != 'admin':
        flash("🚫 Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cur.execute("SELECT * FROM lop_hoc WHERE id = %s", (id,))
    lop = cur.fetchone()

    # lấy danh sách giáo viên để render select
    cur.execute("SELECT id, ho_ten FROM nguoi_dung WHERE vai_tro = 'giaovien'")
    ds_gv = cur.fetchall()

    if not lop:
        cur.close()
        flash("⚠️ Không tìm thấy lớp học!", "warning")
        return redirect(url_for('admin_lop_hoc'))

    if request.method == 'POST':
        # bảo vệ: dùng .get để tránh BadRequestKeyError
        ten_lop = request.form.get('ten_lop', '').strip()
        id_gv = request.form.get('id_gv')          # có thể là None
        si_so = request.form.get('si_so', '0').strip()

        # debug nhanh: in ra terminal (xóa sau khi fix)
        print("DEBUG form:", request.form)  

        # kiểm tra bắt buộc
        if not ten_lop:
            flash("Vui lòng nhập tên lớp.", "warning")
            cur.close()
            return redirect(url_for('admin_sua_lop_hoc', id=id))

        if not id_gv:
            # nếu id_gv không có -> thông báo cho user, không crash
            flash("Vui lòng chọn giáo viên chủ nhiệm.", "warning")
            cur.close()
            return redirect(url_for('admin_sua_lop_hoc', id=id))

        try:
            # lấy ho_ten từ id_gv
            cur.execute("SELECT ho_ten FROM nguoi_dung WHERE id = %s", (id_gv,))
            gv = cur.fetchone()
            ten_gv = gv['ho_ten'] if gv else None

            cur.execute("""
                UPDATE lop_hoc
                SET ten_lop = %s, id_gv = %s, giao_vien_chu_nhiem = %s, si_so = %s
                WHERE id = %s
            """, (ten_lop, id_gv, ten_gv, si_so or 0, id))
            mysql.connection.commit()
            flash("✅ Cập nhật lớp học thành công!", "success")
        except Exception as e:
            mysql.connection.rollback()
            flash(f"❌ Lỗi khi cập nhật: {e}", "danger")
        finally:
            cur.close()

        return redirect(url_for('admin_lop_hoc'))

    cur.close()
    return render_template('admin/sua_lop.html', lop=lop, ds_gv=ds_gv, user=session.get('user'))


@app.route('/admin/lop-hoc/xoa/<int:id>', methods=['GET', 'POST'])
def admin_xoa_lop_hoc(id):
    if session.get('role') != 'admin':
        flash("🚫 Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # Lấy thông tin lớp học
    cur.execute("SELECT * FROM lop_hoc WHERE id = %s", (id,))
    lop = cur.fetchone()

    if not lop:
        flash("⚠️ Không tìm thấy lớp học!", "warning")
        cur.close()
        return redirect(url_for('admin_lop_hoc'))

    # Lấy danh sách lớp khác (để chuyển học sinh nếu cần)
    cur.execute("SELECT id, ten_lop, si_so FROM lop_hoc WHERE id != %s", (id,))
    lop_khac = cur.fetchall()

    if request.method == 'POST':
        action = request.form.get('action')

        # === Trường hợp 1: Xóa luôn toàn bộ trẻ trong lớp ===
        if action == 'delete_all':
            cur.execute("DELETE FROM tre_em WHERE id_lop = %s", (id,))
            cur.execute("DELETE FROM lop_hoc WHERE id = %s", (id,))
            mysql.connection.commit()
            cur.close()
            flash("🗑️ Đã xóa lớp học và toàn bộ trẻ trong lớp!", "info")
            return redirect(url_for('admin_lop_hoc'))

        # === Trường hợp 2: Chuyển trẻ sang lớp khác ===
        elif action == 'move_children':
            id_lop_moi = request.form.get('id_lop_moi')

            if not id_lop_moi:
                flash("⚠️ Vui lòng chọn lớp để chuyển trẻ sang!", "warning")
                return redirect(url_for('admin_xoa_lop_hoc', id=id))

            # Đếm số trẻ trong lớp
            cur.execute("SELECT COUNT(*) AS so_tre FROM tre_em WHERE id_lop = %s", (id,))
            so_tre = cur.fetchone()['so_tre']

            # Chuyển học sinh sang lớp mới
            cur.execute("UPDATE tre_em SET id_lop = %s WHERE id_lop = %s", (id_lop_moi, id))
            # Cập nhật sĩ số lớp mới
            cur.execute("UPDATE lop_hoc SET si_so = si_so + %s WHERE id = %s", (so_tre, id_lop_moi))
            # Xóa lớp cũ
            cur.execute("DELETE FROM lop_hoc WHERE id = %s", (id,))
            mysql.connection.commit()

            cur.close()
            flash("✅ Đã chuyển toàn bộ trẻ sang lớp mới và xóa lớp cũ!", "success")
            return redirect(url_for('admin_lop_hoc'))

    cur.close()
    return render_template('admin/admin_xoa_lop_hoc.html', lop=lop, lop_khac=lop_khac, user=session.get('user'))



# -----------------------------
# QUẢN LÝ TRẺ EM
# -----------------------------
@app.route('/admin/tre-em', methods=['GET', 'POST'])
def admin_tre_em():
    if session.get('role') != 'admin':
        flash("Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    tu_khoa = ""
    id_lop = None

    # 🔹 Lấy danh sách lớp để hiển thị trong dropdown tìm kiếm
    cur.execute("SELECT id, ten_lop FROM lop_hoc ORDER BY ten_lop ASC")
    ds_lop = cur.fetchall()

    # 🔹 Nếu người dùng nhấn tìm kiếm
    if request.method == 'POST':
        tu_khoa = request.form.get('tu_khoa', '').strip()
        id_lop = request.form.get('id_lop', '').strip()

        query = """
            SELECT tre_em.id, tre_em.ho_ten, tre_em.ngay_sinh, tre_em.gioi_tinh, 
                   tre_em.dia_chi, tre_em.sdt_lien_he, lop_hoc.ten_lop, 
                   nguoi_dung.ho_ten AS phu_huynh
            FROM tre_em
            LEFT JOIN lop_hoc ON tre_em.id_lop = lop_hoc.id
            LEFT JOIN nguoi_dung ON tre_em.id_phu_huynh = nguoi_dung.id
            WHERE 1=1
        """
        params = []

        # 🔸 Tìm theo tên trẻ
        if tu_khoa:
            query += " AND tre_em.ho_ten LIKE %s"
            params.append(f"%{tu_khoa}%")

        # 🔸 Tìm theo lớp học
        if id_lop:
            query += " AND tre_em.id_lop = %s"
            params.append(id_lop)

        query += " ORDER BY tre_em.ho_ten ASC"
        cur.execute(query, tuple(params))
    else:
        # 🔹 Mặc định hiển thị toàn bộ danh sách
        cur.execute("""
            SELECT tre_em.id, tre_em.ho_ten, tre_em.ngay_sinh, tre_em.gioi_tinh, tre_em.dia_chi, tre_em.sdt_lien_he,
                   lop_hoc.ten_lop, nguoi_dung.ho_ten AS phu_huynh
            FROM tre_em
            LEFT JOIN lop_hoc ON tre_em.id_lop = lop_hoc.id
            LEFT JOIN nguoi_dung ON tre_em.id_phu_huynh = nguoi_dung.id
            ORDER BY tre_em.ho_ten ASC
        """)

    tre_em = cur.fetchall()
    cur.close()

    return render_template(
        'admin/quanly_treem.html',
        tre_em=tre_em,
        ds_lop=ds_lop,
        tu_khoa=tu_khoa,
        id_lop=id_lop,
        user=session['user']
    )



from decimal import Decimal
import unicodedata
from datetime import datetime

def normalize_text(s: str) -> str:
    """Chuẩn hoá: lower, remove accents, strip"""
    if s is None:
        return ''
    s = str(s).strip().lower()
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(ch for ch in s if not unicodedata.combining(ch))
    return ' '.join(s.split())

@app.route('/admin/tre-em/them', methods=['GET', 'POST'])
def admin_them_tre_em():
    if session.get('role') != 'admin':
        flash("🚫 Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cur.execute("SELECT id, ten_lop FROM lop_hoc")
    ds_lop = cur.fetchall()

    if request.method == 'POST':
        ho_ten = request.form.get('ho_ten', '').strip()
        ngay_sinh = request.form.get('ngay_sinh', '').strip()
        gioi_tinh = request.form.get('gioi_tinh', '').strip()
        dia_chi = request.form.get('dia_chi', '').strip()
        sdt_lien_he = request.form.get('sdt_lien_he', '').strip()
        email_phu_huynh = request.form.get('email_phu_huynh', '').strip()
        ten_phu_huynh = request.form.get('ten_phu_huynh', '').strip()
        try:
            id_lop = int(request.form.get('id_lop', 0))
        except ValueError:
            id_lop = 0

        if not ho_ten or not ngay_sinh or not id_lop or not sdt_lien_he:
            flash("⚠️ Vui lòng điền đầy đủ: họ tên, ngày sinh, lớp và SĐT phụ huynh.", "warning")
            cur.close()
            return redirect(url_for('admin_them_tre_em'))

        # --- Kiểm tra trùng trẻ ---
        cur.execute("SELECT id FROM tre_em WHERE ho_ten=%s AND sdt_lien_he=%s", (ho_ten, sdt_lien_he))
        if cur.fetchone():
            flash(f"⚠️ Trẻ {ho_ten} với số điện thoại {sdt_lien_he} đã tồn tại.", "danger")
            cur.close()
            return redirect(url_for('admin_them_tre_em'))

        # --- Lấy hoặc tạo phụ huynh ---
        cur.execute("SELECT id FROM nguoi_dung WHERE vai_tro='phuhuynh' AND ten_dang_nhap=%s", (sdt_lien_he,))
        ph = cur.fetchone()
        if ph:
            id_phu_huynh = ph['id']
        else:
            cur.execute("""
                INSERT INTO nguoi_dung (ten_dang_nhap, mat_khau, ho_ten, vai_tro, email, sdt)
                VALUES (%s, SHA2('123456',256), %s, 'phuhuynh', %s, %s)
            """, (sdt_lien_he, ten_phu_huynh, email_phu_huynh, sdt_lien_he))
            mysql.connection.commit()
            id_phu_huynh = cur.lastrowid

        # --- Thêm trẻ ---
        cur.execute("""
            INSERT INTO tre_em (ho_ten, ngay_sinh, gioi_tinh, dia_chi, sdt_lien_he, id_lop, id_phu_huynh)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (ho_ten, ngay_sinh, gioi_tinh, dia_chi, sdt_lien_he, id_lop, id_phu_huynh))
        mysql.connection.commit()
        id_tre = cur.lastrowid

        # --- Tạo bản ghi sức khỏe mặc định ---
        today = datetime.now().date()
        cur.execute("""
            INSERT INTO suc_khoe (id_tre, ngay_kiem_tra, nhiet_do, can_nang, nhan_xet)
            VALUES (%s, %s, NULL, NULL, 'Mặc định khi thêm trẻ')
        """, (id_tre, today))
        mysql.connection.commit()

        # --- Cập nhật sĩ số lớp ---
        cur.execute("UPDATE lop_hoc SET si_so = si_so + 1 WHERE id = %s", (id_lop,))
        mysql.connection.commit()

        # --- Lấy số tiền học phí từ bảng quy_dinh ---
        cur.execute("SELECT gia_tri, don_vi FROM quy_dinh WHERE ten_quy_dinh = 'Học phí mặc định'")
        row = cur.fetchone()
        if row:
            so_tien = row['gia_tri']
            don_vi = row['don_vi']
        else:
            so_tien = 0
            don_vi = 'VND'

        # --- Tạo bản ghi học phí tháng hiện tại ---
        thang = today.month
        nam = today.year
        cur.execute("""
            INSERT INTO hoc_phi (id_tre, thang, nam, so_tien, trang_thai, ngay_dong)
            VALUES (%s, %s, %s, %s, 'chua_dong', NULL)
        """, (id_tre, thang, nam, so_tien))
        mysql.connection.commit()

        cur.close()
        flash(f"✅ Thêm trẻ thành công (đã tạo bản ghi sức khỏe và học phí {so_tien:.0f} {don_vi}).", "success")
        return redirect(url_for('admin_tre_em'))

    cur.close()
    return render_template('admin/them_tre.html', ds_lop=ds_lop)


from decimal import Decimal
import unicodedata

def normalize_text(s: str) -> str:
    """Chuẩn hoá chuỗi để tìm quy định"""
    if s is None:
        return ''
    s = str(s).strip().lower()
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(ch for ch in s if not unicodedata.combining(ch))
    return ' '.join(s.split())

@app.route('/admin/tre-em/sua/<int:id>', methods=['GET', 'POST'])
def admin_sua_tre_em(id):
    if session.get('role') != 'admin':
        flash("Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # --- Danh sách lớp và phụ huynh ---
    cur.execute("SELECT id, ten_lop, si_so FROM lop_hoc")
    ds_lop = cur.fetchall()

    cur.execute("SELECT id, ho_ten FROM nguoi_dung WHERE vai_tro = 'phuhuynh'")
    ds_ph = cur.fetchall()

    # --- Lấy thông tin trẻ ---
    cur.execute("""
        SELECT id, ho_ten, ngay_sinh, gioi_tinh, dia_chi, sdt_lien_he, id_lop, id_phu_huynh
        FROM tre_em WHERE id = %s
    """, (id,))
    tre = cur.fetchone()

    if not tre:
        flash("Không tìm thấy trẻ!", "danger")
        cur.close()
        return redirect(url_for('admin_tre_em'))

    # --- Lấy sĩ số tối đa từ bảng quy định ---
    cur.execute("SELECT ten_quy_dinh, gia_tri FROM quy_dinh")
    qd_rows = cur.fetchall()

    qd_map = {}
    for r in qd_rows:
        key = normalize_text(r.get('ten_quy_dinh', ''))
        val = r.get('gia_tri', 0)
        if isinstance(val, Decimal):
            val = float(val)
        else:
            try:
                val = float(val)
            except Exception:
                val = 0.0
        qd_map[key] = val

    def find_qd_by_keywords(keywords):
        for k, v in qd_map.items():
            if all(w in k for w in keywords):
                return v
        return None

    si_so_toi_da = find_qd_by_keywords(['si', 'so', 'toi', 'da']) or find_qd_by_keywords(['si', 'so'])
    si_so_toi_da = int(si_so_toi_da) if si_so_toi_da is not None else 0

    # --- Khi POST ---
    if request.method == 'POST':
        ho_ten = request.form['ho_ten']
        ngay_sinh = request.form['ngay_sinh']
        gioi_tinh = request.form['gioi_tinh']
        dia_chi = request.form['dia_chi']
        sdt_lien_he = request.form['sdt_lien_he']
        id_lop_moi = int(request.form['id_lop'])
        id_phu_huynh = int(request.form['id_phu_huynh'])
        id_lop_cu = tre['id_lop']

        # --- Nếu đổi lớp ---
        if id_lop_moi != id_lop_cu:
            # Lấy sĩ số hiện tại của lớp mới
            cur.execute("SELECT COUNT(*) AS cnt FROM tre_em WHERE id_lop = %s", (id_lop_moi,))
            so_tre_hien_tai = int(cur.fetchone()['cnt'])

            # Kiểm tra quy định sĩ số
            if si_so_toi_da > 0 and so_tre_hien_tai >= si_so_toi_da:
                flash(f"⚠️ Không thể chuyển: lớp mới đã đủ sĩ số ({so_tre_hien_tai}/{si_so_toi_da}).", "danger")
                cur.close()
                return redirect(url_for('admin_sua_tre_em', id=id))

        # --- Cập nhật tre_em ---
        cur.execute("""
            UPDATE tre_em 
            SET ho_ten=%s, ngay_sinh=%s, gioi_tinh=%s, dia_chi=%s, sdt_lien_he=%s, id_lop=%s, id_phu_huynh=%s
            WHERE id=%s
        """, (ho_ten, ngay_sinh, gioi_tinh, dia_chi, sdt_lien_he, id_lop_moi, id_phu_huynh, id))
        mysql.connection.commit()

        # --- Cập nhật sĩ số trong lớp ---
        try:
            if id_lop_moi != id_lop_cu:
                cur.execute("UPDATE lop_hoc SET si_so = si_so - 1 WHERE id = %s AND si_so > 0", (id_lop_cu,))
                cur.execute("UPDATE lop_hoc SET si_so = si_so + 1 WHERE id = %s", (id_lop_moi,))
                mysql.connection.commit()
        except Exception:
            mysql.connection.rollback()

        cur.close()
        flash("✅ Cập nhật thông tin trẻ thành công!", "success")
        return redirect(url_for('admin_tre_em'))

    cur.close()
    return render_template('admin/sua_tre.html', tre=tre, ds_lop=ds_lop, ds_ph=ds_ph)




@app.route('/admin/tre-em/xoa/<int:id>')
def admin_xoa_tre_em(id):
    if session.get('role') != 'admin':
        flash("Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # 1️⃣ Lấy id_lop và id_phu_huynh của trẻ sắp xóa
    cur.execute("SELECT id_lop, id_phu_huynh FROM tre_em WHERE id = %s", (id,))
    row = cur.fetchone()
    if not row:
        flash("Không tìm thấy trẻ em cần xóa!", "warning")
        cur.close()
        return redirect(url_for('admin_tre_em'))

    id_lop = row['id_lop']
    id_phu_huynh = row['id_phu_huynh']

    # 2️⃣ Xóa trẻ em (hoc_phi có ON DELETE CASCADE sẽ tự xóa)
    cur.execute("DELETE FROM tre_em WHERE id = %s", (id,))
    mysql.connection.commit()

    # 3️⃣ Giảm sĩ số lớp (nếu có)
    if id_lop:
        try:
            cur.execute(
                "UPDATE lop_hoc SET si_so = CASE WHEN si_so > 0 THEN si_so - 1 ELSE 0 END WHERE id = %s",
                (id_lop,)
            )
            mysql.connection.commit()
        except Exception:
            mysql.connection.rollback()

    # 4️⃣ Kiểm tra phụ huynh có còn trẻ nào không
    if id_phu_huynh:
        cur.execute("SELECT COUNT(*) AS so_con FROM tre_em WHERE id_phu_huynh = %s", (id_phu_huynh,))
        so_con = cur.fetchone()['so_con']

        # 5️⃣ Nếu phụ huynh không còn trẻ nào -> xóa tài khoản người dùng
        if so_con == 0:
            cur.execute("DELETE FROM nguoi_dung WHERE id = %s AND vai_tro = 'phuhuynh'", (id_phu_huynh,))
            mysql.connection.commit()
            flash("Phụ huynh không còn trẻ nào, tài khoản đã được xóa.", "info")

    cur.close()
    flash("Đã xóa trẻ em khỏi hệ thống!", "success")
    return redirect(url_for('admin_tre_em'))



# -----------------------------
# QUẢN LÝ NGƯỜI DÙNG
# -----------------------------
@app.route('/admin/nguoi-dung', methods=['GET', 'POST'])
def admin_nguoi_dung():
    # 🔒 Kiểm tra quyền truy cập
    if session.get('role') != 'admin':
        flash("🚫 Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # 🔹 Các giá trị mặc định cho tìm kiếm
    tu_khoa = ""
    sdt = ""
    vai_tro = ""

    # 🔹 Câu truy vấn gốc
    query = """
        SELECT id, ho_ten, ten_dang_nhap, vai_tro, email, sdt
        FROM nguoi_dung
        WHERE 1=1
    """
    params = []

    # 🔍 Nếu người dùng gửi form tìm kiếm
    if request.method == 'POST':
        tu_khoa = request.form.get('tu_khoa', '').strip()
        sdt = request.form.get('sdt', '').strip()
        vai_tro = request.form.get('vai_tro', '').strip()

        # Lọc theo tên
        if tu_khoa:
            query += " AND ho_ten LIKE %s"
            params.append(f"%{tu_khoa}%")

        # Lọc theo số điện thoại
        if sdt:
            query += " AND sdt LIKE %s"
            params.append(f"%{sdt}%")

        # Lọc theo vai trò
        if vai_tro:
            query += " AND vai_tro = %s"
            params.append(vai_tro)

    # 🔹 Thêm sắp xếp
    query += " ORDER BY vai_tro, ho_ten"

    cur.execute(query, tuple(params))
    users = cur.fetchall()
    cur.close()

    return render_template(
        'admin/quanly_nguoidung.html',
        users=users,
        user=session['user'],
        tu_khoa=tu_khoa,
        sdt=sdt,
        vai_tro=vai_tro
    )

# --- Thêm người dùng ---
@app.route('/admin/nguoi-dung/them', methods=['GET', 'POST'])
def admin_them_nguoi_dung():
    if session.get('role') != 'admin':
        flash("🚫 Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    if request.method == 'POST':
        ho_ten = request.form['ho_ten']
        ten_dang_nhap = request.form['ten_dang_nhap']
        mat_khau = hashlib.sha256(request.form['mat_khau'].encode()).hexdigest()
        email = request.form['email']
        sdt = request.form['sdt']
        vai_tro = request.form['vai_tro']

        cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        try:
            cur.execute("""
                INSERT INTO nguoi_dung (ten_dang_nhap, mat_khau, ho_ten, email, sdt, vai_tro)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (ten_dang_nhap, mat_khau, ho_ten, email, sdt, vai_tro))
            mysql.connection.commit()
            flash("✅ Thêm người dùng thành công!", "success")
        except Exception as e:
            mysql.connection.rollback()
            flash(f"❌ Lỗi khi thêm người dùng: {str(e)}", "danger")
        finally:
            cur.close()

        return redirect(url_for('admin_nguoi_dung'))

    return render_template('admin/them_nguoidung.html')



# --- Sửa người dùng ---
@app.route('/admin/nguoi-dung/sua/<int:id>', methods=['GET', 'POST'])
def admin_sua_nguoi_dung(id):
    if session.get('role') != 'admin':
        flash("🚫 Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cur.execute("SELECT * FROM nguoi_dung WHERE id = %s", (id,))
    user = cur.fetchone()

    if not user:
        flash("❌ Không tìm thấy người dùng!", "danger")
        cur.close()
        return redirect(url_for('admin_nguoi_dung'))

    if request.method == 'POST':
        ho_ten = request.form['ho_ten'].strip()
        ten_dang_nhap = request.form['ten_dang_nhap'].strip()
        vai_tro = request.form['vai_tro']
        email = request.form['email'].strip()
        sdt = request.form['sdt'].strip()
        mat_khau = request.form.get('mat_khau', '').strip()

        # 🔍 Kiểm tra trùng tên đăng nhập (trừ user hiện tại)
        cur.execute("SELECT * FROM nguoi_dung WHERE ten_dang_nhap = %s AND id != %s", (ten_dang_nhap, id))
        existing_user = cur.fetchone()
        if existing_user:
            flash("⚠️ Tên đăng nhập đã tồn tại. Vui lòng chọn tên khác!", "danger")
            cur.close()
            return redirect(url_for('admin_sua_nguoi_dung', id=id))

        # 🔍 (Tuỳ chọn) Kiểm tra trùng email
        cur.execute("SELECT * FROM nguoi_dung WHERE email = %s AND id != %s", (email, id))
        existing_email = cur.fetchone()
        if existing_email:
            flash("⚠️ Email này đã được sử dụng!", "warning")
            cur.close()
            return redirect(url_for('admin_sua_nguoi_dung', id=id))

        # 🧩 Cập nhật thông tin
        if mat_khau:
            cur.execute("""
                UPDATE nguoi_dung
                SET ho_ten=%s, ten_dang_nhap=%s, vai_tro=%s, email=%s, sdt=%s, mat_khau=SHA2(%s,256)
                WHERE id=%s
            """, (ho_ten, ten_dang_nhap, vai_tro, email, sdt, mat_khau, id))
        else:
            cur.execute("""
                UPDATE nguoi_dung
                SET ho_ten=%s, ten_dang_nhap=%s, vai_tro=%s, email=%s, sdt=%s
                WHERE id=%s
            """, (ho_ten, ten_dang_nhap, vai_tro, email, sdt, id))

        mysql.connection.commit()
        cur.close()

        flash("✅ Cập nhật thông tin người dùng thành công!", "success")
        return redirect(url_for('admin_nguoi_dung'))

    cur.close()
    return render_template('admin/sua_nguoidung.html', user=user)



# --- Xóa người dùng ---
from flask import Flask, render_template, request, redirect, url_for, flash, session
import MySQLdb
import hashlib

@app.route('/admin/nguoi-dung/xoa/<int:id>', methods=['GET', 'POST'])
def admin_xoa_nguoi_dung(id):
    if session.get('role') != 'admin':
        flash("Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # Lấy thông tin người dùng cần xóa
    cur.execute("SELECT * FROM nguoi_dung WHERE id = %s", (id,))
    user = cur.fetchone()
    if not user:
        flash("Không tìm thấy người dùng!", "warning")
        cur.close()
        return redirect(url_for('admin_nguoi_dung'))

    # Nếu là POST → xử lý hành động admin chọn
    if request.method == 'POST':
        action = request.form.get('action')

        # === TRƯỜNG HỢP 1: XÓA PHỤ HUYNH VÀ TRẺ ===
        if action == 'delete_all' and user['vai_tro'] == 'phuhuynh':
            cur.execute("SELECT id, id_lop FROM tre_em WHERE id_phu_huynh = %s", (id,))
            tre_list = cur.fetchall()

            for tre in tre_list:
                cur.execute("DELETE FROM tre_em WHERE id = %s", (tre['id'],))
                if tre['id_lop']:
                    cur.execute("""
                        UPDATE lop_hoc
                        SET si_so = CASE WHEN si_so > 0 THEN si_so - 1 ELSE 0 END
                        WHERE id = %s
                    """, (tre['id_lop'],))
            mysql.connection.commit()

            cur.execute("DELETE FROM nguoi_dung WHERE id = %s", (id,))
            mysql.connection.commit()
            cur.close()

            flash("🗑️ Đã xóa phụ huynh và toàn bộ trẻ liên quan!", "info")
            return redirect(url_for('admin_nguoi_dung'))

        # === TRƯỜNG HỢP 2: THAY THẾ PHỤ HUYNH MỚI ===
        elif action == 'replace_parent' and user['vai_tro'] == 'phuhuynh':
            username = request.form['username']
            password = hashlib.sha256(request.form['password'].encode()).hexdigest()
            ho_ten = request.form['ho_ten']

            cur.execute("""
                INSERT INTO nguoi_dung (ten_dang_nhap, mat_khau, ho_ten, vai_tro)
                VALUES (%s, %s, %s, 'phuhuynh')
            """, (username, password, ho_ten))
            id_moi = cur.lastrowid

            cur.execute("UPDATE tre_em SET id_phu_huynh = %s WHERE id_phu_huynh = %s", (id_moi, id))
            mysql.connection.commit()

            cur.execute("DELETE FROM nguoi_dung WHERE id = %s", (id,))
            mysql.connection.commit()

            cur.close()
            flash("✅ Đã thay thế phụ huynh mới thành công!", "success")
            return redirect(url_for('admin_nguoi_dung'))

        # === TRƯỜNG HỢP 3: GIÁO VIÊN BỊ XÓA ===
        elif action == 'replace_teacher' and user['vai_tro'] == 'giaovien':
            id_gv_moi = request.form.get('id_gv_moi')

            if not id_gv_moi:
                flash("⚠️ Bạn phải chọn giáo viên thay thế!", "warning")
                return redirect(url_for('admin_xoa_nguoi_dung', id=id))

            # Cập nhật lớp học có giáo viên cũ → sang giáo viên mới
            cur.execute("""
                UPDATE lop_hoc
                SET id_gv = %s
                WHERE id_gv = %s
            """, (id_gv_moi, id))

            # Xóa tài khoản giáo viên cũ
            cur.execute("DELETE FROM nguoi_dung WHERE id = %s", (id,))
            mysql.connection.commit()

            cur.close()
            flash("👩‍🏫 Đã thay thế giáo viên mới cho các lớp liên quan!", "success")
            return redirect(url_for('admin_nguoi_dung'))

        # === TRƯỜNG HỢP 4: XÓA GIÁO VIÊN KHÔNG LIÊN KẾT VỚI LỚP ===
        elif action == 'delete_teacher' and user['vai_tro'] == 'giaovien':
            cur.execute("DELETE FROM nguoi_dung WHERE id = %s", (id,))
            mysql.connection.commit()
            cur.close()

            flash("🗑️ Đã xóa giáo viên khỏi hệ thống!", "info")
            return redirect(url_for('admin_nguoi_dung'))

    # Nếu là GET → hiển thị giao diện chọn hành động
    ds_gv = []
    if user['vai_tro'] == 'giaovien':
        cur.execute("SELECT id, ho_ten FROM nguoi_dung WHERE vai_tro = 'giaovien' AND id != %s", (id,))
        ds_gv = cur.fetchall()

    cur.close()
    return render_template('admin/admin_xoa_nguoi_dung.html', user=user, ds_gv=ds_gv)


# -----------------------------
# QUẢN LÝ HỌC PHÍ
# -----------------------------

@app.route('/admin/hoc-phi', methods=['GET', 'POST'])
def admin_hoc_phi():
    if session.get('role') != 'admin':
        flash("Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    thang_hien_tai = date.today().month
    nam_hien_tai = date.today().year

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # 🔹 Lấy danh sách lớp để hiển thị trong dropdown tìm kiếm
    cur.execute("SELECT id, ten_lop FROM lop_hoc ORDER BY ten_lop ASC")
    ds_lop = cur.fetchall()

    # 🔹 Mặc định giá trị tìm kiếm rỗng
    tu_khoa = ""
    id_lop = ""
    sdt = ""

    # 🔸 Nếu người dùng gửi form tìm kiếm
    if request.method == 'POST':
        tu_khoa = request.form.get('tu_khoa', '').strip()
        id_lop = request.form.get('id_lop', '').strip()
        sdt = request.form.get('sdt', '').strip()

        query = """
            SELECT hp.id, te.ho_ten AS ten_tre, lh.ten_lop,
                   hp.thang, hp.nam, hp.so_tien, hp.trang_thai, hp.ngay_dong,
                   te.sdt_lien_he
            FROM hoc_phi hp
            JOIN tre_em te ON hp.id_tre = te.id
            LEFT JOIN lop_hoc lh ON te.id_lop = lh.id
            WHERE hp.thang = %s AND hp.nam = %s
        """
        params = [thang_hien_tai, nam_hien_tai]

        # 🔸 Lọc theo tên trẻ
        if tu_khoa:
            query += " AND te.ho_ten LIKE %s"
            params.append(f"%{tu_khoa}%")

        # 🔸 Lọc theo lớp học
        if id_lop:
            query += " AND te.id_lop = %s"
            params.append(id_lop)

        # 🔸 Lọc theo số điện thoại liên hệ
        if sdt:
            query += " AND te.sdt_lien_he LIKE %s"
            params.append(f"%{sdt}%")

        query += " ORDER BY lh.ten_lop, te.ho_ten"
        cur.execute(query, tuple(params))

    else:
        # 🔹 Mặc định hiển thị theo tháng & năm hiện tại
        cur.execute("""
            SELECT hp.id, te.ho_ten AS ten_tre, lh.ten_lop,
                   hp.thang, hp.nam, hp.so_tien, hp.trang_thai, hp.ngay_dong,
                   te.sdt_lien_he
            FROM hoc_phi hp
            JOIN tre_em te ON hp.id_tre = te.id
            LEFT JOIN lop_hoc lh ON te.id_lop = lh.id
            WHERE hp.thang = %s AND hp.nam = %s
            ORDER BY lh.ten_lop, te.ho_ten
        """, (thang_hien_tai, nam_hien_tai))

    hocphi_list = cur.fetchall()
    cur.close()

    return render_template(
        'admin/quanly_hocphi.html',
        hocphi_list=hocphi_list,
        thang=thang_hien_tai,
        nam=nam_hien_tai,
        ds_lop=ds_lop,
        tu_khoa=tu_khoa,
        id_lop=id_lop,
        sdt=sdt,
        user=session['user']
    )


# --- Cập nhật trạng thái học phí ---
@app.route('/admin/hoc-phi/cap-nhat/<int:id>', methods=['POST'])
def admin_cap_nhat_hoc_phi(id):
    if session.get('role') != 'admin':
        flash("Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cur.execute("SELECT trang_thai FROM hoc_phi WHERE id = %s", (id,))
    record = cur.fetchone()

    if not record:
        flash("Không tìm thấy bản ghi học phí!", "danger")
        return redirect(url_for('admin_hoc_phi'))

    # Đảo trạng thái học phí
    trang_thai_moi = 'da_dong' if record['trang_thai'] == 'chua_dong' else 'chua_dong'
    ngay_dong = date.today() if trang_thai_moi == 'da_dong' else None

    cur.execute("""
        UPDATE hoc_phi
        SET trang_thai = %s, ngay_dong = %s
        WHERE id = %s
    """, (trang_thai_moi, ngay_dong, id))
    mysql.connection.commit()

    # Nếu học phí vừa được đánh dấu ĐÃ ĐÓNG → sinh file PDF biên lai
    if trang_thai_moi == 'da_dong':
        cur.execute("""
            SELECT te.ho_ten AS ten_tre,
                   te.ngay_sinh,
                   te.gioi_tinh,
                   te.dia_chi AS dia_chi_tre,
                   te.sdt_lien_he,
                   nd.ho_ten AS ten_phu_huynh,
                   lh.ten_lop,
                   lh.giao_vien_chu_nhiem,
                   hp.so_tien,
                   hp.thang,
                   hp.nam,
                   hp.ngay_dong
            FROM hoc_phi hp
            JOIN tre_em te ON hp.id_tre = te.id
            LEFT JOIN nguoi_dung nd ON te.id_phu_huynh = nd.id
            LEFT JOIN lop_hoc lh ON te.id_lop = lh.id
            WHERE hp.id = %s
        """, (id,))
        info = cur.fetchone()

        # Tạo thư mục chứa file PDF nếu chưa tồn tại
        os.makedirs("static/hoadon", exist_ok=True)

        # Đường dẫn file PDF
        file_path = f"static/hoadon/hocphi_{info['ten_tre'].replace(' ', '_')}_{info['thang']}_{info['nam']}.pdf"

        # === Tạo file PDF có dấu tiếng Việt ===
        c = canvas.Canvas(file_path, pagesize=A4)
        c.setFont("DejaVu", 16)
        c.drawCentredString(300, 800, "PHIẾU THU HỌC PHÍ")

        c.setFont("DejaVu", 12)
        y = 760
        c.drawString(50, y, f"Họ tên trẻ: {info['ten_tre']}")
        c.drawString(320, y, f"Lớp: {info['ten_lop'] or 'Chưa có'}")

        y -= 25
        c.drawString(50, y, f"Ngày sinh: {info['ngay_sinh']}")
        c.drawString(320, y, f"Giới tính: {info['gioi_tinh']}")

        y -= 25
        c.drawString(50, y, f"Tên phụ huynh: {info['ten_phu_huynh'] or '---'}")
        y -= 25
        c.drawString(50, y, f"SĐT liên hệ: {info['sdt_lien_he'] or '---'}")
        y -= 25
        c.drawString(50, y, f"Địa chỉ: {info['dia_chi_tre'] or '---'}")

        y -= 40
        c.drawString(50, y, f"Số tiền đóng: {info['so_tien']:,} VNĐ")
        y -= 25
        c.drawString(50, y, f"Tháng: {info['thang']} / Năm: {info['nam']}")
        y -= 25
        c.drawString(50, y, f"Ngày đóng: {info['ngay_dong']}")

        y -= 60
        c.drawString(50, y, "Người thu: ...................................................")
        y -= 25
        c.drawString(50, y, "Người nộp: ...................................................")

        c.save()

        flash(f"✅ Học phí đã được đánh dấu ĐÃ ĐÓNG. Biên lai lưu tại: {file_path}", "success")
    else:
        flash("❌ Học phí đã được chuyển sang trạng thái CHƯA ĐÓNG.", "warning")

    cur.close()
    return redirect(url_for('admin_hoc_phi'))


# --- Hàm tự động tạo học phí tháng mới ---
def tao_hoc_phi_thang_moi():
    """Tự động tạo học phí cho tất cả trẻ nếu chưa có trong tháng hiện tại"""
    with app.app_context():
        cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        now = datetime.now()
        thang = now.month
        nam = now.year

        # Lấy học phí mặc định từ bảng quy_dinh
        cur.execute("SELECT gia_tri FROM quy_dinh WHERE ten_quy_dinh = 'hoc_phi_mac_dinh'")
        qd = cur.fetchone()
        so_tien_mac_dinh = qd['gia_tri'] if qd else 0

        # Lấy danh sách tất cả trẻ
        cur.execute("SELECT id, ho_ten FROM tre_em")
        ds_tre = cur.fetchall()

        so_them = 0
        for tre in ds_tre:
            id_tre = tre['id']

            # Kiểm tra xem trẻ này đã có học phí tháng đó chưa
            cur.execute("""
                SELECT id FROM hoc_phi
                WHERE id_tre = %s AND thang = %s AND nam = %s
            """, (id_tre, thang, nam))
            ton_tai = cur.fetchone()

            if not ton_tai:  # nếu chưa có thì mới thêm
                cur.execute("""
                    INSERT INTO hoc_phi (id_tre, thang, nam, so_tien, trang_thai)
                    VALUES (%s, %s, %s, %s, 'chua_dong')
                """, (id_tre, thang, nam, so_tien_mac_dinh))
                so_them += 1

        mysql.connection.commit()
        cur.close()

        print(f"✅ Đã tạo học phí tháng {thang}/{nam} cho {so_them} trẻ chưa có học phí.")


# -----------------------------
# QUẢN LÝ QUY ĐỊNH
# -----------------------------



@app.route('/admin/quy-dinh')
def admin_quy_dinh():
    # 🔒 Kiểm tra quyền admin
    if session.get('role') != 'admin':
        flash("🚫 Bạn không có quyền truy cập trang này!", "danger")
        return redirect(url_for('index'))

    try:
        cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        cur.execute("SELECT * FROM quy_dinh ORDER BY id ASC")
        rules = cur.fetchall()
        cur.close()
        return render_template('admin/admin_quy_dinh.html', rules=rules)

    except Exception as e:
        flash(f"⚠️ Lỗi khi tải danh sách quy định: {str(e)}", "danger")
        return redirect(url_for('index'))


@app.route('/admin/quy-dinh/cap-nhat', methods=['POST'])
def cap_nhat_tat_ca_quy_dinh():
    # 🔒 Chỉ admin mới được cập nhật
    if session.get('role') != 'admin':
        flash("🚫 Bạn không có quyền cập nhật quy định!", "danger")
        return redirect(url_for('index'))

    try:
        cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        cur.execute("SELECT id, ten_quy_dinh FROM quy_dinh")
        all_rules = cur.fetchall()

        count_updated = 0  # đếm số dòng cập nhật

        for rule in all_rules:
            field_name = f"gia_tri_{rule['id']}"
            if field_name in request.form:
                try:
                    gia_tri_moi = float(request.form[field_name])
                except ValueError:
                    flash(f"⚠️ Giá trị nhập cho '{rule['ten_quy_dinh']}' không hợp lệ!", "warning")
                    continue

                cur.execute("""
                    UPDATE quy_dinh 
                    SET gia_tri=%s, ngay_cap_nhat=NOW()
                    WHERE id=%s
                """, (gia_tri_moi, rule['id']))
                count_updated += 1

        mysql.connection.commit()
        cur.close()

        if count_updated > 0:
            flash(f"✅ Cập nhật thành công {count_updated} quy định!", "success")
        else:
            flash("⚠️ Không có quy định nào được thay đổi!", "info")

    except Exception as e:
        flash(f"❌ Lỗi khi cập nhật quy định: {str(e)}", "danger")

    return redirect(url_for('admin_quy_dinh'))


# -----------------------------
# BÁO CÁO THỐNG KÊ
# -----------------------------
@app.route('/admin/bao_cao')
def admin_bao_cao():
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # === Thống kê cơ bản ===
    cursor.execute("SELECT COUNT(*) AS tong_tre FROM tre_em")
    tong_tre = cursor.fetchone()['tong_tre']

    cursor.execute("SELECT COUNT(*) AS tong_gv FROM nguoi_dung WHERE vai_tro = 'giaovien'")
    tong_gv = cursor.fetchone()['tong_gv']

    cursor.execute("SELECT COUNT(*) AS tong_lop FROM lop_hoc")
    tong_lop = cursor.fetchone()['tong_lop']

    # === Sĩ số từng lớp ===
    cursor.execute("""
        SELECT lop_hoc.ten_lop, COUNT(tre_em.id) AS si_so
        FROM lop_hoc
        LEFT JOIN tre_em ON tre_em.id_lop = lop_hoc.id
        GROUP BY lop_hoc.id
    """)
    si_so_lop = cursor.fetchall()

    # === Tổng thu và chưa thu học phí theo tháng ===
    cursor.execute("""
        SELECT 
            CONCAT(thang, '/', nam) AS thang_nam,
            SUM(CASE WHEN trang_thai = 'da_dong' THEN so_tien ELSE 0 END) AS tong_thu,
            SUM(CASE WHEN trang_thai = 'chua_dong' THEN so_tien ELSE 0 END) AS tong_chua_thu
        FROM hoc_phi
        GROUP BY nam, thang
        ORDER BY nam DESC, thang DESC
        LIMIT 6
    """)
    tong_thu_thang = cursor.fetchall()

    # === Tỷ lệ Nam / Nữ ===
    cursor.execute("""
        SELECT gioi_tinh, COUNT(*) AS so_luong
        FROM tre_em
        GROUP BY gioi_tinh
    """)
    ty_le_gioi_tinh = cursor.fetchall()

    cursor.close()

    return render_template(
        'admin/admin_bao_cao.html',
        tong_tre=tong_tre,
        tong_gv=tong_gv,
        tong_lop=tong_lop,
        si_so_lop=si_so_lop,
        tong_thu_thang=tong_thu_thang,
        ty_le_gioi_tinh=ty_le_gioi_tinh
    )




# -----------------------------
# TRANG GIÁO VIÊN
# -----------------------------
@app.route('/giaovien')
def giaovien_home():
    # 🔒 Kiểm tra quyền giáo viên
    if session.get('role') != 'giaovien':
        flash("🚫 Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    user = session['user']
    id_gv = user['id']

    # 🔹 Lấy danh sách lớp do giáo viên phụ trách
    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cur.execute("""
        SELECT id, ten_lop, si_so
        FROM lop_hoc
        WHERE id_gv = %s
    """, (id_gv,))
    ds_lop = cur.fetchall()
    cur.close()

    return render_template('giaovien/giaovien_home.html', user=user, ds_lop=ds_lop)


@app.route('/giaovien/lop/<int:id>')
def giaovien_xem_lop(id):
    if session.get('role') != 'giaovien':
        flash("🚫 Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    user = session['user']
    id_gv = user['id']

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # 🔹 Lấy thông tin lớp
    cur.execute("SELECT * FROM lop_hoc WHERE id=%s AND id_gv=%s", (id, id_gv))
    lop = cur.fetchone()
    if not lop:
        flash("Không tìm thấy lớp hoặc bạn không phải giáo viên chủ nhiệm lớp này!", "danger")
        cur.close()
        return redirect(url_for('giaovien_home'))

    # 🔹 Lấy danh sách trẻ kèm tên phụ huynh
    cur.execute("""
        SELECT te.id, te.ho_ten, te.ngay_sinh, te.gioi_tinh, te.sdt_lien_he,
               ph.ho_ten AS ten_phu_huynh
        FROM tre_em te
        LEFT JOIN nguoi_dung ph ON te.id_phu_huynh = ph.id
        WHERE te.id_lop = %s
        ORDER BY te.ho_ten
    """, (id,))
    tre_em = cur.fetchall()
    cur.close()

    return render_template('giaovien/xem_lop.html', lop=lop, tre_em=tre_em, user=user)


# -----------------------------
# HÀM GỬI EMAIL CẢNH BÁO
# -----------------------------
def gui_email_canh_bao(nguoi_nhan, ten_tre, nhiet_do):
    email_gui = "truongmaugiaoviet@gmail.com"
    mat_khau_app = "lgohyfqncgculxqs"  # app password 16 ký tự, KHÔNG khoảng trắng

    subject = f"Cảnh báo sức khỏe: {ten_tre} có dấu hiệu sốt"
    body = f"""Xin chào,

Trẻ {ten_tre} vừa được ghi nhận nhiệt độ {nhiet_do}°C.
Vui lòng chú ý theo dõi sức khỏe trẻ.

Trường mẫu giáo Hòa Bình"""

    msg = MIMEMultipart()
    msg['From'] = email_gui
    msg['To'] = nguoi_nhan
    msg['Subject'] = subject
    msg.attach(MIMEText(body, 'plain'))

    try:
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(email_gui, mat_khau_app)
        server.send_message(msg)
        server.quit()
        print(f"✅ Email gửi thành công tới {nguoi_nhan}")
    except Exception as e:
        print(f"❌ Lỗi gửi email tới {nguoi_nhan}: {str(e)}")
        raise


# -----------------------------
# GHI NHẬN SỨC KHỎE
# -----------------------------
@app.route('/giaovien/ghi-nhan-suckhoe/<int:id_lop>', methods=['GET', 'POST'])
def giaovien_ghi_nhan_suckhoe(id_lop):
    if session.get('role') != 'giaovien':
        flash("Bạn không có quyền truy cập!", "danger")
        return redirect(url_for('index'))

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # Lấy thông tin lớp
    cur.execute("SELECT id, ten_lop FROM lop_hoc WHERE id=%s", (id_lop,))
    lop = cur.fetchone()
    if not lop:
        flash("Không tìm thấy lớp!", "danger")
        cur.close()
        return redirect(url_for('giaovien_home'))

    # Lấy danh sách trẻ và thông tin phụ huynh
    cur.execute("""
        SELECT t.id, t.ho_ten, n.email AS email_phu_huynh
        FROM tre_em t
        LEFT JOIN nguoi_dung n ON t.id_phu_huynh = n.id
        WHERE t.id_lop=%s
        ORDER BY t.ho_ten
    """, (id_lop,))
    tre_em = cur.fetchall()

    # Lấy thông tin sức khỏe cũ (mới nhất) cho từng trẻ
    suc_khoe_dict = {}
    for tre in tre_em:
        cur.execute("""
            SELECT * FROM suc_khoe
            WHERE id_tre=%s
            ORDER BY ngay_kiem_tra DESC
            LIMIT 1
        """, (tre['id'],))
        record = cur.fetchone()
        if record:
            suc_khoe_dict[tre['id']] = record
        else:
            suc_khoe_dict[tre['id']] = {
                'nhiet_do': '',
                'can_nang': '',
                'nhan_xet': '',
                'ngay_kiem_tra': str(date.today())
            }

    if request.method == 'POST':
        for tre in tre_em:
            id_tre = tre['id']
            nhiet_do = request.form.get(f'nhiet_do_{id_tre}')
            can_nang = request.form.get(f'can_nang_{id_tre}')
            nhan_xet = request.form.get(f'nhan_xet_{id_tre}')
            ngay_kiem_tra = suc_khoe_dict[id_tre]['ngay_kiem_tra']

            if nhiet_do or can_nang or nhan_xet:
                # Kiểm tra bản ghi cùng ngày
                cur.execute("""
                    SELECT * FROM suc_khoe
                    WHERE id_tre=%s AND ngay_kiem_tra=%s
                """, (id_tre, ngay_kiem_tra))
                old_record = cur.fetchone()

                if old_record:
                    cur.execute("""
                        UPDATE suc_khoe
                        SET nhiet_do=%s, can_nang=%s, nhan_xet=%s
                        WHERE id=%s
                    """, (nhiet_do, can_nang, nhan_xet, old_record['id']))
                else:
                    cur.execute("""
                        INSERT INTO suc_khoe (id_tre, ngay_kiem_tra, nhiet_do, can_nang, nhan_xet)
                        VALUES (%s, %s, %s, %s, %s)
                    """, (id_tre, ngay_kiem_tra, nhiet_do, can_nang, nhan_xet))

                # Gửi email cảnh báo nếu sốt > 37.5°C
                if nhiet_do and tre['email_phu_huynh']:
                    try:
                        if float(nhiet_do) > 37.5:
                            gui_email_canh_bao(tre['email_phu_huynh'], tre['ho_ten'], nhiet_do)
                            flash(f"⚠️ Trẻ {tre['ho_ten']} sốt ({nhiet_do}°C). Email đã gửi cho phụ huynh!", "warning")
                    except Exception as e:
                        flash(f"⚠️ Lỗi gửi email cho {tre['ho_ten']}: {str(e)}", "danger")

        mysql.connection.commit()
        cur.close()
        flash("✅ Ghi nhận sức khỏe thành công!", "success")
        return redirect(url_for('giaovien_home'))

    cur.close()
    return render_template(
        'giaovien/ghi_nhan_suckhoe.html',
        lop=lop,
        tre_em=tre_em,
        suc_khoe_dict=suc_khoe_dict,
        user=session['user'],
        today=date.today()
    )


# -----------------------------
# TRANG PHỤ HUYNH
# -----------------------------
@app.route('/phuhuynh', methods=['GET'])
def phuhuynh_dashboard():
    # Kiểm tra quyền truy cập
    role = session.get('role')
    user_id = session.get('user_id') or session.get('id')

    if not role or role != 'phuhuynh':
        flash("🚫 Bạn không có quyền truy cập trang phụ huynh.", "danger")
        return redirect(url_for('login'))

    if not user_id:
        flash("Phiên đăng nhập không hợp lệ. Vui lòng đăng nhập lại.", "warning")
        return redirect(url_for('logout'))

    id_phu_huynh = user_id
    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # 🧒 Danh sách con
    cur.execute("""
        SELECT t.id, t.ho_ten, l.ten_lop, g.ho_ten AS giao_vien
        FROM tre_em t
        JOIN lop_hoc l ON t.id_lop = l.id
        JOIN nguoi_dung g ON l.id_gv = g.id
        WHERE t.id_phu_huynh = %s
    """, (id_phu_huynh,))
    ds_tre = cur.fetchall()

    # 💰 Học phí tháng hiện tại
    thang = datetime.now().month
    nam = datetime.now().year
    cur.execute("""
        SELECT COUNT(*) AS tong,
               SUM(CASE WHEN trang_thai='Đã đóng' THEN 1 ELSE 0 END) AS da_dong
        FROM hoc_phi h
        JOIN tre_em t ON h.id_tre = t.id
        WHERE t.id_phu_huynh = %s AND h.thang=%s AND h.nam=%s
    """, (id_phu_huynh, thang, nam))
    hp_tong = cur.fetchone() or {'tong': 0, 'da_dong': 0}

    # 📈 Dữ liệu sức khỏe
    ds_suc_khoe = []
    for tre in ds_tre:
        cur.execute("""
            SELECT nhiet_do, can_nang, nhan_xet, ngay_kiem_tra
            FROM suc_khoe
            WHERE id_tre = %s
            ORDER BY ngay_kiem_tra DESC LIMIT 1
        """, (tre['id'],))
        sk = cur.fetchone()
        ds_suc_khoe.append({
            'id_tre': tre['id'],
            'ho_ten': tre['ho_ten'],
            'nhiet_do': sk['nhiet_do'] if sk else None,
            'can_nang': sk['can_nang'] if sk else None,
            'nhan_xet': sk['nhan_xet'] if sk else "Chưa có dữ liệu",
            'ngay': sk['ngay_kiem_tra'] if sk else "-"
        })

    cur.close()

    return render_template('phuhuynh/dashboard.html',
                           ds_tre=ds_tre,
                           ds_suc_khoe=ds_suc_khoe,
                           hp_tong=hp_tong,
                           thang=thang,
                           nam=nam,
                           user=session.get('user'))


@app.route('/phuhuynh/hoc-phi/<int:id_tre>')
def phuhuynh_hoc_phi(id_tre):
    if 'user' not in session or session['role'] != 'phuhuynh':
        flash("Vui lòng đăng nhập bằng tài khoản phụ huynh!", "warning")
        return redirect(url_for('login'))

    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # 🔹 Lấy thông tin trẻ
    cur.execute("SELECT * FROM tre_em WHERE id = %s", (id_tre,))
    tre = cur.fetchone()

    # 🔹 Lấy thông tin học phí từ bảng quy_dinh (ví dụ: học phí theo tháng)
    cur.execute("""
        SELECT * FROM quy_dinh 
        WHERE ten_quy_dinh LIKE '%Học phí%'
    """)
    quy_dinh = cur.fetchall()

    # 🔹 Tính tổng học phí
    tong_tien = sum(float(q['gia_tri']) for q in quy_dinh)

    # 🔹 Sinh URL QR VNPAY (demo)
    # (trong thực tế cần dùng API thật của VNPAY, ở đây chỉ tạo mã QR hiển thị)
    import urllib.parse
    qr_data = f"https://sandbox.vnpayment.vn/paymentv2/vpcpay.html?vnp_Amount={int(tong_tien*100)}&vnp_OrderInfo=Thanh+toan+hoc+phi+cho+{urllib.parse.quote(tre['ho_ten'])}"
    qr_image = f"https://api.qrserver.com/v1/create-qr-code/?size=200x200&data={urllib.parse.quote(qr_data)}"

    cur.close()

    return render_template('phuhuynh/hoc_phi.html',
                           tre=tre,
                           quy_dinh=quy_dinh,
                           tong_tien=tong_tien,
                           qr_image=qr_image)





# -----------------------------
# HỆ THỐNG NHẮN TIN MESSENGER
# -----------------------------
@app.route('/tin-nhan')
def tin_nhan_home():
    if 'user' not in session:
        flash("Vui lòng đăng nhập!", "danger")
        return redirect(url_for('index'))

    id_user = session['user']['id']
    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # 🔹 Lấy danh sách người dùng khác (có thể chat)
    cur.execute("SELECT id, ho_ten, vai_tro FROM nguoi_dung WHERE id != %s", (id_user,))
    ds_nguoi = cur.fetchall()
    cur.close()

    return render_template('tin_nhan/messenger.jinja2', ds_nguoi=ds_nguoi, user=session['user'])


@app.route('/tin-nhan/<int:id_nguoi_nhan>')
def lay_tin_nhan(id_nguoi_nhan):
    if 'user' not in session:
        return jsonify({'error': 'Chưa đăng nhập'}), 403

    id_user = session['user']['id']
    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # 🔹 Lấy tất cả tin nhắn giữa 2 người
    cur.execute("""
        SELECT tn.*, ng_gui.ho_ten AS ten_gui
        FROM tin_nhan tn
        LEFT JOIN nguoi_dung ng_gui ON tn.id_nguoi_gui = ng_gui.id
        WHERE (tn.id_nguoi_gui=%s AND tn.id_nguoi_nhan=%s)
           OR (tn.id_nguoi_gui=%s AND tn.id_nguoi_nhan=%s)
        ORDER BY tn.thoi_gian ASC
    """, (id_user, id_nguoi_nhan, id_nguoi_nhan, id_user))
    tin_nhan = cur.fetchall()
    cur.close()

    return jsonify(tin_nhan)


@app.route('/tin-nhan/gui', methods=['POST'])
def api_gui_tin_nhan():
    if 'user' not in session:
        return jsonify({'error': 'Chưa đăng nhập'}), 403

    data = request.get_json()
    id_gui = session['user']['id']
    id_nhan = data.get('id_nhan')
    noi_dung = data.get('noi_dung', '').strip()

    if not id_nhan or not noi_dung:
        return jsonify({'error': 'Thiếu dữ liệu'}), 400

    cur = mysql.connection.cursor()
    cur.execute("""
        INSERT INTO tin_nhan (id_nguoi_gui, id_nguoi_nhan, noi_dung)
        VALUES (%s, %s, %s)
    """, (id_gui, id_nhan, noi_dung))
    mysql.connection.commit()
    cur.close()

    return jsonify({'success': True})

# -----------------------------
# CHẠY VNPAY
# -----------------------------

from flask import Flask, request, redirect, render_template, session, flash
from datetime import datetime
import random
from vnpay import Vnpay
import config_vnpay

app = Flask(__name__)
app.secret_key = 'supersecretkey'

# ------------------ Route tạo thanh toán ------------------
@app.route('/create_payment', methods=['POST'])
def create_payment():
    amount = request.form.get('amount')
    student_name = request.form.get('student_name')

    vnp = Vnpay()
    vnp.add_param('vnp_Version', '2.1.0')
    vnp.add_param('vnp_Command', 'pay')
    vnp.add_param('vnp_TmnCode', config_vnpay.VNPAY_TMN_CODE)
    vnp.add_param('vnp_Amount', int(amount) * 100)  # VNPAY yêu cầu *100
    vnp.add_param('vnp_CurrCode', 'VND')
    vnp.add_param('vnp_TxnRef', datetime.now().strftime('%Y%m%d%H%M%S') + str(random.randint(1000, 9999)))
    vnp.add_param('vnp_OrderInfo', f'Thanh toan hoc phi cho {student_name}')
    vnp.add_param('vnp_OrderType', 'billpayment')
    vnp.add_param('vnp_Locale', 'vn')
    vnp.add_param('vnp_ReturnUrl', config_vnpay.VNPAY_RETURN_URL)
    vnp.add_param('vnp_IpAddr', request.remote_addr)
    vnp.add_param('vnp_CreateDate', datetime.now().strftime('%Y%m%d%H%M%S'))

    payment_url = vnp.get_payment_url(config_vnpay.VNPAY_URL, config_vnpay.VNPAY_HASH_SECRET)
    return redirect(payment_url)

# ------------------ Route nhận phản hồi từ VNPAY ------------------
@app.route('/vnpay_return')
def vnpay_return():
    vnp = Vnpay()
    vnp.inputData = request.args.to_dict()

    if vnp.validate_return(config_vnpay.VNPAY_HASH_SECRET):
        if vnp.inputData.get('vnp_ResponseCode') == '00':
            flash("Thanh toán thành công!", "success")
            # ⚙️ TODO: cập nhật MySQL là “đã thanh toán” ở đây
        else:
            flash("Thanh toán thất bại hoặc bị hủy!", "danger")
    else:
        flash("Sai chữ ký xác thực!", "danger")

    return render_template('vnpay_result.html', data=vnp.inputData)

# -----------------------------
# CHẠY ỨNG DỤNG
# -----------------------------
if __name__ == '__main__':
    app.run(debug=True)
