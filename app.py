"""校园二手交易管理系统 —— Flask 应用入口。"""

import os
import time
from decimal import Decimal, InvalidOperation
from functools import wraps
from uuid import uuid4

import pymysql
from flask import Flask, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from db import get_connection


app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "campus-market-classroom-demo-secret"
)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

UPLOAD_SUBDIR = "uploads"
UPLOAD_FOLDER = os.path.join(app.static_folder, UPLOAD_SUBDIR)
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
COMMENT_UPLOAD_SUBDIR = "uploads/comments"
COMMENT_UPLOAD_FOLDER = os.path.join(app.static_folder, COMMENT_UPLOAD_SUBDIR)
os.makedirs(COMMENT_UPLOAD_FOLDER, exist_ok=True)
app.config["COMMENT_UPLOAD_FOLDER"] = COMMENT_UPLOAD_FOLDER

ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
MAX_IMAGE_SIZE = 5 * 1024 * 1024
DEFAULT_PAY_QR_PATH = "static/pay_qr.png"
PAY_QR_SETTING_KEY = "pay_qr_path"
QR_UPLOAD_BASENAME = "pay_qr_admin"
COMMENT_MAX_LENGTH = 1000
MESSAGE_MAX_LENGTH = 2000

DEFAULT_QUANTITY = 1
STATUS_OPTIONS = ("在售", "已预订", "已售出")
ORDER_STATUS_PENDING_PAYMENT = "待付款"
ORDER_STATUS_EXPIRED = "已失效"
ORDER_STATUS_AWAITING_SELLER = "待卖家确认"
ORDER_STATUS_SUCCESS = "交易成功"
ORDER_STATUS_REJECTED = "已拒绝"
ORDER_EXPIRE_MINUTES = 20
APPLICATION_STATUS_PENDING = "待审批"
APPLICATION_STATUS_APPROVED = "已通过"
APPLICATION_STATUS_REJECTED = "已拒绝"
NOTIFICATION_COMMENT_TITLE = "你关注的商品有新评论"
ANNOUNCEMENT_TITLE_MAX_LENGTH = 100
ANNOUNCEMENT_CONTENT_MAX_LENGTH = 10000
USERNAME_MAX_LENGTH = 50
STUDENT_ID_MAX_LENGTH = 30
CONTACT_MAX_LENGTH = 50
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 128

# %% 是写给 PyMySQL 参数化格式化用的：最终传给 MySQL 的 SQL 中是字面量 %。
ITEM_LIST_SQL = """
    SELECT
        i.id,
        i.title,
        i.category_id,
        i.seller_id,
        i.price,
        i.stock,
        i.item_condition,
        i.status,
        i.created_at,
        i.image_path,
        (SELECT COUNT(*) FROM favorites AS f WHERE f.item_id = i.id) AS favorite_count,
        EXISTS(
            SELECT 1 FROM favorites AS f
            WHERE f.item_id = i.id AND f.user_id = %s
        ) AS is_favorited,
        c.name AS category_name,
        u.username AS seller_name
    FROM items AS i
    JOIN categories AS c ON c.id = i.category_id
    JOIN users AS u ON u.id = i.seller_id
    WHERE (%s = '' OR i.title LIKE CONCAT('%%', %s, '%%'))
      AND (%s IS NULL OR i.category_id = %s)
    ORDER BY i.created_at DESC, i.id DESC
"""

ORDER_LIST_SQL = """
    SELECT
        o.id,
        o.item_id,
        o.buyer_id,
        o.quantity,
        o.total_price,
        o.order_status,
        o.order_time,
        o.expires_at,
        o.seller_confirmed,
        i.title AS item_title,
        i.image_path AS item_image_path,
        i.seller_id,
        i.status AS item_status,
        i.stock AS item_stock,
        u.username AS buyer_name,
        s.username AS seller_name
    FROM orders AS o
    JOIN items AS i ON i.id = o.item_id
    JOIN users AS u ON u.id = o.buyer_id
    JOIN users AS s ON s.id = i.seller_id
    WHERE o.buyer_id = %s OR i.seller_id = %s
    ORDER BY o.order_time DESC, o.id DESC
"""

CHECKOUT_ORDER_SQL = """
    SELECT
        o.id,
        o.item_id,
        o.buyer_id,
        o.quantity,
        o.total_price,
        o.order_status,
        o.order_time,
        o.expires_at,
        o.seller_confirmed,
        i.title AS item_title,
        i.image_path AS item_image_path,
        i.seller_id,
        i.status AS item_status,
        i.stock AS item_stock,
        u.username AS buyer_name
    FROM orders AS o
    JOIN items AS i ON i.id = o.item_id
    JOIN users AS u ON u.id = o.buyer_id
    WHERE o.id = %s
"""

ADMIN_ITEMS_SQL = """
    SELECT
        i.id,
        i.title,
        i.category_id,
        i.seller_id,
        i.price,
        i.stock,
        i.item_condition,
        i.status,
        i.created_at,
        i.image_path,
        c.name AS category_name,
        u.username AS seller_name
    FROM items AS i
    JOIN categories AS c ON c.id = i.category_id
    JOIN users AS u ON u.id = i.seller_id
    ORDER BY i.created_at DESC, i.id DESC
"""

ADMIN_USERS_SQL = """
    SELECT
        u.id,
        u.username,
        u.student_id,
        u.contact,
        u.credit_score,
        u.is_admin,
        (
            SELECT COUNT(*) FROM items AS i WHERE i.seller_id = u.id
        ) AS item_count,
        (
            SELECT COUNT(*)
            FROM orders AS o
            JOIN items AS i ON i.id = o.item_id
            WHERE o.buyer_id = u.id OR i.seller_id = u.id
        ) AS order_count,
        (
            SELECT COUNT(*) FROM favorites AS f WHERE f.user_id = u.id
        ) AS favorite_count,
        (
            SELECT COUNT(*) FROM comments AS c WHERE c.user_id = u.id
        ) AS comment_count,
        (
            SELECT COUNT(*)
            FROM messages AS m
            WHERE m.sender_id = u.id OR m.receiver_id = u.id
        ) AS message_count,
        (
            SELECT COUNT(*) FROM notifications AS n WHERE n.user_id = u.id
        ) AS notification_count,
        (
            SELECT COUNT(*) FROM admin_applications AS a WHERE a.user_id = u.id
        ) AS application_count
    FROM users AS u
    ORDER BY u.id
"""

ADMIN_ORDERS_SQL = """
    SELECT
        o.id,
        o.item_id,
        o.buyer_id,
        o.quantity,
        o.total_price,
        o.order_status,
        o.order_time,
        o.expires_at,
        o.seller_confirmed,
        i.title AS item_title,
        i.image_path AS item_image_path,
        b.username AS buyer_name,
        s.username AS seller_name
    FROM orders AS o
    JOIN items AS i ON i.id = o.item_id
    JOIN users AS b ON b.id = o.buyer_id
    JOIN users AS s ON s.id = i.seller_id
    ORDER BY o.order_time DESC, o.id DESC
"""

ITEM_DETAIL_SQL = """
    SELECT
        i.id,
        i.title,
        i.category_id,
        i.seller_id,
        i.price,
        i.stock,
        i.item_condition,
        i.status,
        i.created_at,
        i.image_path,
        c.name AS category_name,
        c.description AS category_description,
        u.username AS seller_name,
        u.student_id AS seller_student_id,
        u.credit_score AS seller_credit_score,
        (SELECT COUNT(*) FROM favorites AS f WHERE f.item_id = i.id) AS favorite_count,
        EXISTS(
            SELECT 1 FROM favorites AS f
            WHERE f.item_id = i.id AND f.user_id = %s
        ) AS is_favorited
    FROM items AS i
    JOIN categories AS c ON c.id = i.category_id
    JOIN users AS u ON u.id = i.seller_id
    WHERE i.id = %s
"""

ITEM_COMMENTS_SQL = """
    SELECT
        c.id,
        c.user_id,
        c.content,
        c.image_path,
        c.created_at,
        u.username,
        u.is_admin
    FROM comments AS c
    JOIN users AS u ON u.id = c.user_id
    WHERE c.item_id = %s
    ORDER BY c.created_at DESC, c.id DESC
"""

FAVORITE_ITEMS_SQL = """
    SELECT
        f.id AS favorite_id,
        f.created_at AS favorited_at,
        i.id,
        i.title,
        i.category_id,
        i.seller_id,
        i.price,
        i.stock,
        i.item_condition,
        i.status,
        i.image_path,
        c.name AS category_name,
        u.username AS seller_name
    FROM favorites AS f
    JOIN items AS i ON i.id = f.item_id
    JOIN categories AS c ON c.id = i.category_id
    JOIN users AS u ON u.id = i.seller_id
    WHERE f.user_id = %s
    ORDER BY f.created_at DESC, f.id DESC
"""

MESSAGES_OVERVIEW_SQL = """
    SELECT
        m.id,
        m.sender_id,
        m.receiver_id,
        m.item_id,
        m.content,
        m.is_read,
        m.created_at,
        su.username AS sender_name,
        ru.username AS receiver_name,
        i.title AS item_title
    FROM messages AS m
    JOIN users AS su ON su.id = m.sender_id
    JOIN users AS ru ON ru.id = m.receiver_id
    LEFT JOIN items AS i ON i.id = m.item_id
    WHERE m.sender_id = %s OR m.receiver_id = %s
    ORDER BY m.created_at DESC, m.id DESC
"""

CHAT_MESSAGES_SQL = """
    SELECT
        m.id,
        m.sender_id,
        m.receiver_id,
        m.item_id,
        m.content,
        m.is_read,
        m.created_at,
        i.title AS item_title,
        i.image_path AS item_image_path
    FROM messages AS m
    LEFT JOIN items AS i ON i.id = m.item_id
    WHERE (m.sender_id = %s AND m.receiver_id = %s)
       OR (m.sender_id = %s AND m.receiver_id = %s)
    ORDER BY m.created_at ASC, m.id ASC
"""

CHAT_ITEM_SQL = """
    SELECT
        i.id,
        i.title,
        i.price,
        i.stock,
        i.status,
        i.image_path,
        i.seller_id,
        u.username AS seller_name
    FROM items AS i
    JOIN users AS u ON u.id = i.seller_id
    WHERE i.id = %s
"""


def _get_categories(cursor):
    """读取发布 / 修改表单需要的分类选项。"""
    cursor.execute("SELECT id, name FROM categories ORDER BY id")
    return cursor.fetchall()


def _username_exists(cursor, username):
    """用户名校验：依赖数据库排序规则进行不区分大小写的查重。"""
    cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
    return cursor.fetchone() is not None


def _validate_category_form(form, cursor, exclude_id=None):
    """校验分类新增 / 编辑表单，返回 (name, description)。"""
    name = (form.get("name") or "").strip()
    if not name:
        raise ValueError("分类名称不能为空。")
    if len(name) > 50:
        raise ValueError("分类名称不能超过 50 个字符。")
    description = (form.get("description") or "").strip() or None
    if description and len(description) > 100:
        raise ValueError("分类描述不能超过 100 个字符。")
    if exclude_id is None:
        cursor.execute("SELECT id FROM categories WHERE name = %s LIMIT 1", (name,))
    else:
        cursor.execute(
            "SELECT id FROM categories WHERE name = %s AND id <> %s LIMIT 1",
            (name, exclude_id),
        )
    if cursor.fetchone() is not None:
        raise ValueError("分类名称已存在，请换一个名称。")
    return name, description


