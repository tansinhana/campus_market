"""集中迭代升级的端到端验证脚本（使用 Flask test_client + 真实 MySQL）。

脚本会创建带唯一后缀的临时用户、物品、分类等数据，验证完成后在 finally 中清理，
不会删除或修改项目原有的业务数据（仅按要求让惰性过期逻辑处理原有待付款订单）。

运行：python -X utf8 tests/verify_iteration.py
"""

import base64
import io
import os
import re
import sys
import uuid

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from werkzeug.security import check_password_hash, generate_password_hash  # noqa: E402

from app import app  # noqa: E402
from db import get_connection  # noqa: E402


app.config.update(TESTING=True)
TAG = uuid.uuid4().hex[:8]
PASSWORD = "TestPass123"
NEW_PASSWORD = "NewPass456"
PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print(f"  [PASS] {message}")


def query(sql, params=()):
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall() if cursor.description else None
        conn.commit()
        return rows
    finally:
        conn.close()


def one(sql, params=()):
    rows = query(sql, params)
    return rows[0] if rows else None


def scalar(sql, params=()):
    row = one(sql, params)
    return next(iter(row.values())) if row else None


def login(username, password):
    client = app.test_client()
    response = client.post(
        "/login", data={"username": username, "password": password}
    )
    assert response.status_code == 302, f"login failed for {username}: {response.status_code}"
    return client


def html_of(response):
    return response.get_data(as_text=True)


def wallet_totals(client):
    html = html_of(client.get("/wallet"))
    expense = re.search(
        r'<span class="summary-label">买家总支出</span>.*?<small class="currency">¥</small>([\d.]+)',
        html,
        re.S,
    )
    income = re.search(
        r'<span class="summary-label">卖家总收入</span>.*?<small class="currency">¥</small>([\d.]+)',
        html,
        re.S,
    )
    assert expense and income, "wallet summary not found"
    return expense.group(1), income.group(1)