def _validate_announcement_form(form):
    """校验公告表单，返回 (title, content, is_active)。

    is_active 未在表单中出现时返回 None：新增默认发布，编辑则保持原状态。
    """
    title = (form.get("title") or "").strip()
    if not title:
        raise ValueError("公告标题不能为空。")
    if len(title) > ANNOUNCEMENT_TITLE_MAX_LENGTH:
        raise ValueError(f"公告标题不能超过 {ANNOUNCEMENT_TITLE_MAX_LENGTH} 个字符。")
    content = (form.get("content") or "").strip()
    if not content:
        raise ValueError("公告内容不能为空。")
    if len(content) > ANNOUNCEMENT_CONTENT_MAX_LENGTH:
        raise ValueError(f"公告内容不能超过 {ANNOUNCEMENT_CONTENT_MAX_LENGTH} 个字符。")
    raw_active = form.get("is_active")
    if raw_active is None:
        is_active = None
    else:
        is_active = 1 if str(raw_active).strip().lower() in ("1", "on", "true", "yes") else 0
    return title, content, is_active


def _expire_orders(cursor):
    """惰性过期：把超过 20 分钟未支付的待付款订单统一置为已失效。

    在读取订单、收银台、支付提交、钱包、订单列表之前调用；由调用方决定提交或回滚。
    """
    cursor.execute(
        "UPDATE orders SET order_status = %s "
        "WHERE order_status = %s AND expires_at IS NOT NULL AND expires_at < NOW()",
        (ORDER_STATUS_EXPIRED, ORDER_STATUS_PENDING_PAYMENT),
    )


def _validate_registration_form(form):
    """校验注册表单，返回清理后的用户资料和明文密码（仅用于本次哈希）。"""
    username = (form.get("username") or "").strip()
    if not username:
        raise ValueError("请填写用户名。")
    if len(username) > USERNAME_MAX_LENGTH:
        raise ValueError(f"用户名不能超过 {USERNAME_MAX_LENGTH} 个字符。")

    student_id = (form.get("student_id") or "").strip() or None
    if student_id and len(student_id) > STUDENT_ID_MAX_LENGTH:
        raise ValueError(f"学号不能超过 {STUDENT_ID_MAX_LENGTH} 个字符。")

    contact = (form.get("contact") or "").strip() or None
    if contact and len(contact) > CONTACT_MAX_LENGTH:
        raise ValueError(f"联系方式不能超过 {CONTACT_MAX_LENGTH} 个字符。")

    password = form.get("password") or ""
    if not password:
        raise ValueError("请填写密码。")
    if len(password) < PASSWORD_MIN_LENGTH:
        raise ValueError(f"密码至少需要 {PASSWORD_MIN_LENGTH} 个字符。")
    if len(password) > PASSWORD_MAX_LENGTH:
        raise ValueError(f"密码不能超过 {PASSWORD_MAX_LENGTH} 个字符。")

    confirm_password = form.get("confirm_password")
    if confirm_password is not None and confirm_password != password:
        raise ValueError("两次输入的密码不一致，请重新输入。")

    return {
        "username": username,
        "student_id": student_id,
        "contact": contact,
        "password": password,
    }


def _login_required(view):
    """未登录时给出提示并转到登录页，登录成功后继续使用集市。"""

    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.get("user") is None:
            flash("请先登录后再继续操作。", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped_view


def _admin_required(view):
    """仅允许 session.is_admin 为 1 且数据库中仍为管理员的管理员访问。"""

    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.get("user") is None:
            flash("请先登录后再继续操作。", "warning")
            return redirect(url_for("login"))
        if session.get("is_admin") != 1 or not bool(g.user.get("is_admin")):
            flash("无权限访问管理后台。", "error")
            return redirect(url_for("index"))
        return view(*args, **kwargs)

    return wrapped_view


@app.before_request
def load_current_user():
    """每个请求开始时从数据库加载当前登录用户，模板中可通过 current_user 使用。"""
    if request.endpoint == "static":
        return

    g.user = None
    user_id = session.get("user_id")
    if user_id is None:
        return
    if not isinstance(user_id, int):
        session.clear()
        return

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, username, student_id, contact, credit_score, is_admin FROM users WHERE id = %s",
                (user_id,),
            )
            g.user = cursor.fetchone()
    finally:
        conn.close()

    if g.user is None:
        session.clear()
        return

    is_admin = int(g.user["is_admin"] or 0)
    if session.get("username") != g.user["username"]:
        session["username"] = g.user["username"]
    if session.get("is_admin") != is_admin:
        session["is_admin"] = is_admin


@app.context_processor
def inject_current_user():
    """注入当前用户、未读通知数、待审批管理员申请状态与管理后台角标。"""
    context = {
        "current_user": g.get("user"),
        "unread_notifications": 0,
        "admin_application_pending": False,
        "pending_admin_application_count": 0,
    }
    if g.get("user") is None:
        return context

    user_id = g.user["id"]
    is_admin = int(g.user.get("is_admin") or 0) == 1
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) AS unread_count FROM notifications WHERE user_id = %s AND is_read = 0",
                (user_id,),
            )
            row = cursor.fetchone()
            context["unread_notifications"] = int(row["unread_count"] or 0) if row else 0
            if is_admin:
                cursor.execute(
                    "SELECT COUNT(*) AS pending_count FROM admin_applications WHERE status = %s",
                    (APPLICATION_STATUS_PENDING,),
                )
                row = cursor.fetchone()
                context["pending_admin_application_count"] = (
                    int(row["pending_count"] or 0) if row else 0
                )
            else:
                cursor.execute(
                    "SELECT id FROM admin_applications WHERE user_id = %s AND status = %s LIMIT 1",
                    (user_id, APPLICATION_STATUS_PENDING),
                )
                context["admin_application_pending"] = cursor.fetchone() is not None
    finally:
        conn.close()
    return context


def _validate_item_form(form, cursor):
    """校验物品表单，返回可直接用于 INSERT / UPDATE 的字段字典。"""
    title = (form.get("title") or "").strip()
    if not title:
        raise ValueError("请填写物品名称。")
    if len(title) > 100:
        raise ValueError("物品名称不能超过 100 个字符。")

    category_text = (form.get("category_id") or "").strip()
    try:
        category_id = int(category_text)
    except ValueError:
        raise ValueError("请选择有效的物品分类。") from None
    cursor.execute("SELECT id FROM categories WHERE id = %s", (category_id,))
    if cursor.fetchone() is None:
        raise ValueError("所选分类不存在，请重新选择。")

    price_text = (form.get("price") or "").strip()
    try:
        price = Decimal(price_text)
    except (InvalidOperation, ValueError):
        raise ValueError("请输入有效的价格。") from None
    if not price.is_finite() or price <= 0 or price > Decimal("99999999.99"):
        raise ValueError("价格需为大于 0 且不超过 99999999.99 的数字。")
    try:
        rounded_price = price.quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError("价格最多保留两位小数。") from None
    if rounded_price != price:
        raise ValueError("价格最多保留两位小数。")
    price = rounded_price

    stock_text = (form.get("stock") or "").strip()
    try:
        stock = int(stock_text)
    except ValueError:
        raise ValueError("库存必须是 0 到 999999 之间的整数。") from None
    if stock < 0 or stock > 999999:
        raise ValueError("库存必须是 0 到 999999 之间的整数。")

    item_condition = (form.get("item_condition") or "").strip()
    if not item_condition:
        raise ValueError("请填写物品成色。")
    if len(item_condition) > 50:
        raise ValueError("物品成色不能超过 50 个字符。")

    status = (form.get("status") or "").strip()
    if status not in STATUS_OPTIONS:
        raise ValueError("请选择有效的物品状态。")

    return {
        "title": title,
        "category_id": category_id,
        "price": price,
        "stock": stock,
        "item_condition": item_condition,
        "status": status,
    }


def _item_to_form_values(item):
    """把数据库中的一条物品记录转换为表单回显值。"""
    return {
        "title": item["title"],
        "category_id": item["category_id"],
        "price": f"{item['price']:.2f}",
        "stock": item["stock"],
        "item_condition": item["item_condition"] or "",
        "status": item["status"],
    }


def _validate_image_upload(file_storage):
    """读取并校验上传图片，返回 (image_data, extension, raw_name)；未选择时返回 None。"""
    if file_storage is None or not (file_storage.filename or "").strip():
        return None

    raw_name = file_storage.filename.replace("\\", "/").rsplit("/", 1)[-1]
    extension = os.path.splitext(raw_name)[1].lower().lstrip(".")
    if extension not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValueError("图片仅支持 jpg、jpeg、png、webp 格式。")

    image_data = file_storage.stream.read(MAX_IMAGE_SIZE + 1)
    file_storage.stream.seek(0)
    if not image_data:
        raise ValueError("图片文件为空，请重新选择。")
    if len(image_data) > MAX_IMAGE_SIZE:
        raise ValueError("图片大小不能超过 5MB。")
    return image_data, extension, raw_name


def _write_upload_bytes(filename, image_data):
    upload_folder = app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_folder, exist_ok=True)
    try:
        with open(os.path.join(upload_folder, filename), "wb") as image_file:
            image_file.write(image_data)
    except OSError:
        app.logger.exception("保存上传图片失败")
        raise ValueError("图片保存失败，请稍后重试。") from None


def _save_uploaded_image(file_storage):
    """校验并保存上传图片，返回 uploads/xxx.ext 相对路径；未选择文件返回 None。"""
    validated = _validate_image_upload(file_storage)
    if validated is None:
        return None
    image_data, extension, raw_name = validated

    safe_name = secure_filename(raw_name)
    safe_stem = os.path.splitext(safe_name)[0].strip("._")
    if not safe_stem or safe_stem.lower() == extension:
        safe_stem = "image"
    safe_stem = safe_stem[:40]
    saved_extension = "jpg" if extension == "jpeg" else extension
    filename = f"{safe_stem}_{int(time.time())}_{uuid4().hex[:12]}.{saved_extension}"
    _write_upload_bytes(filename, image_data)
    return f"{UPLOAD_SUBDIR}/{filename}"


def _save_comment_image(file_storage):
    """校验并保存评论图片到 static/uploads/comments/，返回 uploads/comments/xxx.ext；未选择返回 None。"""
    validated = _validate_image_upload(file_storage)
    if validated is None:
        return None
    image_data, extension, raw_name = validated

    safe_name = secure_filename(raw_name)
    safe_stem = os.path.splitext(safe_name)[0].strip("._")
    if not safe_stem or safe_stem.lower() == extension:
        safe_stem = "comment"
    safe_stem = safe_stem[:40]
    saved_extension = "jpg" if extension == "jpeg" else extension
    filename = f"{safe_stem}_{int(time.time())}_{uuid4().hex[:12]}.{saved_extension}"
    upload_folder = app.config["COMMENT_UPLOAD_FOLDER"]
    os.makedirs(upload_folder, exist_ok=True)
    try:
        with open(os.path.join(upload_folder, filename), "wb") as image_file:
            image_file.write(image_data)
    except OSError:
        app.logger.exception("保存评论图片失败")
        raise ValueError("评论图片保存失败，请稍后重试。") from None
    return f"{COMMENT_UPLOAD_SUBDIR}/{filename}"


def _save_payment_qr(file_storage):
    """校验并保存管理员收款码，返回 uploads/pay_qr_admin.<ext> 相对路径。"""
    validated = _validate_image_upload(file_storage)
    if validated is None:
        raise ValueError("请选择要上传的收款码图片。")
    image_data, extension, _ = validated
    saved_extension = "jpg" if extension == "jpeg" else extension
    filename = f"{QR_UPLOAD_BASENAME}.{saved_extension}"
    _write_upload_bytes(filename, image_data)
    return f"{UPLOAD_SUBDIR}/{filename}"


def _resolve_static_setting(setting_value):
    """把 site_settings 中 static/... 相对路径解析为 (static 相对路径, 绝对路径)。"""
    normalized = str(setting_value or "").replace("\\", "/").lstrip("/")
    if not normalized.startswith("static/"):
        return None, None
    relative_path = normalized[len("static/"):]
    if not relative_path:
        return None, None
    static_root = os.path.abspath(app.static_folder)
    full_path = os.path.abspath(os.path.join(static_root, relative_path))
    try:
        if os.path.commonpath([static_root, full_path]) != static_root:
            return None, None
    except ValueError:
        return None, None
    return relative_path, full_path


def _get_payment_qr(cursor):
    """读取当前收款码配置并检查文件是否存在，供收银台与管理员后台使用。"""
    cursor.execute(
        "SELECT setting_value FROM site_settings WHERE setting_key = %s",
        (PAY_QR_SETTING_KEY,),
    )
    row = cursor.fetchone()
    setting_value = (
        row["setting_value"] if row and row["setting_value"] else DEFAULT_PAY_QR_PATH
    )
    static_name, full_path = _resolve_static_setting(setting_value)
    available = bool(static_name and full_path and os.path.isfile(full_path))
    return {
        "available": available,
        "url": url_for("static", filename=static_name) if available else None,
        "setting": setting_value,
    }


def _delete_custom_qr_setting(setting_value):
    """只清理管理员上传目录中的旧收款码，不删除用户自备的 static/pay_qr.png。"""
    normalized = str(setting_value or "").replace("\\", "/")
    prefix = f"static/{UPLOAD_SUBDIR}/"
    if normalized.startswith(prefix):
        _delete_uploaded_image(normalized[len("static/"):])


def _delete_uploaded_image(relative_path):
    """删除 uploads/（含 uploads/comments/）目录下的旧图片；文件不存在或清理失败时静默跳过。"""
    if not relative_path:
        return
    normalized = str(relative_path).replace("\\", "/").lstrip("/")
    if not normalized.startswith(f"{UPLOAD_SUBDIR}/"):
        return
    uploads_root = os.path.abspath(app.config["UPLOAD_FOLDER"])
    image_path = os.path.abspath(os.path.join(app.static_folder, normalized))
    try:
        if os.path.commonpath([uploads_root, image_path]) != uploads_root:
            return
    except ValueError:
        return
    try:
        if os.path.isfile(image_path):
            os.remove(image_path)
    except OSError:
        app.logger.warning("清理旧图片失败：%s", normalized)


def _annotate_orders(orders, user_id):
    """为订单列表补充当前用户的交易角色和交易对方，返回买入/卖出笔数。"""
    buy_count = 0
    sell_count = 0
    for order in orders:
        is_buyer = order["buyer_id"] == user_id
        is_seller = order["seller_id"] == user_id
        if is_buyer and is_seller:
            order["role"] = "both"
            order["role_label"] = "自购"
        elif is_buyer:
            order["role"] = "buy"
            order["role_label"] = "我买入"
        else:
            order["role"] = "sell"
            order["role_label"] = "我卖出"
        order["counterparty_name"] = (
            order["seller_name"] if is_buyer else order["buyer_name"]
        )
        if is_buyer:
            buy_count += 1
        if is_seller:
            sell_count += 1
    return buy_count, sell_count


def _send_private_message(receiver_id, content_raw, item_id_raw):
    """校验并写入私信；返回 (是否成功, 错误信息, 有效 item_id, 是否可回聊天页)。"""
    if not isinstance(receiver_id, int) or receiver_id <= 0:
        return False, "收件人不存在。", None, False
    if receiver_id == g.user["id"]:
        return False, "不能给自己发送私信。", None, False

    content = (content_raw or "").strip()
    if not content:
        return False, "私信内容不能为空。", None, True
    if len(content) > MESSAGE_MAX_LENGTH:
        return False, f"私信内容不能超过 {MESSAGE_MAX_LENGTH} 个字符。", None, True

    item_id = None
    raw_item_id = str(item_id_raw).strip() if item_id_raw not in (None, "") else ""
    if raw_item_id:
        try:
            item_id = int(raw_item_id)
        except (TypeError, ValueError):
            return False, "关联物品不存在或已被删除。", None, True

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id FROM users WHERE id = %s", (receiver_id,))
            if cursor.fetchone() is None:
                return False, "收件人不存在。", item_id, False

            if item_id is not None:
                cursor.execute("SELECT id FROM items WHERE id = %s", (item_id,))
                if cursor.fetchone() is None:
                    return False, "关联物品不存在或已被删除。", None, True

            try:
                cursor.execute(
                    "INSERT INTO messages (sender_id, receiver_id, item_id, content) VALUES (%s, %s, %s, %s)",
                    (g.user["id"], receiver_id, item_id, content),
                )
                conn.commit()
            except Exception:
                conn.rollback()
                app.logger.exception("发送私信失败（receiver_id=%s）", receiver_id)
                return False, "私信发送失败，请稍后重试。", item_id, True
        return True, None, item_id, True
    finally:
        conn.close()


@app.route("/")
def index():
    """物品集市：支持按名称关键词搜索与按分类筛选；在售物品与已售出历史物品分区展示。"""
    keyword = request.args.get("keyword", "").strip()
    selected_category = request.args.get("category_id", type=int)
    viewer_id = g.user["id"] if g.get("user") else 0

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            _expire_orders(cursor)
            conn.commit()
            categories = _get_categories(cursor)
            cursor.execute(
                "SELECT COUNT(*) AS item_count, "
                "COALESCE(SUM(CASE WHEN status = %s AND stock > 0 THEN stock ELSE 0 END), 0) AS total_stock "
                "FROM items",
                ("在售",),
            )
            stats = cursor.fetchone()
            cursor.execute(
                ITEM_LIST_SQL,
                (
                    viewer_id,
                    keyword,
                    keyword,
                    selected_category,
                    selected_category,
                ),
            )
            all_items = cursor.fetchall()
            cursor.execute(
                "SELECT id, title, content, created_at, updated_at FROM announcements "
                "WHERE is_active = %s ORDER BY created_at DESC, id DESC LIMIT 1",
                (1,),
            )
            latest_announcement = cursor.fetchone()
            cursor.execute(
                "SELECT COUNT(*) AS announcement_count FROM announcements WHERE is_active = %s",
                (1,),
            )
            announcement_count_row = cursor.fetchone()
            active_announcement_count = int(
                announcement_count_row["announcement_count"] or 0
            ) if announcement_count_row else 0
    finally:
        conn.close()

    items = [
        item for item in all_items if item["status"] == "在售" and (item["stock"] or 0) > 0
    ]
    sold_items = [
        item for item in all_items if not (item["status"] == "在售" and (item["stock"] or 0) > 0)
    ]

    return render_template(
        "index.html",
        items=items,
        sold_items=sold_items,
        categories=categories,
        keyword=keyword,
        selected_category=selected_category,
        stats=stats,
        latest_announcement=latest_announcement,
        active_announcement_count=active_announcement_count,
    )


@app.route("/announcements")
def announcements():
    """公开公告列表：仅展示已发布（is_active=1）的公告，按创建时间倒序。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT a.id, a.title, a.content, a.is_active, a.created_at, a.updated_at, "
                "u.username AS creator_name "
                "FROM announcements AS a JOIN users AS u ON u.id = a.created_by "
                "WHERE a.is_active = %s ORDER BY a.created_at DESC, a.id DESC",
                (1,),
            )
            announcement_rows = cursor.fetchall()
    finally:
        conn.close()
    return render_template("announcements.html", announcements=announcement_rows)


@app.route("/item/<int:item_id>")
def item_detail(item_id):
    """物品详情页：展示完整信息、收藏人数、评论区与私聊入口。"""
    viewer_id = g.user["id"] if g.get("user") else 0
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            _expire_orders(cursor)
            conn.commit()
            cursor.execute(ITEM_DETAIL_SQL, (viewer_id, item_id))
            item = cursor.fetchone()
            if item is None:
                flash("物品不存在或已被删除。", "error")
                return redirect(url_for("index"))
            cursor.execute(ITEM_COMMENTS_SQL, (item_id,))
            comments = cursor.fetchall()
    finally:
        conn.close()

    return render_template("item_detail.html", item=item, comments=comments)


@app.route("/item/<int:item_id>/comment", methods=["POST"])
@_login_required
def add_comment(item_id):
    """登录用户发表评论，支持可选上传一张图片；收藏用户在物品在售时收到通知。"""
    content = (request.form.get("content") or "").strip()
    image_file = request.files.get("image")
    has_image = bool(image_file and (image_file.filename or "").strip())
    if not content and not has_image:
        flash("评论内容和图片至少填写一项。", "error")
        return redirect(url_for("item_detail", item_id=item_id))
    if len(content) > COMMENT_MAX_LENGTH:
        flash(f"评论内容不能超过 {COMMENT_MAX_LENGTH} 个字符。", "error")
        return redirect(url_for("item_detail", item_id=item_id))

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, title, stock, status FROM items WHERE id = %s", (item_id,)
            )
            item = cursor.fetchone()
            if item is None:
                flash("物品不存在或已被删除。", "error")
                return redirect(url_for("index"))

            saved_image_path = None
            if has_image:
                try:
                    saved_image_path = _save_comment_image(image_file)
                except ValueError as exc:
                    flash(str(exc), "error")
                    return redirect(url_for("item_detail", item_id=item_id))
            try:
                cursor.execute(
                    "INSERT INTO comments (item_id, user_id, content, image_path) VALUES (%s, %s, %s, %s)",
                    (item_id, g.user["id"], content, saved_image_path),
                )
                # 仅当物品当前在售且仍有库存时，通知收藏了该物品的其他用户。
                if item["status"] == "在售" and (item["stock"] or 0) > 0:
                    cursor.execute(
                        "SELECT user_id FROM favorites WHERE item_id = %s AND user_id <> %s",
                        (item_id, g.user["id"]),
                    )
                    recipients = cursor.fetchall()
                    notification_content = f"你收藏的商品「{item['title']}」有新评论"
                    notification_link = url_for("item_detail", item_id=item_id)
                    for recipient in recipients:
                        cursor.execute(
                            "INSERT INTO notifications (user_id, item_id, title, content, link_url) "
                            "VALUES (%s, %s, %s, %s, %s)",
                            (
                                recipient["user_id"],
                                item_id,
                                NOTIFICATION_COMMENT_TITLE,
                                notification_content,
                                notification_link,
                            ),
                        )
                conn.commit()
            except Exception:
                conn.rollback()
                _delete_uploaded_image(saved_image_path)
                app.logger.exception("发表评论失败（item_id=%s）", item_id)
                flash("评论发表失败，请稍后重试。", "error")
                return redirect(url_for("item_detail", item_id=item_id))
    finally:
        conn.close()

    flash("评论发表成功。", "success")
    return redirect(url_for("item_detail", item_id=item_id))


@app.route("/favorite/<int:item_id>", methods=["POST"])
@_login_required
def favorite_item(item_id):
    """收藏 / 取消收藏物品，完成后回到物品详情页。"""
    user_id = g.user["id"]
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id FROM items WHERE id = %s", (item_id,))
            if cursor.fetchone() is None:
                flash("物品不存在或已被删除。", "error")
                return redirect(url_for("index"))

            try:
                cursor.execute(
                    "SELECT id FROM favorites WHERE user_id = %s AND item_id = %s",
                    (user_id, item_id),
                )
                existing = cursor.fetchone()
                if existing is not None:
                    cursor.execute(
                        "DELETE FROM favorites WHERE user_id = %s AND item_id = %s",
                        (user_id, item_id),
                    )
                    conn.commit()
                    flash("已取消收藏。", "info")
                else:
                    cursor.execute(
                        "INSERT INTO favorites (user_id, item_id) VALUES (%s, %s)",
                        (user_id, item_id),
                    )
                    conn.commit()
                    flash("已收藏该物品。", "success")
            except Exception:
                conn.rollback()
                app.logger.exception("收藏操作失败（item_id=%s）", item_id)
                flash("收藏操作失败，请稍后重试。", "error")
    finally:
        conn.close()

    return redirect(url_for("item_detail", item_id=item_id))


@app.route("/favorites")
@_login_required
def favorites():
    """当前用户收藏列表。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(FAVORITE_ITEMS_SQL, (g.user["id"],))
            favorite_items = cursor.fetchall()
    finally:
        conn.close()
    return render_template("favorites.html", favorite_items=favorite_items)