def main():
    created_user_ids = []
    created_item_ids = []
    created_category_ids = []
    comment_image_paths = []
    suffix_names = []

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id FROM categories ORDER BY id LIMIT 1")
            category_id = cursor.fetchone()["id"]

            def add_user(key, is_admin=0, credit=95):
                username = f"verify_{key}_{TAG}"
                cursor.execute(
                    "INSERT INTO users (username, student_id, contact, credit_score, password_hash, is_admin) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (
                        username,
                        f"S{TAG}{key[:2]}",
                        f"wx_{TAG}_{key}",
                        credit,
                        generate_password_hash(PASSWORD),
                        is_admin,
                    ),
                )
                created_user_ids.append(cursor.lastrowid)
                return cursor.lastrowid, username

            seller_id, seller_name = add_user("seller")
            buyer_a_id, buyer_a_name = add_user("buyera")
            buyer_b_id, buyer_b_name = add_user("buyerb")
            fan_id, fan_name = add_user("fan")
            outsider_id, outsider_name = add_user("outsider")
            applicant_a_id, applicant_a_name = add_user("applicanta", credit=88)
            applicant_b_id, applicant_b_name = add_user("applicantb", credit=77)

            cursor.execute(
                "SELECT id, username, password_hash FROM users WHERE username = %s AND is_admin = 1",
                ("admin",),
            )
            admin = cursor.fetchone()
            if admin is not None and check_password_hash(admin["password_hash"], "123456"):
                admin_id, admin_name, admin_password = admin["id"], admin["username"], "123456"
            else:
                admin_id, admin_name = add_user("admin", is_admin=1, credit=100)
                admin_password = PASSWORD

            def add_item(key, price, stock=1, status="在售"):
                title = f"验证物品_{key}_{TAG}"
                cursor.execute(
                    "INSERT INTO items (title, category_id, seller_id, price, stock, item_condition, status, image_path) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (title, category_id, seller_id, price, stock, "九成新", status, None),
                )
                created_item_ids.append(cursor.lastrowid)
                suffix_names.append(title)
                return cursor.lastrowid, title

            item1_id, item1_title = add_item("buy", "12.34", 1)
            item2_id, item2_title = add_item("reject", "23.45", 1)
            item3_id, item3_title = add_item("expire", "34.56", 2)
            item4_id, item4_title = add_item("notify", "45.67", 3)
            item5_id, item5_title = add_item("delete", "56.78", 2)
        conn.commit()
    except Exception:
        conn.rollback()
        conn.close()
        raise
    conn.close()

    try:
        seller = login(seller_name, PASSWORD)
        buyer_a = login(buyer_a_name, PASSWORD)
        buyer_b = login(buyer_b_name, PASSWORD)
        fan = login(fan_name, PASSWORD)
        outsider = login(outsider_name, PASSWORD)
        applicant_a = login(applicant_a_name, PASSWORD)
        applicant_b = login(applicant_b_name, PASSWORD)
        admin_client = login(admin_name, admin_password)

        print("== 1. 登录 / 注册 / 基础页面 ==")
        guest = app.test_client()
        for path in ["/", "/login", "/register", f"/item/{item4_id}"]:
            response = guest.get(path)
            check(response.status_code == 200, f"GET {path} 返回 200")
        response = guest.get(f"/item/{item4_id}")
        html = html_of(response)
        check(
            f'action="/order/{item4_id}"' in html and f'action="/buy/{item4_id}"' in html,
            "详情页同时提供“下单”和“购买”入口",
        )

        print("== 2. 两人同时对同一物品下单（不扣库存） ==")
        response = buyer_a.post(f"/order/{item1_id}")
        check(response.status_code == 302 and f"/checkout/" in response.headers["Location"], "POST /order 跳转收银台")
        order_a_id = int(response.headers["Location"].rstrip("/").split("/")[-1])
        response = buyer_b.post(f"/buy/{item1_id}")
        check(response.status_code == 302 and "/checkout/" in response.headers["Location"], "购买入口进入收银台")
        order_b_id = int(response.headers["Location"].rstrip("/").split("/")[-1])
        item = one("SELECT stock, status FROM items WHERE id = %s", (item1_id,))
        check(item["stock"] == 1 and item["status"] == "在售", "两人下单后均不扣库存、不改变物品状态")
        for oid in (order_a_id, order_b_id):
            order = one(
                "SELECT order_status, seller_confirmed, expires_at, NOW() AS now_time, "
                "TIMESTAMPDIFF(SECOND, NOW(), expires_at) AS seconds_left FROM orders WHERE id = %s",
                (oid,),
            )
            check(
                order["order_status"] == "待付款"
                and int(order["seller_confirmed"]) == 0
                and 19 * 60 <= int(order["seconds_left"]) <= 20 * 60 + 5,
                f"订单 #{oid} 为待付款且 expires_at 约为 20 分钟后",
            )

        print("== 3. 支付：先付款者成功进入待卖家确认，后付款者失效 ==")
        response = buyer_a.post(f"/checkout/{order_a_id}/complete", follow_redirects=True)
        check(response.status_code == 200, "买家 A 支付提交成功")
        order_a = one("SELECT order_status, seller_confirmed FROM orders WHERE id = %s", (order_a_id,))
        item = one("SELECT stock, status FROM items WHERE id = %s", (item1_id,))
        check(order_a["order_status"] == "待卖家确认" and int(order_a["seller_confirmed"]) == 0, "先付款订单进入待卖家确认，seller_confirmed=0")
        check(item["stock"] == 0 and item["status"] == "已售出", "支付成功后库存扣为 0 且物品变为已售出")
        check(
            one("SELECT order_status FROM orders WHERE id = %s", (order_b_id,))["order_status"] == "待付款",
            "后付款者的待付款订单此时未被改动",
        )
        response = buyer_b.post(f"/checkout/{order_b_id}/complete", follow_redirects=True)
        html = html_of(response)
        check("已失效" in html and ("库存不足" in html or "买走" in html), "后付款者提交支付时提示库存不足/已被买走")
        order_b = one("SELECT order_status FROM orders WHERE id = %s", (order_b_id,))
        check(order_b["order_status"] == "已失效", "后付款者订单被置为已失效")
        item = one("SELECT stock, status FROM items WHERE id = %s", (item1_id,))
        check(item["stock"] == 0 and item["status"] == "已售出", "后付款失败不会重复扣库存")
        response = buyer_b.post(f"/checkout/{order_b_id}/complete", follow_redirects=True)
        check("已失效" in html_of(response), "已失效订单不能再次付款")

        print("== 4. 卖家确认 / 拒绝与收支统计 ==")
        expense, income = wallet_totals(buyer_a)
        check(expense == "0.00", "待卖家确认订单不计入买家支出")
        expense, income = wallet_totals(seller)
        check(income == "0.00", "待卖家确认订单不计入卖家收入")
        seller_orders_html = html_of(seller.get("/orders"))
        check(
            "待卖家确认" in seller_orders_html
            and buyer_a_name in seller_orders_html
            and item1_title in seller_orders_html
            and "12.34" in seller_orders_html
            and "确认成交" in seller_orders_html
            and "拒绝" in seller_orders_html,
            "卖家订单页展示待我确认订单的买家昵称、物品、金额、时间和确认/拒绝按钮",
        )
        buyer_orders_html = html_of(buyer_a.get("/orders"))
        check(
            f"/checkout/{order_a_id}" not in buyer_orders_html or "待卖家确认" in buyer_orders_html,
            "买家订单页展示订单状态",
        )

        # 非卖家不能确认 / 拒绝
        response = outsider.post(f"/seller/order/{order_a_id}/approve", follow_redirects=True)
        check(
            one("SELECT order_status FROM orders WHERE id = %s", (order_a_id,))["order_status"] == "待卖家确认",
            "非物品卖家不能确认订单",
        )
        response = outsider.post(f"/seller/order/{order_a_id}/reject", follow_redirects=True)
        check(
            one("SELECT order_status FROM orders WHERE id = %s", (order_a_id,))["order_status"] == "待卖家确认",
            "非物品卖家不能拒绝订单",
        )

        # 卖家拒绝 item2 的订单：库存恢复、已售出→在售
        response = buyer_a.post(f"/order/{item2_id}")
        order_r_id = int(response.headers["Location"].rstrip("/").split("/")[-1])
        buyer_a.post(f"/checkout/{order_r_id}/complete", follow_redirects=True)
        item = one("SELECT stock, status FROM items WHERE id = %s", (item2_id,))
        check(item["stock"] == 0 and item["status"] == "已售出", "item2 付款后库存为 0、已售出")
        check(
            one("SELECT order_status FROM orders WHERE id = %s", (order_r_id,))["order_status"] == "待卖家确认",
            "item2 订单进入待卖家确认（等待拒绝）",
        )
        response = seller.post(f"/seller/order/{order_r_id}/reject", follow_redirects=True)
        order_r = one("SELECT order_status, seller_confirmed FROM orders WHERE id = %s", (order_r_id,))
        item = one("SELECT stock, status FROM items WHERE id = %s", (item2_id,))
        check(order_r["order_status"] == "已拒绝" and int(order_r["seller_confirmed"]) == 0, "卖家拒绝后订单变为已拒绝")
        check(item["stock"] == 1 and item["status"] == "在售", "卖家拒绝后库存恢复 1 件且物品改回在售")
        expense, _ = wallet_totals(buyer_a)
        _, income = wallet_totals(seller)
        check(expense == "0.00" and income == "0.00", "已拒绝订单不计入收支")

        # 卖家确认 item1 的订单
        response = seller.post(f"/seller/order/{order_a_id}/approve", follow_redirects=True)
        order_a = one("SELECT order_status, seller_confirmed FROM orders WHERE id = %s", (order_a_id,))
        check(order_a["order_status"] == "交易成功" and int(order_a["seller_confirmed"]) == 1, "卖家确认后订单变交易成功且 seller_confirmed=1")
        expense, _ = wallet_totals(buyer_a)
        _, income = wallet_totals(seller)
        check(expense == "12.34", f"确认后买家总支出仅统计成功订单（实际 {expense}）")
        check(income == "12.34", f"确认后卖家总收入仅统计成功订单（实际 {income}）")
        wallet_html = html_of(buyer_a.get("/wallet"))
        check("交易成功" in wallet_html and "已拒绝" in wallet_html and "不计入" in wallet_html, "钱包明细列出全部状态并标明是否计入收支")
        response = seller.post(f"/seller/order/{order_a_id}/approve", follow_redirects=True)
        check(
            one("SELECT order_status FROM orders WHERE id = %s", (order_a_id,))["order_status"] == "交易成功",
            "已确认订单不能重复确认",
        )

        print("== 5. 20 分钟惰性过期（首页 / 详情页 / 订单页 / 收银台 / 支付提交 / 钱包） ==")
        response = buyer_a.post(f"/order/{item3_id}")
        order_e_id = int(response.headers["Location"].rstrip("/").split("/")[-1])

        def make_expired():
            query(
                "UPDATE orders SET order_status = %s, expires_at = DATE_SUB(NOW(), INTERVAL 1 MINUTE) WHERE id = %s",
                ("待付款", order_e_id),
            )

        def status_of_expiring():
            return one("SELECT order_status FROM orders WHERE id = %s", (order_e_id,))["order_status"]

        expiry_routes = [
            ("首页 GET /", lambda: guest.get("/")),
            ("详情页 GET /item", lambda: guest.get(f"/item/{item3_id}")),
            ("订单页 GET /orders", lambda: buyer_a.get("/orders")),
            ("收银台 GET /checkout", lambda: buyer_a.get(f"/checkout/{order_e_id}")),
            ("钱包页 GET /wallet", lambda: buyer_a.get("/wallet")),
            ("支付提交 POST /complete", lambda: buyer_a.post(f"/checkout/{order_e_id}/complete")),
        ]
        for label, action in expiry_routes:
            make_expired()
            action()
            check(status_of_expiring() == "已失效", f"{label} 读取前触发惰性过期")
        item = one("SELECT stock, status FROM items WHERE id = %s", (item3_id,))
        check(item["stock"] == 2 and item["status"] == "在售", "过期订单不扣库存、不改变物品状态")
        checkout_html = html_of(buyer_a.get(f"/checkout/{order_e_id}"))
        check("订单已失效" in checkout_html and "我已完成模拟支付" not in checkout_html, "已失效订单收银台提示失效且不再显示付款按钮")
        check("已失效" in html_of(buyer_a.get("/orders")), "订单页展示已失效状态")

        # 待付款订单可继续付款：重新下一单并确认收银台、订单页入口可用
        response = buyer_a.post(f"/order/{item4_id}")
        order_pending_id = int(response.headers["Location"].rstrip("/").split("/")[-1])
        pending_orders_html = html_of(buyer_a.get("/orders"))
        check(f"/checkout/{order_pending_id}" in pending_orders_html and "继续付款" in pending_orders_html, "待付款订单展示过期提示和继续付款入口")
        checkout_html = html_of(buyer_a.get(f"/checkout/{order_pending_id}"))
        check("我已完成模拟支付" in checkout_html and "支付截止时间" in checkout_html, "待付款订单收银台显示付款按钮与截止时间")

        print("== 6. 首页已售出折叠 / 搜索分类区分 / 已售出不支持下单 ==")
        index_html = html_of(guest.get("/"))
        check('<details class="sold-fold">' in index_html and "已售出 / 历史商品" in index_html, "首页存在已售出/历史商品折叠区域")
        before_fold, after_fold = index_html.split('<details class="sold-fold">', 1)
        check(item4_title in before_fold and item1_title not in before_fold, "首页主列表只展示在售且有库存的物品")
        check(item1_title in after_fold and "不可购买" in after_fold, "已售出物品折叠到历史区并标明不可购买")
        search_html = html_of(guest.get(f"/?keyword={item1_title}"))
        if '<details class="sold-fold">' in search_html:
            before_s, after_s = search_html.split('<details class="sold-fold">', 1)
            sold_href = f'href="/item/{item1_id}"'
            check(sold_href not in before_s and sold_href in after_s, "搜索时在售与已售商品清晰区分")
            check("没有找到符合条件的在售物品" in before_s, "搜索已售物品时在售区给出明确空状态")
        detail_html = html_of(guest.get(f"/item/{item1_id}"))
        check("该物品已售出或库存不足" in detail_html and "不可购买" in detail_html and "disabled" in detail_html, "已售出详情页购买/下单按钮禁用并提示不可购买")
        orders_before = scalar("SELECT COUNT(*) FROM orders WHERE item_id = %s", (item1_id,))
        response = buyer_a.post(f"/order/{item1_id}", follow_redirects=True)
        check("已售出或库存不足" in html_of(response), "已售出物品不能再下单")
        response = buyer_a.post(f"/buy/{item1_id}", follow_redirects=True)
        check("已售出或库存不足" in html_of(response), "已售出物品不能通过购买入口下单")
        check(scalar("SELECT COUNT(*) FROM orders WHERE item_id = %s", (item1_id,)) == orders_before, "已售出物品下单失败不会生成订单")

        print("== 7. 收藏用户新评论通知 ==")
        response = fan.post(f"/favorite/{item4_id}")
        response = buyer_a.post(f"/favorite/{item4_id}")
        check(scalar("SELECT COUNT(*) FROM favorites WHERE item_id = %s", (item4_id,)) == 2, "fan 与 buyerA 收藏 item4")
        notifications_before = scalar("SELECT COUNT(*) FROM notifications WHERE item_id = %s", (item4_id,))
        response = fan.post(
            f"/item/{item4_id}/comment",
            data={"content": f"新评论通知测试_{TAG}"},
            follow_redirects=True,
        )
        check(response.status_code == 200, "收藏者 fan 成功发表评论")
        new_notifications = query(
            "SELECT * FROM notifications WHERE item_id = %s AND title = %s",
            (item4_id, "你关注的商品有新评论"),
        )
        check(len(new_notifications) == 1 and new_notifications[0]["user_id"] == buyer_a_id, "仅收藏物品且非评论者本人的 buyerA 收到一条通知（评论者/未收藏者不收到）")
        notification = new_notifications[0]
        check(
            notification["title"] == "你关注的商品有新评论"
            and notification["content"] == f"你收藏的商品「{item4_title}」有新评论"
            and notification["link_url"] == f"/item/{item4_id}"
            and int(notification["is_read"]) == 0,
            "通知标题、内容、链接和未读状态符合要求",
        )
        buyer_a_html = html_of(buyer_a.get("/notifications"))
        check(
            "你关注的商品有新评论" in buyer_a_html
            and f"你收藏的商品「{item4_title}」有新评论" in buyer_a_html
            and "通知(1)" in buyer_a_html
            and "全部标为已读" in buyer_a_html,
            "通知页展示标题内容、导航显示未读数且提供全部已读按钮",
        )
        buyer_b_html = html_of(buyer_b.get("/notifications"))
        check("暂时没有通知" in buyer_b_html and "通知(1)" not in buyer_b_html, "未收藏用户通知页无此通知且不显示未读数")
        response = buyer_b.post(f"/notifications/{notification['id']}/read", follow_redirects=True)
        check(int(one("SELECT is_read FROM notifications WHERE id = %s", (notification["id"],))["is_read"]) == 0, "不能把别人的通知标为已读")
        response = buyer_a.post(f"/notifications/{notification['id']}/read")
        check(response.status_code == 302 and response.headers["Location"] == f"/item/{item4_id}", "单条通知标为已读后跳转 link_url")
        check(int(one("SELECT is_read FROM notifications WHERE id = %s", (notification["id"],))["is_read"]) == 1, "单条通知 is_read 更新为 1")
        check("通知(1)" not in html_of(buyer_a.get("/notifications")), "已读后导航未读数消失")

        # 第二个用户评论：通知两位收藏者；测试全部已读与跨用户保护
        outsider.post(f"/item/{item4_id}/comment", data={"content": f"第二条评论_{TAG}"})
        unread_buyer_a = scalar("SELECT COUNT(*) FROM notifications WHERE user_id = %s AND is_read = 0", (buyer_a_id,))
        unread_fan = scalar("SELECT COUNT(*) FROM notifications WHERE user_id = %s AND is_read = 0", (fan_id,))
        check(unread_buyer_a == 1 and unread_fan == 1, "未收藏的 outsider 评论后，两位收藏者各收到一条未读通知")
        fan_notification = one("SELECT id FROM notifications WHERE user_id = %s AND is_read = 0 ORDER BY id DESC LIMIT 1", (fan_id,))
        buyer_b.post(f"/notifications/{fan_notification['id']}/read")
        check(int(one("SELECT is_read FROM notifications WHERE id = %s", (fan_notification["id"],))["is_read"]) == 0, "其他用户不能标记该通知已读")
        response = fan.post(f"/notifications/{fan_notification['id']}/read", data={"next": "/notifications"})
        check(response.status_code == 302 and response.headers["Location"] == "/notifications", "仅标为已读后留在通知页")
        check(int(one("SELECT is_read FROM notifications WHERE id = %s", (fan_notification["id"],))["is_read"]) == 1, "fan 本人可以标记通知已读")
        buyer_a.post("/notifications/read_all")
        check(scalar("SELECT COUNT(*) FROM notifications WHERE user_id = %s AND is_read = 0", (buyer_a_id,)) == 0, "全部已读把 buyerA 的未读清零")
        check("全部标为已读" not in html_of(buyer_a.get("/notifications")), "全部已读后不再显示全部已读按钮")

        # 已售出物品有新评论不通知
        outsider.post(f"/item/{item1_id}/comment", data={"content": f"已售出评论_{TAG}"})
        check(scalar("SELECT COUNT(*) FROM notifications WHERE item_id = %s", (item1_id,)) == 0, "已售出/库存为 0 的物品有新评论不发送通知")

        print("== 8. 评论带图片 ==")
        comments_before = scalar("SELECT COUNT(*) FROM comments WHERE item_id = %s", (item4_id,))
        response = buyer_b.post(
            f"/item/{item4_id}/comment",
            data={"content": "", "image": (io.BytesIO(PNG_1PX), "评论图片.PNG")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        check(response.status_code == 200, "只上传图片（内容为空）也能发表评论")
        image_comment = one(
            "SELECT id, content, image_path FROM comments WHERE item_id = %s AND user_id = %s ORDER BY id DESC LIMIT 1",
            (item4_id, buyer_b_id),
        )
        check(image_comment is not None and image_comment["content"] == "", "图片评论已写入 comments 表且 content 为空")
        image_path = image_comment["image_path"] or ""
        check(image_path.startswith("uploads/comments/") and image_path.lower().endswith(".png"), "评论图片保存为 uploads/comments/ 下的 png 相对路径")
        image_abs = os.path.join(app.static_folder, image_path.replace("/", os.sep))
        comment_image_paths.append(image_abs)
        check(os.path.isfile(image_abs), "评论图片文件确实写入 static/uploads/comments/")
        detail_html = html_of(buyer_a.get(f"/item/{item4_id}"))
        check(f'<img class="comment-image" src="/static/{image_path}"' in detail_html, "详情页展示评论图片缩略图")
        check('enctype="multipart/form-data"' in detail_html, "详情页评论表单使用 multipart/form-data")

        response = buyer_b.post(
            f"/item/{item4_id}/comment",
            data={"content": f"非法扩展名评论_{TAG}", "image": (io.BytesIO(b"not an image"), "note.txt")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        check("仅支持 jpg、jpeg、png、webp" in html_of(response), "非 jpg/jpeg/png/webp 图片被拒绝")
        check(scalar("SELECT COUNT(*) FROM comments WHERE item_id = %s", (item4_id,)) == comments_before + 1, "非法图片不会插入评论")
        response = buyer_b.post(f"/item/{item4_id}/comment", data={"content": "   "}, follow_redirects=True)
        check("评论内容和图片至少填写一项" in html_of(response), "评论内容和图片均为空时被拒绝")
        check(scalar("SELECT COUNT(*) FROM comments WHERE item_id = %s", (item4_id,)) == comments_before + 1, "空评论不会插入")
        response = buyer_b.post(
            f"/item/{item4_id}/comment",
            data={"content": f"评论带图_{TAG}", "image": (io.BytesIO(PNG_1PX), "pic.png")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        with_image = one("SELECT image_path FROM comments WHERE item_id = %s AND content = %s", (item4_id, f"评论带图_{TAG}"))
        check(with_image is not None and with_image["image_path"], "带文字与图片的评论同时保存成功")
        comment_image_paths.append(os.path.join(app.static_folder, with_image["image_path"].replace("/", os.sep)))

        print("== 9. 修改密码 ==")
        old_hash = one("SELECT password_hash FROM users WHERE id = %s", (buyer_b_id,))["password_hash"]
        response = buyer_b.post(
            "/change_password",
            data={"old_password": "WrongOld123", "new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD},
            follow_redirects=True,
        )
        check("旧密码不正确" in html_of(response), "旧密码哈希校验失败时拒绝修改")
        check(one("SELECT password_hash FROM users WHERE id = %s", (buyer_b_id,))["password_hash"] == old_hash, "旧密码错误时密码哈希保持不变")
        response = buyer_b.post(
            "/change_password",
            data={"old_password": PASSWORD, "new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD + "x"},
            follow_redirects=True,
        )
        check("两次输入的新密码不一致" in html_of(response), "两次新密码不一致时拒绝修改")
        response = buyer_b.post(
            "/change_password",
            data={"old_password": PASSWORD, "new_password": "", "confirm_password": ""},
            follow_redirects=True,
        )
        check("新密码不能为空" in html_of(response), "新密码为空时拒绝修改")
        response = buyer_b.get("/change_password")
        check(response.status_code == 200 and "旧密码" in html_of(response) and "修改密码" in html_of(response), "修改密码页面可访问且导航有入口")
        response = buyer_b.post(
            "/change_password",
            data={"old_password": PASSWORD, "new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD},
            follow_redirects=True,
        )
        check("密码修改成功" in html_of(response), "旧密码正确且两次新密码一致时修改成功")
        new_hash = one("SELECT password_hash FROM users WHERE id = %s", (buyer_b_id,))["password_hash"]
        check(new_hash != old_hash and check_password_hash(new_hash, NEW_PASSWORD) and not check_password_hash(new_hash, PASSWORD), "密码哈希已更新且为新密码的哈希")
        failed_client = app.test_client()
        response = failed_client.post("/login", data={"username": buyer_b_name, "password": PASSWORD})
        check(response.status_code == 200 and "用户名或密码错误" in html_of(response), "修改后旧密码不能再登录")
        buyer_b_new = login(buyer_b_name, NEW_PASSWORD)
        check(buyer_b_new.get("/orders").status_code == 200, "修改后新密码可以正常登录")

        print("== 10. 普通用户申请管理员与管理员审批 ==")
        response = applicant_a.get("/apply_admin")
        apply_html = html_of(response)
        check(response.status_code == 200 and "申请管理员" in apply_html and "申请理由" in apply_html, "普通用户可以访问申请管理员页面，导航显示申请管理员")
        response = applicant_a.post("/apply_admin", data={"reason": f"希望协助维护集市_{TAG}"}, follow_redirects=True)
        check("管理员申请已提交" in html_of(response) and "审批中" in html_of(response), "提交申请后提示成功且导航显示审批中")
        check(scalar("SELECT COUNT(*) FROM admin_applications WHERE user_id = %s AND status = %s", (applicant_a_id, "待审批")) == 1, "admin_applications 插入一条待审批申请")
        response = applicant_a.post("/apply_admin", data={"reason": "重复提交"}, follow_redirects=True)
        check("已有一条待审批" in html_of(response), "重复提交待审批申请被阻止")
        check(scalar("SELECT COUNT(*) FROM admin_applications WHERE user_id = %s", (applicant_a_id,)) == 1, "待审批申请不会重复插入")
        applicant_b.post("/apply_admin", data={"reason": f"想帮忙审核物品_{TAG}"}, follow_redirects=True)
        app_a = one("SELECT * FROM admin_applications WHERE user_id = %s ORDER BY id DESC LIMIT 1", (applicant_a_id,))
        app_b = one("SELECT * FROM admin_applications WHERE user_id = %s ORDER BY id DESC LIMIT 1", (applicant_b_id,))
        check(app_a["status"] == "待审批" and app_b["status"] == "待审批", "两位申请人的申请状态均为待审批")

        response = applicant_a.get("/admin/users")
        check(response.status_code == 302, "普通用户不能访问 /admin/users")
        response = applicant_a.post(f"/admin/applications/{app_a['id']}/approve")
        check(response.status_code == 302 and one("SELECT status FROM admin_applications WHERE id = %s", (app_a["id"],))["status"] == "待审批", "普通用户不能审批管理员申请")
        check(int(one("SELECT is_admin FROM users WHERE id = %s", (applicant_a_id,))["is_admin"]) == 0, "普通用户审批尝试不会获得管理员权限")

        response = admin_client.get("/admin/applications")
        applications_html = html_of(response)
        check(
            response.status_code == 200
            and applicant_a_name in applications_html
            and applicant_b_name in applications_html
            and f"希望协助维护集市_{TAG}" in applications_html
            and "通过" in applications_html and "拒绝" in applications_html,
            "管理员申请页列出待审批申请的申请人、理由、时间及通过/拒绝操作",
        )
        response = admin_client.post(f"/admin/applications/{app_a['id']}/approve", follow_redirects=True)
        check("已通过" in html_of(response) and applicant_a_name in html_of(response), "管理员通过申请")
        app_a_after = one("SELECT * FROM admin_applications WHERE id = %s", (app_a["id"],))
        check(
            app_a_after["status"] == "已通过"
            and app_a_after["reviewed_at"] is not None
            and app_a_after["reviewer_id"] == admin_id
            and int(one("SELECT is_admin FROM users WHERE id = %s", (applicant_a_id,))["is_admin"]) == 1,
            "申请状态已通过、记录审批人与时间，且 users.is_admin=1",
        )
        response = applicant_a.get("/admin/users")
        check(response.status_code == 200 and "用户列表" in html_of(response), "申请通过后用户自动获得管理员权限并可访问后台")
        check("管理后台" in html_of(applicant_a.get("/")), "新管理员导航显示管理后台")
        response = admin_client.post(f"/admin/applications/{app_a['id']}/approve", follow_redirects=True)
        check("已处理" in html_of(response), "已处理申请不能重复审批")

        admin_client.post(f"/admin/applications/{app_b['id']}/reject", follow_redirects=True)
        app_b_after = one("SELECT * FROM admin_applications WHERE id = %s", (app_b["id"],))
        check(
            app_b_after["status"] == "已拒绝"
            and app_b_after["reviewed_at"] is not None
            and app_b_after["reviewer_id"] == admin_id
            and int(one("SELECT is_admin FROM users WHERE id = %s", (applicant_b_id,))["is_admin"]) == 0,
            "管理员拒绝申请：状态已拒绝且用户仍为普通用户",
        )
        response = applicant_b.get("/apply_admin")
        apply_after_reject = html_of(response)
        check(
            "已拒绝" in apply_after_reject
            and "nav-link is-pending" not in apply_after_reject
            and ">申请管理员</a>" in apply_after_reject,
            "被拒绝后可重新申请，导航恢复显示申请管理员",
        )

        print("== 11. 管理员查看用户列表 ==")
        response = admin_client.get("/admin/users")
        users_html = html_of(response)
        total_users = scalar("SELECT COUNT(*) FROM users")
        check(response.status_code == 200 and "注册用户总数" in users_html and f">{total_users}<" in users_html, "管理员用户页展示注册用户总数")
        check(
            seller_name in users_html and f"S{TAG}se" in users_html and f"wx_{TAG}_seller" in users_html,
            "用户列表展示用户名、学号与联系方式",
        )
        check("信用分" in users_html and "是否管理员" in users_html and "管理员" in users_html and "普通用户" in users_html, "用户列表展示信用分与是否管理员")
        check(applicant_a_name in users_html, "新通过的管理员也在用户列表中")
        response = seller.get("/admin/users")
        check(response.status_code == 302, "非管理员不能访问管理员用户列表")
        response = seller.get("/admin/applications")
        check(response.status_code == 302, "非管理员不能访问管理员申请页")

        print("== 12. 管理员分类管理 ==")
        response = admin_client.get("/admin/categories")
        categories_html = html_of(response)
        check(response.status_code == 200 and "分类管理" in categories_html and "件物品" in categories_html, "管理员分类页列出分类及物品数量")
        new_category_name = f"验证分类_{TAG}"
        response = admin_client.post("/admin/categories/add", data={"name": new_category_name, "description": "临时测试分类"}, follow_redirects=True)
        category = one("SELECT id, name, description FROM categories WHERE name = %s", (new_category_name,))
        check(category is not None and category["description"] == "临时测试分类" and "已新增分类" in html_of(response), "管理员可以新增分类")
        created_category_ids.append(category["id"])
        response = admin_client.post("/admin/categories/add", data={"name": new_category_name, "description": "重复"}, follow_redirects=True)
        check("分类名称已存在" in html_of(response) and scalar("SELECT COUNT(*) FROM categories WHERE name = %s", (new_category_name,)) == 1, "新增重复名称分类被拒绝")
        response = admin_client.post("/admin/categories/add", data={"name": "   ", "description": ""}, follow_redirects=True)
        check("分类名称不能为空" in html_of(response), "分类名称为空被拒绝")
        response = seller.post("/admin/categories/add", data={"name": f"无权限分类_{TAG}"}, follow_redirects=True)
        check(scalar("SELECT COUNT(*) FROM categories WHERE name = %s", (f"无权限分类_{TAG}",)) == 0, "非管理员不能新增分类")
        seller.post("/admin/categories/add", data={"name": f"无权限分类_{TAG}"})
        check(scalar("SELECT COUNT(*) FROM categories WHERE name = %s", (f"无权限分类_{TAG}",)) == 0, "普通用户 POST 新增分类无效")

        edited_category_name = f"验证分类已改_{TAG}"
        response = admin_client.post(
            f"/admin/categories/edit/{category['id']}",
            data={"name": edited_category_name, "description": "已修改描述"},
            follow_redirects=True,
        )
        edited = one("SELECT name, description FROM categories WHERE id = %s", (category["id"],))
        check(edited["name"] == edited_category_name and edited["description"] == "已修改描述" and "分类已更新" in html_of(response), "管理员可以修改分类名称与描述")
        duplicate_existing_name = one("SELECT name FROM categories WHERE id = %s", (category_id,))["name"]
        response = admin_client.post(
            f"/admin/categories/edit/{category['id']}",
            data={"name": duplicate_existing_name, "description": "重复名称"},
            follow_redirects=True,
        )
        check("分类名称已存在" in html_of(response) and one("SELECT name FROM categories WHERE id = %s", (category["id"],))["name"] == edited_category_name, "编辑为与其他分类重复的名称被拒绝")

        item_count_in_category = scalar("SELECT COUNT(*) FROM items WHERE category_id = %s", (category_id,))
        response = admin_client.post(f"/admin/categories/delete/{category_id}", follow_redirects=True)
        check(
            "该分类下仍有物品，不能删除" in html_of(response)
            and one("SELECT id FROM categories WHERE id = %s", (category_id,)) is not None
            and scalar("SELECT COUNT(*) FROM items WHERE category_id = %s", (category_id,)) == item_count_in_category,
            "有物品引用的分类不能删除，物品保持完好",
        )
        response = admin_client.post(f"/admin/categories/delete/{category['id']}", follow_redirects=True)
        check(
            "已删除分类" in html_of(response)
            and one("SELECT id FROM categories WHERE id = %s", (category["id"],)) is None,
            "无物品引用的分类可以删除",
        )
        created_category_ids.remove(category["id"])
        seller.post(f"/admin/categories/delete/{category_id}")
        check(one("SELECT id FROM categories WHERE id = %s", (category_id,)) is not None, "普通用户不能删除分类")

        print("== 13. 管理员删除物品时清理关联数据（含通知/评论图片） ==")
        buyer_a.post(f"/favorite/{item5_id}")
        fan.post(f"/favorite/{item5_id}")
        outsider.post(
            f"/item/{item5_id}/comment",
            data={"content": f"删除测试评论_{TAG}", "image": (io.BytesIO(PNG_1PX), "del.png")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        order_del_id = int(buyer_a.post(f"/order/{item5_id}").headers["Location"].rstrip("/").split("/")[-1])
        item5_comment = one("SELECT image_path FROM comments WHERE item_id = %s AND image_path IS NOT NULL ORDER BY id DESC LIMIT 1", (item5_id,))
        item5_image_abs = os.path.join(app.static_folder, item5_comment["image_path"].replace("/", os.sep))
        comment_image_paths.append(item5_image_abs)
        check(
            os.path.isfile(item5_image_abs)
            and scalar("SELECT COUNT(*) FROM notifications WHERE item_id = %s", (item5_id,)) == 2
            and scalar("SELECT COUNT(*) FROM favorites WHERE item_id = %s", (item5_id,)) == 2,
            "删除前已产生订单、收藏、评论、评论图片与通知",
        )
        response = admin_client.post(f"/admin/delete_item/{item5_id}", follow_redirects=True)
        check(response.status_code == 200 and "管理员已删除物品" in html_of(response), "管理员删除物品成功")
        check(one("SELECT id FROM items WHERE id = %s", (item5_id,)) is None, "物品已被删除")
        for table in ("orders", "favorites", "comments", "notifications"):
            check(scalar(f"SELECT COUNT(*) FROM {table} WHERE item_id = %s", (item5_id,)) == 0, f"删除物品时清理 {table} 关联数据")
        check(not os.path.exists(item5_image_abs), "删除物品时清理评论图片文件")
        check(one("SELECT id FROM users WHERE id = %s", (seller_id,)) is not None, "删除物品不会误删卖家")
        created_item_ids.remove(item5_id)

        print("== 14. 原功能冒烟：收藏、私信、管理员后台/收款码、登录注册 ==")
        favorite_before = scalar("SELECT COUNT(*) FROM favorites WHERE user_id = %s AND item_id = %s", (outsider_id, item4_id))
        outsider.post(f"/favorite/{item4_id}", follow_redirects=True)
        check(scalar("SELECT COUNT(*) FROM favorites WHERE user_id = %s AND item_id = %s", (outsider_id, item4_id)) == favorite_before + 1, "收藏功能正常")
        outsider.post(f"/favorite/{item4_id}", follow_redirects=True)
        check(scalar("SELECT COUNT(*) FROM favorites WHERE user_id = %s AND item_id = %s", (outsider_id, item4_id)) == favorite_before, "取消收藏正常")
        response = outsider.post(
            "/messages/send",
            data={"receiver_id": seller_id, "item_id": item4_id, "content": f"测试私信_{TAG}"},
            follow_redirects=True,
        )
        check(response.status_code == 200 and f"测试私信_{TAG}" in html_of(response), "私信发送与聊天页正常")
        check(scalar("SELECT COUNT(*) FROM messages WHERE sender_id = %s AND receiver_id = %s AND content = %s", (outsider_id, seller_id, f"测试私信_{TAG}")) == 1, "私信写入数据库正常")
        check("我的收藏" in html_of(outsider.get("/favorites")) and "测试私信" in html_of(outsider.get("/messages")), "收藏页与私信列表正常")
        admin_html = html_of(admin_client.get("/admin"))
        check(admin_html.count("admin-quicknav") >= 1 and "分类管理" in admin_html and "收款码管理" in admin_html and "qr-admin-panel" in admin_html, "管理员后台保留收款码管理并可进入新增管理页")
        check("sold-fold" not in admin_html, "后台页面正常渲染")
        finance_response = admin_client.get("/finance")
        check(finance_response.status_code == 200 and "收入支出" in html_of(finance_response), "/finance 兼容路由可用")

        # 注册后自动登录
        new_username = f"verify_reg_{TAG}"
        reg_client = app.test_client()
        response = reg_client.post(
            "/register",
            data={"username": new_username, "student_id": f"R{TAG}", "contact": f"reg_{TAG}", "password": PASSWORD, "confirm_password": PASSWORD},
            follow_redirects=True,
        )
        new_user = one("SELECT id FROM users WHERE username = %s", (new_username,))
        check(response.status_code == 200 and new_user is not None and "注册成功" in html_of(response), "注册功能正常并自动登录")
        created_user_ids.append(new_user["id"])
        response = reg_client.get("/logout", follow_redirects=True)
        check("已退出登录" in html_of(response) and "登录" in html_of(response), "退出登录正常")

        print("\n全部验证通过 ✅")
    finally:
        cleanup_conn = get_connection()
        try:
            with cleanup_conn.cursor() as cursor:
                if created_user_ids:
                    placeholders = ",".join(["%s"] * len(created_user_ids))
                    cursor.execute(
                        f"SELECT image_path FROM comments WHERE image_path IS NOT NULL AND user_id IN ({placeholders})",
                        tuple(created_user_ids),
                    )
                    comment_image_paths.extend(
                        os.path.join(app.static_folder, row["image_path"].replace("/", os.sep))
                        for row in cursor.fetchall()
                    )
                if created_item_ids:
                    placeholders_i = ",".join(["%s"] * len(created_item_ids))
                    cursor.execute(
                        f"SELECT image_path FROM comments WHERE image_path IS NOT NULL AND item_id IN ({placeholders_i})",
                        tuple(created_item_ids),
                    )
                    comment_image_paths.extend(
                        os.path.join(app.static_folder, row["image_path"].replace("/", os.sep))
                        for row in cursor.fetchall()
                    )

                if created_item_ids:
                    placeholders_i = ",".join(["%s"] * len(created_item_ids))
                    cursor.execute(f"DELETE FROM notifications WHERE item_id IN ({placeholders_i})", tuple(created_item_ids))
                    cursor.execute(f"DELETE FROM favorites WHERE item_id IN ({placeholders_i})", tuple(created_item_ids))
                    cursor.execute(f"DELETE FROM comments WHERE item_id IN ({placeholders_i})", tuple(created_item_ids))
                    cursor.execute(f"UPDATE messages SET item_id = NULL WHERE item_id IN ({placeholders_i})", tuple(created_item_ids))
                    cursor.execute(f"DELETE FROM orders WHERE item_id IN ({placeholders_i})", tuple(created_item_ids))
                if created_user_ids:
                    placeholders = ",".join(["%s"] * len(created_user_ids))
                    cursor.execute(f"DELETE FROM notifications WHERE user_id IN ({placeholders})", tuple(created_user_ids))
                    cursor.execute(f"DELETE FROM admin_applications WHERE user_id IN ({placeholders})", tuple(created_user_ids))
                    cursor.execute(f"DELETE FROM favorites WHERE user_id IN ({placeholders})", tuple(created_user_ids))
                    cursor.execute(f"DELETE FROM comments WHERE user_id IN ({placeholders})", tuple(created_user_ids))
                    cursor.execute(
                        f"DELETE FROM orders WHERE buyer_id IN ({placeholders})", tuple(created_user_ids)
                    )
                    cursor.execute(
                        f"DELETE FROM messages WHERE sender_id IN ({placeholders}) OR receiver_id IN ({placeholders})",
                        tuple(created_user_ids) * 2,
                    )
                if created_item_ids:
                    placeholders_i = ",".join(["%s"] * len(created_item_ids))
                    cursor.execute(f"DELETE FROM items WHERE id IN ({placeholders_i})", tuple(created_item_ids))
                if created_category_ids:
                    placeholders_c = ",".join(["%s"] * len(created_category_ids))
                    cursor.execute(f"DELETE FROM categories WHERE id IN ({placeholders_c})", tuple(created_category_ids))
                if created_user_ids:
                    placeholders = ",".join(["%s"] * len(created_user_ids))
                    cursor.execute(f"DELETE FROM users WHERE id IN ({placeholders})", tuple(created_user_ids))
            cleanup_conn.commit()
        except Exception:
            cleanup_conn.rollback()
            raise
        finally:
            cleanup_conn.close()
        for path in set(comment_image_paths):
            try:
                if os.path.isfile(path) and "uploads" + os.sep + "comments" in path:
                    os.remove(path)
            except OSError:
                pass
        print(f"已清理验证临时数据（用户 {len(created_user_ids)} 个、物品 {len(created_item_ids)} 个）。")


if __name__ == "__main__":
    main()