@app.route("/messages")
@_login_required
def messages():
    """私信会话列表：按最近消息汇总对方昵称、最后一条消息和时间。"""
    user_id = g.user["id"]
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(MESSAGES_OVERVIEW_SQL, (user_id, user_id))
            message_rows = cursor.fetchall()
    finally:
        conn.close()

    conversations = {}
    for row in message_rows:
        if row["sender_id"] == user_id:
            other_id = row["receiver_id"]
            other_name = row["receiver_name"]
        else:
            other_id = row["sender_id"]
            other_name = row["sender_name"]
        if other_id not in conversations:
            conversations[other_id] = {
                "other_user_id": other_id,
                "other_name": other_name,
                "last_content": row["content"],
                "last_time": row["created_at"],
                "item_id": row["item_id"],
                "item_title": row["item_title"],
                "unread_count": 0,
            }
        if row["receiver_id"] == user_id and not int(row["is_read"] or 0):
            conversations[other_id]["unread_count"] += 1

    return render_template(
        "messages.html", conversations=list(conversations.values())
    )


@app.route("/messages/send", methods=["POST"])
@_login_required
def send_message():
    """发送私信的统一入口，成功后进入与该用户的聊天页。"""
    receiver_id = request.form.get("receiver_id", type=int)
    raw_item_id = request.form.get("item_id") or request.args.get("item_id")
    ok, error, item_id, receiver_ok = _send_private_message(
        receiver_id, request.form.get("content"), raw_item_id
    )
    if ok:
        flash("私信发送成功。", "success")
    else:
        flash(error, "error")

    if receiver_ok and receiver_id:
        if item_id is not None:
            return redirect(
                url_for("chat", user_id=receiver_id, item_id=item_id)
            )
        return redirect(url_for("chat", user_id=receiver_id))
    return redirect(url_for("messages"))


@app.route("/messages/<int:user_id>", methods=["GET", "POST"])
@_login_required
def chat(user_id):
    """与指定用户的聊天页；POST 也支持直接发送消息。"""
    if request.method == "POST":
        raw_item_id = request.form.get("item_id") or request.args.get("item_id")
        ok, error, item_id, receiver_ok = _send_private_message(
            user_id, request.form.get("content"), raw_item_id
        )
        if ok:
            flash("私信发送成功。", "success")
        else:
            flash(error, "error")
        if receiver_ok:
            if item_id is not None:
                return redirect(
                    url_for("chat", user_id=user_id, item_id=item_id)
                )
            return redirect(url_for("chat", user_id=user_id))
        return redirect(url_for("messages"))

    if user_id == g.user["id"]:
        flash("不能给自己发送私信。", "error")
        return redirect(url_for("messages"))

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, username, student_id, credit_score FROM users WHERE id = %s",
                (user_id,),
            )
            other_user = cursor.fetchone()
            if other_user is None:
                flash("用户不存在。", "error")
                return redirect(url_for("messages"))

            context_item = None
            item_id = request.args.get("item_id", type=int)
            if item_id is not None:
                cursor.execute(CHAT_ITEM_SQL, (item_id,))
                context_item = cursor.fetchone()
                if context_item is None:
                    flash("关联物品不存在或已被删除。", "info")

            cursor.execute(
                "UPDATE messages SET is_read = 1 WHERE sender_id = %s AND receiver_id = %s AND is_read = 0",
                (user_id, g.user["id"]),
            )
            conn.commit()
            cursor.execute(
                CHAT_MESSAGES_SQL,
                (g.user["id"], user_id, user_id, g.user["id"]),
            )
            chat_messages = cursor.fetchall()
    finally:
        conn.close()

    return render_template(
        "chat.html",
        other_user=other_user,
        context_item=context_item,
        chat_messages=chat_messages,
    )


@app.route("/finance")
@app.route("/wallet")
@_login_required
def wallet():
    """收入支出页：仅统计 order_status='交易成功' 的订单，列出全部相关订单明细及状态。"""
    user_id = g.user["id"]
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            _expire_orders(cursor)
            conn.commit()
            cursor.execute(ORDER_LIST_SQL, (user_id, user_id))
            orders = cursor.fetchall()
    finally:
        conn.close()

    buy_count, sell_count = _annotate_orders(orders, user_id)
    zero = Decimal("0.00")
    total_expense = zero  # 当前用户作为买家的交易成功订单总价
    total_income = zero  # 当前用户发布的物品对应的交易成功订单总价
    pending_amount = zero
    success_count = 0
    pending_count = 0
    for order in orders:
        amount = order["total_price"] or zero
        status = order["order_status"]
        if status == ORDER_STATUS_SUCCESS:
            success_count += 1
            if order["buyer_id"] == user_id:
                total_expense += amount
            if order["seller_id"] == user_id:
                total_income += amount
        else:
            pending_count += 1
            if status in (ORDER_STATUS_PENDING_PAYMENT, ORDER_STATUS_AWAITING_SELLER):
                pending_amount += amount

    return render_template(
        "wallet.html",
        orders=orders,
        buy_count=buy_count,
        sell_count=sell_count,
        total_expense=total_expense,
        total_income=total_income,
        pending_amount=pending_amount,
        success_count=success_count,
        pending_count=pending_count,
    )


@app.route("/register", methods=["GET", "POST"])
def register():
    """注册：校验资料与用户名唯一性，保存密码哈希并自动登录。"""
    if request.method == "GET":
        return render_template("register.html", form_data={})

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            try:
                data = _validate_registration_form(request.form)
            except ValueError as exc:
                flash(str(exc), "error")
                return render_template("register.html", form_data=request.form), 400

            if _username_exists(cursor, data["username"]):
                flash("该用户名已被使用，请换一个试试。", "error")
                return render_template("register.html", form_data=request.form), 400

            password_hash = generate_password_hash(data["password"])
            try:
                cursor.execute(
                    "INSERT INTO users (username, student_id, contact, password_hash) VALUES (%s, %s, %s, %s)",
                    (
                        data["username"],
                        data["student_id"],
                        data["contact"],
                        password_hash,
                    ),
                )
                new_user_id = cursor.lastrowid
                conn.commit()
            except Exception:
                conn.rollback()
                app.logger.exception("注册用户时写入数据库失败")
                flash("注册失败，请稍后重试。", "error")
                return render_template("register.html", form_data=request.form), 500

        session.clear()
        session["user_id"] = new_user_id
        session["username"] = data["username"]
        session["is_admin"] = 0
        flash(f"注册成功，欢迎你，{data['username']}！", "success")
        return redirect(url_for("index"))
    finally:
        conn.close()


@app.route("/login", methods=["GET", "POST"])
def login():
    """登录：校验用户名与密码哈希，成功后把用户 id 写入 session。"""
    if request.method == "GET":
        return render_template("login.html", form_data={})

    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    if not username or not password:
        flash("请输入用户名和密码。", "error")
        return render_template("login.html", form_data=request.form)

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, username, password_hash, is_admin FROM users WHERE username = %s",
                (username,),
            )
            user = cursor.fetchone()

        password_ok = False
        if user is not None:
            try:
                password_ok = check_password_hash(user["password_hash"], password)
            except ValueError:
                password_ok = False

        if not password_ok:
            flash("用户名或密码错误，请重新输入。", "error")
            return render_template("login.html", form_data=request.form)

        session.clear()
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        session["is_admin"] = int(user["is_admin"] or 0)
        flash(f"欢迎回来，{user['username']}！", "success")
        return redirect(url_for("index"))
    finally:
        conn.close()


@app.route("/logout", methods=["GET", "POST"])
def logout():
    """退出登录：清除 session 并回到首页。"""
    was_logged_in = g.get("user") is not None
    session.clear()
    if was_logged_in:
        flash("已退出登录，期待下次再见。", "info")
    return redirect(url_for("index"))


@app.route("/add", methods=["GET", "POST"])
@_login_required
def add_item():
    """发布物品：卖家固定为当前登录用户，不再接受表单提交的卖家 id。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            categories = _get_categories(cursor)
            if request.method == "POST":
                try:
                    data = _validate_item_form(request.form, cursor)
                except ValueError as exc:
                    flash(str(exc), "error")
                    return (
                        render_template(
                            "add.html",
                            categories=categories,
                            status_options=STATUS_OPTIONS,
                            form_data=request.form,
                        ),
                        400,
                    )

                try:
                    image_path = _save_uploaded_image(request.files.get("image"))
                except ValueError as exc:
                    flash(str(exc), "error")
                    return (
                        render_template(
                            "add.html",
                            categories=categories,
                            status_options=STATUS_OPTIONS,
                            form_data=request.form,
                        ),
                        400,
                    )

                try:
                    cursor.execute(
                        "INSERT INTO items (title, category_id, seller_id, price, stock, item_condition, status, image_path) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                        (
                            data["title"],
                            data["category_id"],
                            g.user["id"],
                            data["price"],
                            data["stock"],
                            data["item_condition"],
                            data["status"],
                            image_path,
                        ),
                    )
                    conn.commit()
                except Exception:
                    conn.rollback()
                    _delete_uploaded_image(image_path)
                    app.logger.exception("发布物品时写入数据库失败")
                    flash("发布失败，请稍后重试。", "error")
                    return (
                        render_template(
                            "add.html",
                            categories=categories,
                            status_options=STATUS_OPTIONS,
                            form_data=request.form,
                        ),
                        500,
                    )

                flash(f"物品「{data['title']}」发布成功！", "success")
                return redirect(url_for("index"))

            return render_template(
                "add.html",
                categories=categories,
                status_options=STATUS_OPTIONS,
                form_data={},
            )
    finally:
        conn.close()


@app.route("/edit/<int:item_id>", methods=["GET", "POST"])
@_login_required
def edit_item(item_id):
    """修改物品：仅发布者本人可修改，卖家身份保持不变。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, title, category_id, seller_id, price, stock, item_condition, status, image_path FROM items WHERE id = %s",
                (item_id,),
            )
            item = cursor.fetchone()
            if item is None:
                flash("物品不存在或已被删除。", "error")
                return redirect(url_for("index"))

            if item["seller_id"] != g.user["id"]:
                flash("你只能修改自己发布的物品。", "error")
                return redirect(url_for("index"))

            categories = _get_categories(cursor)

            if request.method == "POST":
                try:
                    data = _validate_item_form(request.form, cursor)
                except ValueError as exc:
                    flash(str(exc), "error")
                    return (
                        render_template(
                            "edit.html",
                            item_id=item_id,
                            categories=categories,
                            status_options=STATUS_OPTIONS,
                            form_data=request.form,
                            current_image=item["image_path"],
                        ),
                        400,
                    )

                try:
                    new_image_path = _save_uploaded_image(request.files.get("image"))
                except ValueError as exc:
                    flash(str(exc), "error")
                    return (
                        render_template(
                            "edit.html",
                            item_id=item_id,
                            categories=categories,
                            status_options=STATUS_OPTIONS,
                            form_data=request.form,
                            current_image=item["image_path"],
                        ),
                        400,
                    )

                final_image_path = new_image_path or item["image_path"]
                try:
                    cursor.execute(
                        "UPDATE items SET title = %s, category_id = %s, price = %s, stock = %s, item_condition = %s, status = %s, image_path = %s WHERE id = %s AND seller_id = %s",
                        (
                            data["title"],
                            data["category_id"],
                            data["price"],
                            data["stock"],
                            data["item_condition"],
                            data["status"],
                            final_image_path,
                            item_id,
                            g.user["id"],
                        ),
                    )
                    conn.commit()
                except Exception:
                    conn.rollback()
                    _delete_uploaded_image(new_image_path)
                    app.logger.exception("修改物品时写入数据库失败（item_id=%s）", item_id)
                    flash("保存失败，请稍后重试。", "error")
                    return (
                        render_template(
                            "edit.html",
                            item_id=item_id,
                            categories=categories,
                            status_options=STATUS_OPTIONS,
                            form_data=request.form,
                            current_image=item["image_path"],
                        ),
                        500,
                    )

                if new_image_path:
                    _delete_uploaded_image(item["image_path"])
                flash(f"物品「{data['title']}」已更新。", "success")
                return redirect(url_for("index"))

            return render_template(
                "edit.html",
                item_id=item_id,
                categories=categories,
                status_options=STATUS_OPTIONS,
                form_data=_item_to_form_values(item),
                current_image=item["image_path"],
            )
    finally:
        conn.close()


@app.route("/delete/<int:item_id>", methods=["GET", "POST"])
@_login_required
def delete_item(item_id):
    """删除物品：仅发布者本人可删，并在同一事务中先删订单再删物品。"""
    conn = get_connection()
    try:
        conn.begin()
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT title, seller_id, image_path FROM items WHERE id = %s FOR UPDATE",
                (item_id,),
            )
            item = cursor.fetchone()
            if item is None:
                conn.rollback()
                flash("物品不存在或已被删除。", "error")
                return redirect(url_for("index"))

            if item["seller_id"] != g.user["id"]:
                conn.rollback()
                flash("你只能删除自己发布的物品。", "error")
                return redirect(url_for("index"))

            cursor.execute(
                "SELECT image_path FROM comments WHERE item_id = %s AND image_path IS NOT NULL",
                (item_id,),
            )
            comment_images = cursor.fetchall()
            cursor.execute("DELETE FROM notifications WHERE item_id = %s", (item_id,))
            cursor.execute("DELETE FROM favorites WHERE item_id = %s", (item_id,))
            cursor.execute("DELETE FROM comments WHERE item_id = %s", (item_id,))
            cursor.execute(
                "UPDATE messages SET item_id = NULL WHERE item_id = %s", (item_id,)
            )
            cursor.execute("DELETE FROM orders WHERE item_id = %s", (item_id,))
            cursor.execute("DELETE FROM items WHERE id = %s", (item_id,))
        conn.commit()
        _delete_uploaded_image(item["image_path"])
        for comment_image in comment_images:
            _delete_uploaded_image(comment_image["image_path"])
        flash(f"已删除物品「{item['title']}」及其关联订单、收藏和评论。", "success")
    except Exception:
        conn.rollback()
        app.logger.exception("删除物品失败（item_id=%s）", item_id)
        flash("删除失败，数据未做任何更改，请稍后重试。", "error")
    finally:
        conn.close()

    return redirect(url_for("index"))


def _create_pending_order(item_id):
    """创建待付款订单并进入收银台：不扣库存、不改变物品状态，20 分钟内有效。

    允许多个买家同时对同一物品下单待付款；只有支付完成时才会在事务中扣减库存。
    """
    buyer_id = g.user["id"]
    conn = get_connection()
    try:
        conn.begin()
        with conn.cursor() as cursor:
            _expire_orders(cursor)
            cursor.execute(
                "SELECT id, price, stock, status FROM items WHERE id = %s", (item_id,)
            )
            item = cursor.fetchone()
            if item is None:
                conn.rollback()
                flash("物品不存在或已被删除。", "error")
                return redirect(url_for("index"))
            if item["status"] != "在售" or (item["stock"] or 0) <= 0:
                conn.rollback()
                flash("该物品已售出或库存不足，暂时无法下单购买。", "warning")
                return redirect(url_for("item_detail", item_id=item_id))

            cursor.execute(
                "INSERT INTO orders (item_id, buyer_id, quantity, total_price, order_status, expires_at, seller_confirmed) "
                "VALUES (%s, %s, %s, %s, %s, DATE_ADD(NOW(), INTERVAL 20 MINUTE), %s)",
                (
                    item_id,
                    buyer_id,
                    DEFAULT_QUANTITY,
                    item["price"],
                    ORDER_STATUS_PENDING_PAYMENT,
                    0,
                ),
            )
            order_id = cursor.lastrowid
        conn.commit()
        flash(
            f"订单 #{order_id} 已生成，请在 20 分钟内完成模拟支付；付款前不会扣减库存。",
            "success",
        )
        return redirect(url_for("checkout", order_id=order_id))
    except Exception:
        conn.rollback()
        app.logger.exception("创建订单失败（item_id=%s）", item_id)
        flash("下单失败，请稍后重试。", "error")
        return redirect(url_for("item_detail", item_id=item_id))
    finally:
        conn.close()


@app.route("/order/<int:item_id>", methods=["POST"])
@_login_required
def place_order(item_id):
    """下单：必须登录，仅当物品在售且有库存时创建待付款订单并跳转收银台。"""
    return _create_pending_order(item_id)


@app.route("/buy/<int:item_id>", methods=["GET", "POST"])
@_login_required
def buy_item(item_id):
    """购买入口：与下单一致，先进入收银台；点击“我已完成模拟支付”前绝不扣库存。"""
    return _create_pending_order(item_id)


@app.route("/orders")
@_login_required
def orders():
    """我的订单：查询我买入的订单，以及我发布的物品被购买的订单。"""
    user_id = g.user["id"]
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            _expire_orders(cursor)
            conn.commit()
            cursor.execute(ORDER_LIST_SQL, (user_id, user_id))
            orders = cursor.fetchall()
    finally:
        conn.close()

    buy_count, sell_count = _annotate_orders(orders, user_id)
    pending_confirm_count = sum(
        1
        for order in orders
        if order["seller_id"] == user_id and order["order_status"] == ORDER_STATUS_AWAITING_SELLER
    )

    return render_template(
        "orders.html",
        orders=orders,
        buy_count=buy_count,
        sell_count=sell_count,
        pending_confirm_count=pending_confirm_count,
    )


@app.route("/checkout/<int:order_id>")
@_login_required
def checkout(order_id):
    """模拟收银台：展示订单状态、过期提示与模拟收款码，不接入任何真实支付。"""
    conn = get_connection()
    qr_info = None
    try:
        with conn.cursor() as cursor:
            _expire_orders(cursor)
            conn.commit()
            cursor.execute(CHECKOUT_ORDER_SQL, (order_id,))
            order = cursor.fetchone()
            if order is not None and order["buyer_id"] == g.user["id"]:
                qr_info = _get_payment_qr(cursor)
    finally:
        conn.close()

    if order is None:
        flash("订单不存在或已被删除。", "error")
        return redirect(url_for("orders"))
    if order["buyer_id"] != g.user["id"]:
        flash("你只能查看自己的订单收银台。", "error")
        return redirect(url_for("orders"))

    return render_template("checkout.html", order=order, qr_info=qr_info)


@app.route("/checkout/<int:order_id>/complete", methods=["POST"])
@_login_required
def complete_checkout(order_id):
    """模拟支付完成：仅订单买家可操作；事务内扣库存并进入待卖家确认，不接入真实支付。"""
    user_id = g.user["id"]
    conn = get_connection()
    try:
        conn.begin()
        with conn.cursor() as cursor:
            _expire_orders(cursor)
            cursor.execute(
                "SELECT id, item_id, buyer_id, order_status, expires_at, "
                "(expires_at IS NOT NULL AND expires_at < NOW()) AS is_expired "
                "FROM orders WHERE id = %s FOR UPDATE",
                (order_id,),
            )
            order = cursor.fetchone()
            if order is None:
                conn.rollback()
                flash("订单不存在或已被删除。", "error")
                return redirect(url_for("orders"))
            if order["buyer_id"] != user_id:
                conn.rollback()
                flash("只能完成自己的订单支付。", "error")
                return redirect(url_for("orders"))
            if order["order_status"] in (ORDER_STATUS_AWAITING_SELLER, ORDER_STATUS_SUCCESS):
                conn.rollback()
                flash("该订单已完成模拟支付，无需重复操作。", "info")
                return redirect(url_for("orders"))
            if order["order_status"] == ORDER_STATUS_EXPIRED:
                # 保留本事务开头的惰性过期结果（可能刚把本订单从待付款置为已失效）。
                conn.commit()
                flash("订单已失效（超过 20 分钟未支付或物品已被买走），无法继续付款，请重新下单。", "warning")
                return redirect(url_for("orders"))
            if order["order_status"] != ORDER_STATUS_PENDING_PAYMENT:
                conn.rollback()
                flash("当前订单状态无法完成模拟支付。", "warning")
                return redirect(url_for("orders"))
            if order["is_expired"]:
                cursor.execute(
                    "UPDATE orders SET order_status = %s WHERE id = %s AND order_status = %s",
                    (ORDER_STATUS_EXPIRED, order_id, ORDER_STATUS_PENDING_PAYMENT),
                )
                conn.commit()
                flash("订单已超过 20 分钟支付期限，已失效，请重新下单。", "warning")
                return redirect(url_for("orders"))

            # 锁住物品行：谁先成功付款谁买走；后到者会看到库存不足/已售出。
            cursor.execute(
                "SELECT id, title, price, stock, status FROM items WHERE id = %s FOR UPDATE",
                (order["item_id"],),
            )
            item = cursor.fetchone()
            if item is None or item["status"] != "在售" or (item["stock"] or 0) <= 0:
                cursor.execute(
                    "UPDATE orders SET order_status = %s WHERE id = %s AND order_status = %s",
                    (ORDER_STATUS_EXPIRED, order_id, ORDER_STATUS_PENDING_PAYMENT),
                )
                conn.commit()
                flash("该物品已售出或库存不足（可能已被其他同学买走），订单已置为已失效。", "warning")
                return redirect(url_for("orders"))

            cursor.execute(
                "UPDATE items SET stock = stock - 1, "
                "status = CASE WHEN stock - 1 <= 0 THEN %s ELSE status END "
                "WHERE id = %s AND stock > 0",
                ("已售出", order["item_id"]),
            )
            if cursor.rowcount != 1:
                cursor.execute(
                    "UPDATE orders SET order_status = %s WHERE id = %s AND order_status = %s",
                    (ORDER_STATUS_EXPIRED, order_id, ORDER_STATUS_PENDING_PAYMENT),
                )
                conn.commit()
                flash("该物品已售出或库存不足，订单已置为已失效。", "warning")
                return redirect(url_for("orders"))
            cursor.execute(
                "UPDATE orders SET order_status = %s, seller_confirmed = 0 "
                "WHERE id = %s AND buyer_id = %s AND order_status = %s",
                (ORDER_STATUS_AWAITING_SELLER, order_id, user_id, ORDER_STATUS_PENDING_PAYMENT),
            )
        conn.commit()
        flash(
            f"订单 #{order_id} 已完成模拟支付并进入“待卖家确认”，等待卖家确认后交易成功；不会真实扣款。",
            "success",
        )
    except Exception:
        conn.rollback()
        app.logger.exception("完成模拟支付失败（order_id=%s）", order_id)
        flash("完成订单失败，请稍后重试。", "error")
    finally:
        conn.close()
    return redirect(url_for("orders"))


@app.route("/seller/order/<int:order_id>/approve", methods=["POST"])
@_login_required
def seller_approve_order(order_id):
    """卖家确认成交：仅该物品卖家可把“待卖家确认”改为“交易成功”。"""
    user_id = g.user["id"]
    conn = get_connection()
    try:
        conn.begin()
        with conn.cursor() as cursor:
            _expire_orders(cursor)
            cursor.execute(
                "SELECT o.id, o.order_status, i.seller_id FROM orders AS o "
                "JOIN items AS i ON i.id = o.item_id WHERE o.id = %s FOR UPDATE",
                (order_id,),
            )
            order = cursor.fetchone()
            if order is None:
                conn.commit()
                flash("订单不存在或已被删除。", "error")
                return redirect(url_for("orders"))
            if order["seller_id"] != user_id:
                conn.commit()
                flash("只有该物品的卖家才能确认这个订单。", "error")
                return redirect(url_for("orders"))
            if order["order_status"] != ORDER_STATUS_AWAITING_SELLER:
                conn.commit()
                flash(f"当前订单状态为“{order['order_status']}”，不能确认成交。", "warning")
                return redirect(url_for("orders"))
            cursor.execute(
                "UPDATE orders SET order_status = %s, seller_confirmed = 1 "
                "WHERE id = %s AND order_status = %s",
                (ORDER_STATUS_SUCCESS, order_id, ORDER_STATUS_AWAITING_SELLER),
            )
        conn.commit()
        flash(f"订单 #{order_id} 已确认成交，交易成功。", "success")
    except Exception:
        conn.rollback()
        app.logger.exception("卖家确认订单失败（order_id=%s）", order_id)
        flash("确认订单失败，请稍后重试。", "error")
    finally:
        conn.close()
    return redirect(url_for("orders"))


@app.route("/seller/order/<int:order_id>/reject", methods=["POST"])
@_login_required
def seller_reject_order(order_id):
    """卖家拒绝订单：仅该物品卖家可把“待卖家确认”改为“已拒绝”，并恢复库存 1 件。"""
    user_id = g.user["id"]
    conn = get_connection()
    try:
        conn.begin()
        with conn.cursor() as cursor:
            _expire_orders(cursor)
            cursor.execute(
                "SELECT o.id, o.item_id, o.order_status, i.seller_id FROM orders AS o "
                "JOIN items AS i ON i.id = o.item_id WHERE o.id = %s FOR UPDATE",
                (order_id,),
            )
            order = cursor.fetchone()
            if order is None:
                conn.commit()
                flash("订单不存在或已被删除。", "error")
                return redirect(url_for("orders"))
            if order["seller_id"] != user_id:
                conn.commit()
                flash("只有该物品的卖家才能拒绝这个订单。", "error")
                return redirect(url_for("orders"))
            if order["order_status"] != ORDER_STATUS_AWAITING_SELLER:
                conn.commit()
                flash(f"当前订单状态为“{order['order_status']}”，不能拒绝。", "warning")
                return redirect(url_for("orders"))
            cursor.execute(
                "UPDATE orders SET order_status = %s, seller_confirmed = 0 "
                "WHERE id = %s AND order_status = %s",
                (ORDER_STATUS_REJECTED, order_id, ORDER_STATUS_AWAITING_SELLER),
            )
            cursor.execute(
                "UPDATE items SET stock = stock + 1, "
                "status = CASE WHEN status = %s THEN %s ELSE status END WHERE id = %s",
                ("已售出", "在售", order["item_id"]),
            )
        conn.commit()
        flash(f"订单 #{order_id} 已拒绝，物品库存已恢复 1 件，若原为已售出则已改回在售。", "success")
    except Exception:
        conn.rollback()
        app.logger.exception("卖家拒绝订单失败（order_id=%s）", order_id)
        flash("拒绝订单失败，请稍后重试。", "error")
    finally:
        conn.close()
    return redirect(url_for("orders"))


@app.route("/admin")
@_admin_required
def admin():
    """管理员后台：展示全部物品、用户和订单统计。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            _expire_orders(cursor)
            conn.commit()
            cursor.execute(ADMIN_ITEMS_SQL)
            all_items = cursor.fetchall()
            cursor.execute(ADMIN_USERS_SQL)
            all_users = cursor.fetchall()
            cursor.execute(ADMIN_ORDERS_SQL)
            all_orders = cursor.fetchall()
            qr_info = _get_payment_qr(cursor)
    finally:
        conn.close()

    total_amount = sum(
        (order["total_price"] or Decimal("0.00") for order in all_orders),
        Decimal("0.00"),
    )
    total_quantity = sum(order["quantity"] or 0 for order in all_orders)
    status_counts = {}
    for order in all_orders:
        status = order["order_status"] or "未知"
        status_counts[status] = status_counts.get(status, 0) + 1

    return render_template(
        "admin.html",
        all_items=all_items,
        all_users=all_users,
        all_orders=all_orders,
        total_amount=total_amount,
        total_quantity=total_quantity,
        status_counts=status_counts,
        qr_info=qr_info,
    )


@app.route("/admin/update_qr", methods=["POST"])
@app.route("/admin/qr", methods=["POST"])
@_admin_required
def admin_update_qr():
    """仅管理员可上传并更换收款码，保存到 uploads/pay_qr_admin.* 并更新配置。"""
    uploaded = (
        request.files.get("qr_image")
        or request.files.get("pay_qr")
        or request.files.get("image")
    )
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT setting_value FROM site_settings WHERE setting_key = %s",
                (PAY_QR_SETTING_KEY,),
            )
            row = cursor.fetchone()
            old_setting = (
                row["setting_value"]
                if row and row["setting_value"]
                else DEFAULT_PAY_QR_PATH
            )

        try:
            relative_path = _save_payment_qr(uploaded)
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(url_for("admin"))

        new_setting = f"static/{relative_path}"
        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO site_settings (setting_key, setting_value) VALUES (%s, %s) ON DUPLICATE KEY UPDATE setting_value = %s",
                    (PAY_QR_SETTING_KEY, new_setting, new_setting),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            _delete_uploaded_image(relative_path)
            app.logger.exception("更新收款码配置失败")
            flash("收款码保存失败，请稍后重试。", "error")
            return redirect(url_for("admin"))

        if old_setting != new_setting:
            _delete_custom_qr_setting(old_setting)
        flash("收款码已更新，收银台将显示新的收款码。", "success")
    finally:
        conn.close()
    return redirect(url_for("admin"))


@app.route("/admin/delete_item/<int:item_id>", methods=["GET", "POST"])
@_admin_required
def admin_delete_item(item_id):
    """管理员删除物品：同一事务中处理收藏、评论、私信、订单后再删物品。"""
    conn = get_connection()
    try:
        conn.begin()
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT title, image_path FROM items WHERE id = %s FOR UPDATE",
                (item_id,),
            )
            item = cursor.fetchone()
            if item is None:
                conn.rollback()
                flash("物品不存在或已被删除。", "error")
                return redirect(url_for("admin"))

            cursor.execute(
                "SELECT image_path FROM comments WHERE item_id = %s AND image_path IS NOT NULL",
                (item_id,),
            )
            comment_images = cursor.fetchall()
            cursor.execute("DELETE FROM notifications WHERE item_id = %s", (item_id,))
            cursor.execute("DELETE FROM favorites WHERE item_id = %s", (item_id,))
            cursor.execute("DELETE FROM comments WHERE item_id = %s", (item_id,))
            cursor.execute(
                "UPDATE messages SET item_id = NULL WHERE item_id = %s", (item_id,)
            )
            cursor.execute("DELETE FROM orders WHERE item_id = %s", (item_id,))
            cursor.execute("DELETE FROM items WHERE id = %s", (item_id,))
        conn.commit()
        _delete_uploaded_image(item["image_path"])
        for comment_image in comment_images:
            _delete_uploaded_image(comment_image["image_path"])
        flash(
            f"管理员已删除物品「{item['title']}」及其关联订单、收藏和评论。",
            "success",
        )
    except Exception:
        conn.rollback()
        app.logger.exception("管理员删除物品失败（item_id=%s）", item_id)
        flash("删除失败，数据未做任何更改，请稍后重试。", "error")
    finally:
        conn.close()

    return redirect(url_for("admin"))


@app.route("/admin/delete_user/<int:user_id>", methods=["GET", "POST"])
@_admin_required
def admin_delete_user(user_id):
    """管理员删除无任何物品/订单关联的普通用户；管理员账号不可删除。"""
    conn = get_connection()
    try:
        conn.begin()
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, username, is_admin FROM users WHERE id = %s FOR UPDATE",
                (user_id,),
            )
            target = cursor.fetchone()
            if target is None:
                conn.rollback()
                flash("用户不存在或已被删除。", "error")
                return redirect(url_for("admin"))
            if int(target["is_admin"] or 0) == 1 or target["id"] == g.user["id"]:
                conn.rollback()
                flash("不能删除管理员账号。", "error")
                return redirect(url_for("admin"))

            cursor.execute(
                "SELECT id FROM items WHERE seller_id = %s LIMIT 1", (user_id,)
            )
            has_item = cursor.fetchone() is not None
            cursor.execute(
                "SELECT o.id FROM orders AS o JOIN items AS i ON i.id = o.item_id WHERE o.buyer_id = %s OR i.seller_id = %s LIMIT 1",
                (user_id, user_id),
            )
            has_order = cursor.fetchone() is not None
            cursor.execute(
                "SELECT id FROM favorites WHERE user_id = %s LIMIT 1", (user_id,)
            )
            has_favorite = cursor.fetchone() is not None
            cursor.execute(
                "SELECT id FROM comments WHERE user_id = %s LIMIT 1", (user_id,)
            )
            has_comment = cursor.fetchone() is not None
            cursor.execute(
                "SELECT id FROM messages WHERE sender_id = %s OR receiver_id = %s LIMIT 1",
                (user_id, user_id),
            )
            has_message = cursor.fetchone() is not None
            cursor.execute(
                "SELECT id FROM notifications WHERE user_id = %s LIMIT 1", (user_id,)
            )
            has_notification = cursor.fetchone() is not None
            cursor.execute(
                "SELECT id FROM admin_applications WHERE user_id = %s LIMIT 1",
                (user_id,),
            )
            has_application = cursor.fetchone() is not None
            if (
                has_item
                or has_order
                or has_favorite
                or has_comment
                or has_message
                or has_notification
                or has_application
            ):
                conn.rollback()
                flash(
                    "该用户仍有物品、订单、收藏、评论、私信、通知或管理员申请关联，不能删除。",
                    "error",
                )
                return redirect(url_for("admin"))

            cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        conn.commit()
        flash(f"已删除无关联数据的用户「{target['username']}」。", "success")
    except Exception:
        conn.rollback()
        app.logger.exception("管理员删除用户失败（user_id=%s）", user_id)
        flash("删除用户失败，数据未做任何更改，请稍后重试。", "error")
    finally:
        conn.close()

    return redirect(url_for("admin"))


@app.route("/change_password", methods=["GET", "POST"])
@_login_required
def change_password():
    """修改密码：校验旧密码哈希，新密码非空且两次一致后更新密码哈希。"""
    if request.method == "GET":
        return render_template("change_password.html")

    old_password = request.form.get("old_password") or ""
    new_password = request.form.get("new_password") or ""
    confirm_password = request.form.get("confirm_password") or ""
    if not old_password:
        flash("请输入旧密码。", "error")
        return redirect(url_for("change_password"))
    if not new_password:
        flash("新密码不能为空。", "error")
        return redirect(url_for("change_password"))
    if new_password != confirm_password:
        flash("两次输入的新密码不一致，请重新输入。", "error")
        return redirect(url_for("change_password"))
    if len(new_password) > PASSWORD_MAX_LENGTH:
        flash(f"新密码不能超过 {PASSWORD_MAX_LENGTH} 个字符。", "error")
        return redirect(url_for("change_password"))

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT password_hash FROM users WHERE id = %s", (g.user["id"],)
            )
            user = cursor.fetchone()
            old_password_ok = False
            if user is not None:
                try:
                    old_password_ok = check_password_hash(
                        user["password_hash"], old_password
                    )
                except ValueError:
                    old_password_ok = False
            if not old_password_ok:
                flash("旧密码不正确，请重新输入。", "error")
                return redirect(url_for("change_password"))
            try:
                cursor.execute(
                    "UPDATE users SET password_hash = %s WHERE id = %s",
                    (generate_password_hash(new_password), g.user["id"]),
                )
                conn.commit()
            except Exception:
                conn.rollback()
                app.logger.exception("修改密码失败（user_id=%s）", g.user["id"])
                flash("密码修改失败，请稍后重试。", "error")
                return redirect(url_for("change_password"))
    finally:
        conn.close()

    flash("密码修改成功，请使用新密码登录。", "success")
    return redirect(url_for("change_password"))


@app.route("/apply_admin", methods=["GET", "POST"])
@_login_required
def apply_admin():
    """普通用户申请管理员：填写理由并插入待审批申请，避免重复提交待审批申请。"""
    user_id = g.user["id"]
    if int(g.user.get("is_admin") or 0) == 1:
        flash("你已经是管理员，无需申请。", "info")
        return redirect(url_for("index"))

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            if request.method == "POST":
                reason = (request.form.get("reason") or "").strip()
                if not reason:
                    flash("请填写申请理由。", "error")
                    return redirect(url_for("apply_admin"))
                if len(reason) > 255:
                    flash("申请理由不能超过 255 个字符。", "error")
                    return redirect(url_for("apply_admin"))
                cursor.execute(
                    "SELECT id FROM admin_applications WHERE user_id = %s AND status = %s LIMIT 1",
                    (user_id, APPLICATION_STATUS_PENDING),
                )
                if cursor.fetchone() is not None:
                    flash("你已有一条待审批的管理员申请，请耐心等待，不要重复提交。", "info")
                    return redirect(url_for("apply_admin"))
                try:
                    cursor.execute(
                        "INSERT INTO admin_applications (user_id, reason, status) VALUES (%s, %s, %s)",
                        (user_id, reason, APPLICATION_STATUS_PENDING),
                    )
                    conn.commit()
                except Exception:
                    conn.rollback()
                    app.logger.exception("提交管理员申请失败（user_id=%s）", user_id)
                    flash("申请提交失败，请稍后重试。", "error")
                    return redirect(url_for("apply_admin"))
                flash("管理员申请已提交，请等待管理员审批。", "success")
                return redirect(url_for("apply_admin"))

            cursor.execute(
                "SELECT id, reason, status, created_at, reviewed_at FROM admin_applications "
                "WHERE user_id = %s AND status = %s ORDER BY created_at DESC, id DESC LIMIT 1",
                (user_id, APPLICATION_STATUS_PENDING),
            )
            pending_application = cursor.fetchone()
            cursor.execute(
                "SELECT id, reason, status, created_at, reviewed_at FROM admin_applications "
                "WHERE user_id = %s ORDER BY created_at DESC, id DESC LIMIT 1",
                (user_id,),
            )
            last_application = cursor.fetchone()
    finally:
        conn.close()

    return render_template(
        "apply_admin.html",
        pending_application=pending_application,
        last_application=last_application,
    )


@app.route("/notifications")
@_login_required
def notifications():
    """当前用户的通知列表：标题、内容、时间、是否已读与跳转链接。"""
    user_id = g.user["id"]
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, user_id, item_id, title, content, link_url, is_read, created_at "
                "FROM notifications WHERE user_id = %s ORDER BY created_at DESC, id DESC",
                (user_id,),
            )
            notification_rows = cursor.fetchall()
    finally:
        conn.close()

    unread_count = sum(
        1 for notification in notification_rows if not int(notification["is_read"] or 0)
    )
    return render_template(
        "notifications.html",
        notifications=notification_rows,
        unread_count=unread_count,
    )


def _safe_local_redirect(target):
    """仅允许站内相对路径跳转，避免开放重定向。"""
    target = (target or "").strip()
    if target.startswith("/") and not target.startswith("//"):
        return target
    return None


@app.route("/notifications/<int:notification_id>/read", methods=["POST"])
@_login_required
def read_notification(notification_id):
    """标记单条通知已读（仅本人的通知），并按 next / link_url 跳转。"""
    user_id = g.user["id"]
    link_url = None
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, link_url FROM notifications WHERE id = %s AND user_id = %s",
                (notification_id, user_id),
            )
            notification = cursor.fetchone()
            if notification is None:
                conn.rollback()
                flash("通知不存在或已被删除。", "error")
                return redirect(url_for("notifications"))
            cursor.execute(
                "UPDATE notifications SET is_read = 1 WHERE id = %s AND user_id = %s",
                (notification_id, user_id),
            )
            conn.commit()
            link_url = notification["link_url"]
    finally:
        conn.close()

    requested_next = _safe_local_redirect(request.form.get("next"))
    if requested_next:
        return redirect(requested_next)
    fallback = _safe_local_redirect(link_url)
    if fallback:
        return redirect(fallback)
    return redirect(url_for("notifications"))


@app.route("/notifications/read_all", methods=["POST"])
@_login_required
def read_all_notifications():
    """把当前用户的所有未读通知标为已读。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "UPDATE notifications SET is_read = 1 WHERE user_id = %s AND is_read = 0",
                (g.user["id"],),
            )
        conn.commit()
        flash("已将全部通知标为已读。", "success")
    except Exception:
        conn.rollback()
        app.logger.exception("全部标记通知已读失败（user_id=%s）", g.user["id"])
        flash("操作失败，请稍后重试。", "error")
    finally:
        conn.close()
    return redirect(url_for("notifications"))


@app.route("/admin/users")
@_admin_required
def admin_users():
    """管理员查看注册用户总数与用户列表。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(ADMIN_USERS_SQL)
            all_users = cursor.fetchall()
    finally:
        conn.close()
    return render_template("admin_users.html", all_users=all_users, user_count=len(all_users))


@app.route("/admin/applications")
@_admin_required
def admin_applications():
    """管理员查看普通用户的管理员申请：待审批与已处理分开列出。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT a.id, a.user_id, a.reason, a.status, a.created_at, a.reviewed_at, "
                "a.reviewer_id, u.username AS applicant_name, u.student_id, u.contact, "
                "u.credit_score, r.username AS reviewer_name "
                "FROM admin_applications AS a "
                "JOIN users AS u ON u.id = a.user_id "
                "LEFT JOIN users AS r ON r.id = a.reviewer_id "
                "ORDER BY CASE WHEN a.status = %s THEN 0 ELSE 1 END, a.created_at DESC, a.id DESC",
                (APPLICATION_STATUS_PENDING,),
            )
            applications = cursor.fetchall()
    finally:
        conn.close()

    pending_applications = [
        application
        for application in applications
        if application["status"] == APPLICATION_STATUS_PENDING
    ]
    processed_applications = [
        application
        for application in applications
        if application["status"] != APPLICATION_STATUS_PENDING
    ]
    return render_template(
        "admin_applications.html",
        pending_applications=pending_applications,
        processed_applications=processed_applications,
        total_count=len(applications),
    )


@app.route("/admin/applications/<int:application_id>/approve", methods=["POST"])
@_admin_required
def admin_approve_application(application_id):
    """管理员通过申请：users.is_admin=1，申请状态已通过。"""
    conn = get_connection()
    try:
        conn.begin()
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, user_id, status FROM admin_applications WHERE id = %s FOR UPDATE",
                (application_id,),
            )
            application = cursor.fetchone()
            if application is None:
                conn.rollback()
                flash("申请记录不存在或已被删除。", "error")
                return redirect(url_for("admin_applications"))
            if application["status"] != APPLICATION_STATUS_PENDING:
                conn.rollback()
                flash(f"该申请已处理（当前状态：{application['status']}），无需重复审批。", "info")
                return redirect(url_for("admin_applications"))

            cursor.execute(
                "SELECT username FROM users WHERE id = %s", (application["user_id"],)
            )
            applicant = cursor.fetchone()
            cursor.execute(
                "UPDATE users SET is_admin = 1 WHERE id = %s", (application["user_id"],)
            )
            cursor.execute(
                "UPDATE admin_applications SET status = %s, reviewed_at = NOW(), reviewer_id = %s "
                "WHERE id = %s AND status = %s",
                (
                    APPLICATION_STATUS_APPROVED,
                    g.user["id"],
                    application_id,
                    APPLICATION_STATUS_PENDING,
                ),
            )
        conn.commit()
        applicant_name = applicant["username"] if applicant else f"用户 #{application['user_id']}"
        flash(f"已通过「{applicant_name}」的管理员申请，该用户已成为管理员。", "success")
    except Exception:
        conn.rollback()
        app.logger.exception("审批管理员申请失败（application_id=%s）", application_id)
        flash("审批失败，请稍后重试。", "error")
    finally:
        conn.close()
    return redirect(url_for("admin_applications"))


@app.route("/admin/applications/<int:application_id>/reject", methods=["POST"])
@_admin_required
def admin_reject_application(application_id):
    """管理员拒绝申请：申请状态已拒绝，不修改用户身份。"""
    conn = get_connection()
    try:
        conn.begin()
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, user_id, status FROM admin_applications WHERE id = %s FOR UPDATE",
                (application_id,),
            )
            application = cursor.fetchone()
            if application is None:
                conn.rollback()
                flash("申请记录不存在或已被删除。", "error")
                return redirect(url_for("admin_applications"))
            if application["status"] != APPLICATION_STATUS_PENDING:
                conn.rollback()
                flash(f"该申请已处理（当前状态：{application['status']}），无需重复审批。", "info")
                return redirect(url_for("admin_applications"))
            cursor.execute(
                "UPDATE admin_applications SET status = %s, reviewed_at = NOW(), reviewer_id = %s "
                "WHERE id = %s AND status = %s",
                (
                    APPLICATION_STATUS_REJECTED,
                    g.user["id"],
                    application_id,
                    APPLICATION_STATUS_PENDING,
                ),
            )
        conn.commit()
        flash("已拒绝该管理员申请。", "success")
    except Exception:
        conn.rollback()
        app.logger.exception("拒绝管理员申请失败（application_id=%s）", application_id)
        flash("审批失败，请稍后重试。", "error")
    finally:
        conn.close()
    return redirect(url_for("admin_applications"))


@app.route("/admin/categories")
@_admin_required
def admin_categories():
    """管理员分类管理：列出全部分类及每个分类下的物品数量。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT c.id, c.name, c.description, "
                "(SELECT COUNT(*) FROM items AS i WHERE i.category_id = c.id) AS item_count "
                "FROM categories AS c ORDER BY c.id"
            )
            categories = cursor.fetchall()
    finally:
        conn.close()
    return render_template("admin_categories.html", categories=categories)


@app.route("/admin/categories/add", methods=["POST"])
@_admin_required
def admin_category_add():
    """管理员新增分类：名称不能为空且不能重复。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            try:
                name, description = _validate_category_form(request.form, cursor)
            except ValueError as exc:
                flash(str(exc), "error")
                return redirect(url_for("admin_categories"))
            try:
                cursor.execute(
                    "INSERT INTO categories (name, description) VALUES (%s, %s)",
                    (name, description),
                )
                conn.commit()
            except Exception:
                conn.rollback()
                app.logger.exception("新增分类失败（name=%s）", name)
                flash("新增分类失败，请稍后重试。", "error")
                return redirect(url_for("admin_categories"))
            flash(f"已新增分类「{name}」。", "success")
    finally:
        conn.close()
    return redirect(url_for("admin_categories"))


@app.route("/admin/categories/edit/<int:category_id>", methods=["POST"])
@_admin_required
def admin_category_edit(category_id):
    """管理员修改分类名称与描述：名称不能为空且不能与其它分类重复。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id FROM categories WHERE id = %s", (category_id,))
            if cursor.fetchone() is None:
                flash("分类不存在或已被删除。", "error")
                return redirect(url_for("admin_categories"))
            try:
                name, description = _validate_category_form(
                    request.form, cursor, exclude_id=category_id
                )
            except ValueError as exc:
                flash(str(exc), "error")
                return redirect(url_for("admin_categories"))
            try:
                cursor.execute(
                    "UPDATE categories SET name = %s, description = %s WHERE id = %s",
                    (name, description, category_id),
                )
                conn.commit()
            except Exception:
                conn.rollback()
                app.logger.exception("修改分类失败（category_id=%s）", category_id)
                flash("修改分类失败，请稍后重试。", "error")
                return redirect(url_for("admin_categories"))
            flash(f"分类已更新为「{name}」。", "success")
    finally:
        conn.close()
    return redirect(url_for("admin_categories"))


@app.route("/admin/categories/delete/<int:category_id>", methods=["POST"])
@_admin_required
def admin_category_delete(category_id):
    """管理员删除分类：仍有物品引用时拒绝删除，不级联删除物品。"""
    conn = get_connection()
    try:
        conn.begin()
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, name FROM categories WHERE id = %s FOR UPDATE", (category_id,)
            )
            category = cursor.fetchone()
            if category is None:
                conn.rollback()
                flash("分类不存在或已被删除。", "error")
                return redirect(url_for("admin_categories"))
            cursor.execute(
                "SELECT COUNT(*) AS item_count FROM items WHERE category_id = %s",
                (category_id,),
            )
            reference = cursor.fetchone()
            if reference is not None and int(reference["item_count"] or 0) > 0:
                conn.rollback()
                flash("该分类下仍有物品，不能删除", "error")
                return redirect(url_for("admin_categories"))
            cursor.execute("DELETE FROM categories WHERE id = %s", (category_id,))
        conn.commit()
        flash(f"已删除分类「{category['name']}」。", "success")
    except pymysql.err.IntegrityError:
        conn.rollback()
        flash("该分类下仍有物品，不能删除", "error")
    except Exception:
        conn.rollback()
        app.logger.exception("删除分类失败（category_id=%s）", category_id)
        flash("删除分类失败，请稍后重试。", "error")
    finally:
        conn.close()
    return redirect(url_for("admin_categories"))


@app.route("/admin/items")
@_admin_required
def admin_items():
    """管理员物品管理：列出全部物品（含已售出/历史），可修改任意物品的分类。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(ADMIN_ITEMS_SQL)
            all_items = cursor.fetchall()
            categories = _get_categories(cursor)
    finally:
        conn.close()
    return render_template(
        "admin_items.html", all_items=all_items, categories=categories
    )


@app.route("/admin/item/<int:item_id>/edit_category", methods=["POST"])
@_admin_required
def admin_item_edit_category(item_id):
    """管理员修改任意已存在物品的分类（不要求是该物品的卖家）。"""
    category_id = request.form.get("category_id", type=int)
    if category_id is None:
        flash("请选择有效的物品分类。", "error")
        return redirect(url_for("admin_items"))

    conn = get_connection()
    try:
        conn.begin()
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, title FROM items WHERE id = %s FOR UPDATE", (item_id,)
            )
            item = cursor.fetchone()
            if item is None:
                conn.rollback()
                flash("物品不存在或已被删除。", "error")
                return redirect(url_for("admin_items"))
            cursor.execute(
                "SELECT id, name FROM categories WHERE id = %s", (category_id,)
            )
            category = cursor.fetchone()
            if category is None:
                conn.rollback()
                flash("所选分类不存在，请重新选择。", "error")
                return redirect(url_for("admin_items"))
            cursor.execute(
                "UPDATE items SET category_id = %s WHERE id = %s",
                (category_id, item_id),
            )
        conn.commit()
        flash(
            f"已将物品「{item['title']}」的分类修改为「{category['name']}」。",
            "success",
        )
    except Exception:
        conn.rollback()
        app.logger.exception("管理员修改物品分类失败（item_id=%s）", item_id)
        flash("修改分类失败，请稍后重试。", "error")
    finally:
        conn.close()
    return redirect(url_for("admin_items"))


def _render_admin_announcements_page(
    form_mode="list", form_data=None, editing_announcement=None, status_code=200
):
    """渲染管理员公告页面（列表 + 新增/编辑表单），供公告管理各路由复用。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT a.id, a.title, a.content, a.is_active, a.created_by, "
                "a.created_at, a.updated_at, u.username AS creator_name "
                "FROM announcements AS a JOIN users AS u ON u.id = a.created_by "
                "ORDER BY a.created_at DESC, a.id DESC"
            )
            announcement_rows = cursor.fetchall()
    finally:
        conn.close()

    active_count = sum(
        1 for announcement in announcement_rows if int(announcement["is_active"] or 0) == 1
    )
    return (
        render_template(
            "admin_announcements.html",
            announcements=announcement_rows,
            active_count=active_count,
            hidden_count=len(announcement_rows) - active_count,
            form_mode=form_mode,
            form_data=form_data or {},
            editing_announcement=editing_announcement,
        ),
        status_code,
    )


@app.route("/admin/announcements")
@_admin_required
def admin_announcements():
    """管理员公告列表：显示全部公告及状态、创建人、创建/更新时间。"""
    return _render_admin_announcements_page()


@app.route("/admin/announcements/add", methods=["GET", "POST"])
@_admin_required
def admin_announcement_add():
    """管理员新增公告：标题和内容不能为空，created_by 取当前登录管理员。"""
    if request.method == "GET":
        return _render_admin_announcements_page(
            form_mode="add",
            form_data={"title": "", "content": "", "is_active": 1},
        )

    try:
        title, content, is_active = _validate_announcement_form(request.form)
    except ValueError as exc:
        flash(str(exc), "error")
        return _render_admin_announcements_page(
            form_mode="add", form_data=request.form, status_code=400
        )
    if is_active is None:
        is_active = 1

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            try:
                cursor.execute(
                    "INSERT INTO announcements (title, content, is_active, created_by) "
                    "VALUES (%s, %s, %s, %s)",
                    (title, content, is_active, session["user_id"]),
                )
                conn.commit()
            except Exception:
                conn.rollback()
                app.logger.exception("新增公告失败（title=%s）", title)
                flash("新增公告失败，请稍后重试。", "error")
                return _render_admin_announcements_page(
                    form_mode="add", form_data=request.form, status_code=500
                )
    finally:
        conn.close()
    flash(f"公告「{title}」已新增。", "success")
    return redirect(url_for("admin_announcements"))


@app.route("/admin/announcements/edit/<int:announcement_id>", methods=["GET", "POST"])
@_admin_required
def admin_announcement_edit(announcement_id):
    """管理员编辑公告标题、内容与发布/隐藏状态。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, title, content, is_active, created_by, created_at, updated_at "
                "FROM announcements WHERE id = %s",
                (announcement_id,),
            )
            existing = cursor.fetchone()
            if existing is None:
                flash("公告不存在或已被删除。", "error")
                return redirect(url_for("admin_announcements"))

            if request.method == "GET":
                return _render_admin_announcements_page(
                    form_mode="edit",
                    editing_announcement=existing,
                    form_data={
                        "title": existing["title"],
                        "content": existing["content"],
                        "is_active": int(existing["is_active"] or 0),
                    },
                )

            try:
                title, content, is_active = _validate_announcement_form(request.form)
            except ValueError as exc:
                flash(str(exc), "error")
                return _render_admin_announcements_page(
                    form_mode="edit",
                    editing_announcement=existing,
                    form_data=request.form,
                    status_code=400,
                )
            if is_active is None:
                is_active = int(existing["is_active"] or 0)
            try:
                cursor.execute(
                    "UPDATE announcements SET title = %s, content = %s, is_active = %s "
                    "WHERE id = %s",
                    (title, content, is_active, announcement_id),
                )
                conn.commit()
            except Exception:
                conn.rollback()
                app.logger.exception("修改公告失败（announcement_id=%s）", announcement_id)
                flash("修改公告失败，请稍后重试。", "error")
                return _render_admin_announcements_page(
                    form_mode="edit",
                    editing_announcement=existing,
                    form_data=request.form,
                    status_code=500,
                )
    finally:
        conn.close()
    flash(f"公告「{title}」已更新。", "success")
    return redirect(url_for("admin_announcements"))


@app.route("/admin/announcements/delete/<int:announcement_id>", methods=["POST"])
@_admin_required
def admin_announcement_delete(announcement_id):
    """管理员删除公告。"""
    conn = get_connection()
    try:
        conn.begin()
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, title FROM announcements WHERE id = %s FOR UPDATE",
                (announcement_id,),
            )
            announcement = cursor.fetchone()
            if announcement is None:
                conn.rollback()
                flash("公告不存在或已被删除。", "error")
                return redirect(url_for("admin_announcements"))
            cursor.execute(
                "DELETE FROM announcements WHERE id = %s", (announcement_id,)
            )
        conn.commit()
        flash(f"公告「{announcement['title']}」已删除。", "success")
    except Exception:
        conn.rollback()
        app.logger.exception("删除公告失败（announcement_id=%s）", announcement_id)
        flash("删除公告失败，请稍后重试。", "error")
    finally:
        conn.close()
    return redirect(url_for("admin_announcements"))


@app.route("/admin/announcements/toggle/<int:announcement_id>", methods=["POST"])
@_admin_required
def admin_announcement_toggle(announcement_id):
    """管理员切换公告的发布/隐藏状态（is_active 1 <-> 0）。"""
    conn = get_connection()
    try:
        conn.begin()
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, title, is_active FROM announcements WHERE id = %s FOR UPDATE",
                (announcement_id,),
            )
            announcement = cursor.fetchone()
            if announcement is None:
                conn.rollback()
                flash("公告不存在或已被删除。", "error")
                return redirect(url_for("admin_announcements"))
            new_active = 0 if int(announcement["is_active"] or 0) == 1 else 1
            cursor.execute(
                "UPDATE announcements SET is_active = %s WHERE id = %s",
                (new_active, announcement_id),
            )
        conn.commit()
        status_text = "发布" if new_active == 1 else "隐藏"
        flash(f"公告「{announcement['title']}」已{status_text}。", "success")
    except Exception:
        conn.rollback()
        app.logger.exception("切换公告状态失败（announcement_id=%s）", announcement_id)
        flash("切换公告状态失败，请稍后重试。", "error")
    finally:
        conn.close()
    return redirect(url_for("admin_announcements"))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
