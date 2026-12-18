"""补充需求验证：管理员物品分类管理 + 管理员公告/通知发布。

使用 Flask test_client 对真实 MySQL 执行，创建带唯一后缀的临时数据并在 finally 清理。
运行：python -X utf8 tests/verify_admin_items_announcements.py
"""

import os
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
ANNOUNCEMENT_PREFIX = f"公告验证_"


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
    response = client.post("/login", data={"username": username, "password": password})
    assert response.status_code == 302, f"login failed for {username}: {response.status_code}"
    return client


def html_of(response):
    return response.get_data(as_text=True)


def main():
    created_user_ids = []
    created_item_ids = []
    created_category_ids = []
    created_announcement_ids = []

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            def add_user(key, credit=90):
                username = f"verify2_{key}_{TAG}"
                cursor.execute(
                    "INSERT INTO users (username, student_id, contact, credit_score, password_hash, is_admin) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (
                        username,
                        f"T2{TAG}{key[:2]}",
                        f"wx2_{TAG}_{key}",
                        credit,
                        generate_password_hash(PASSWORD),
                        0,
                    ),
                )
                created_user_ids.append(cursor.lastrowid)
                return cursor.lastrowid, username

            seller_id, seller_name = add_user("seller")
            other_id, other_name = add_user("other")
            normal_id, normal_name = add_user("normal")

            cursor.execute(
                "SELECT id, username, password_hash FROM users WHERE username = %s AND is_admin = 1",
                ("admin",),
            )
            admin = cursor.fetchone()
            if admin is not None and check_password_hash(admin["password_hash"], "123456"):
                admin_id, admin_name, admin_password = admin["id"], admin["username"], "123456"
            else:
                admin_username = f"verify2_admin_{TAG}"
                cursor.execute(
                    "INSERT INTO users (username, credit_score, password_hash, is_admin) VALUES (%s, %s, %s, %s)",
                    (admin_username, 100, generate_password_hash(PASSWORD), 1),
                )
                admin_id = cursor.lastrowid
                created_user_ids.append(admin_id)
                admin_name, admin_password = admin_username, PASSWORD

            def add_category(key):
                name = f"验证分类2_{key}_{TAG}"
                cursor.execute(
                    "INSERT INTO categories (name, description) VALUES (%s, %s)",
                    (name, f"补充验证临时分类 {key}"),
                )
                created_category_ids.append(cursor.lastrowid)
                return cursor.lastrowid, name

            cat_a_id, cat_a_name = add_category("A")
            cat_b_id, cat_b_name = add_category("B")

            def add_item(key, price, stock, status):
                title = f"验证物品2_{key}_{TAG}"
                cursor.execute(
                    "INSERT INTO items (title, category_id, seller_id, price, stock, item_condition, status, image_path) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (title, cat_a_id, seller_id, price, stock, "九成新", status, None),
                )
                created_item_ids.append(cursor.lastrowid)
                return cursor.lastrowid, title

            item_on_id, item_on_title = add_item("on", "11.11", 2, "在售")
            item_sold_id, item_sold_title = add_item("sold", "22.22", 0, "已售出")
            item_reserved_id, item_reserved_title = add_item("reserved", "33.33", 1, "已预订")
        conn.commit()
    except Exception:
        conn.rollback()
        conn.close()
        raise
    conn.close()

    try:
        guest = app.test_client()
        seller = login(seller_name, PASSWORD)
        other = login(other_name, PASSWORD)
        normal = login(normal_name, PASSWORD)
        admin_client = login(admin_name, admin_password)

        print("== 1. 导航入口与公开公告页 ==")
        index_html = html_of(guest.get("/"))
        check(
            'href="/announcements"' in index_html and ">公告</a>" in index_html,
            "未登录用户的导航栏包含“公告”入口",
        )
        check("announcement-banner" not in index_html, "没有已发布公告时首页不显示公告横幅")
        response = guest.get("/announcements")
        announcements_html = html_of(response)
        check(response.status_code == 200 and "校园公告" in announcements_html, "未登录用户可以访问公开公告页 /announcements")
        check("暂时没有已发布的公告" in announcements_html, "没有已发布公告时公告页显示空状态")
        check("我的收藏" not in index_html, "未登录导航不显示登录后功能入口")

        check("href=\"/admin/items\"" in html_of(admin_client.get("/admin")), "管理员后台 /admin 有“物品管理”入口")
        admin_home_html = html_of(admin_client.get("/admin"))
        check("href=\"/admin/announcements\"" in admin_home_html and "公告管理" in admin_home_html, "管理员后台 /admin 有“公告管理”入口")
        check("收款码管理" in admin_home_html and "qr-admin-panel" in admin_home_html, "原收款码管理仍在后台")
        for path, label in (("/admin/users", "用户列表"), ("/admin/applications", "管理员申请"), ("/admin/categories", "分类管理")):
            response = admin_client.get(path)
            check(response.status_code == 200, f"原后台页面 {path} 正常访问")
        check(admin_client.get("/admin/items").status_code == 200, "管理员可访问 /admin/items")

        print("== 2. 非管理员权限限制 ==")
        response = guest.get("/admin/announcements")
        check(response.status_code == 302 and response.headers["Location"].endswith("/login"), "未登录用户访问 /admin/announcements 跳转登录")
        response = normal.get("/admin/announcements", follow_redirects=True)
        check(response.status_code == 200 and "无权限访问管理后台" in html_of(response), "普通用户访问公告管理提示无权限")
        response = normal.post("/admin/announcements/add", data={"title": f"{ANNOUNCEMENT_PREFIX}无权限_{TAG}", "content": "不应写入"}, follow_redirects=True)
        check("无权限访问管理后台" in html_of(response) and scalar("SELECT COUNT(*) FROM announcements WHERE title = %s", (f"{ANNOUNCEMENT_PREFIX}无权限_{TAG}",)) == 0, "普通用户不能新增公告")
        response = normal.get("/admin/items", follow_redirects=True)
        check("无权限访问管理后台" in html_of(response), "普通用户不能访问管理员物品列表")
        response = normal.post(f"/admin/item/{item_on_id}/edit_category", data={"category_id": cat_b_id}, follow_redirects=True)
        check("无权限访问管理后台" in html_of(response) and one("SELECT category_id FROM items WHERE id = %s", (item_on_id,))["category_id"] == cat_a_id, "普通用户不能通过管理员接口修改物品分类")
        response = guest.post(f"/admin/item/{item_on_id}/edit_category", data={"category_id": cat_b_id})
        check(response.status_code == 302 and one("SELECT category_id FROM items WHERE id = %s", (item_on_id,))["category_id"] == cat_a_id, "未登录用户不能修改物品分类")

        print("== 3. 管理员物品列表（全部状态） ==")
        response = admin_client.get("/admin/items")
        items_html = html_of(response)
        check(response.status_code == 200 and "物品管理" in items_html, "管理员物品管理页正常渲染")
        check(all(title in items_html for title in (item_on_title, item_sold_title, item_reserved_title)), "管理员物品列表同时展示在售、已售出与已预订（历史）物品")
        check(
            all(value in items_html for value in (seller_name, "11.11", "22.22", "33.33", "在售", "已售出", "已预订", cat_a_name, cat_b_name)),
            "物品列表展示卖家、价格、库存状态以及当前分类选项",
        )
        check(
            all(f'action="/admin/item/{item_id}/edit_category"' in items_html for item_id in (item_on_id, item_sold_id, item_reserved_id)),
            "每一行物品都提供修改分类的表单",
        )
        check(items_html.count('name="category_id"') >= 3 and items_html.count("保存分类") >= 3, "每一行都有分类下拉框与保存按钮")
        check(f'<option value="{cat_a_id}" selected>{cat_a_name}</option>' in items_html, "当前分类在下拉框中默认选中")

        print("== 4. 管理员修改任意物品分类 ==")
        response = admin_client.post(f"/admin/item/{item_sold_id}/edit_category", data={"category_id": cat_b_id})
        check(response.status_code == 302 and response.headers["Location"].endswith("/admin/items"), "修改分类成功后跳回管理员物品列表")
        check(one("SELECT category_id FROM items WHERE id = %s", (item_sold_id,))["category_id"] == cat_b_id, "管理员可以修改已售出（历史）物品的分类")
        check(one("SELECT category_id FROM items WHERE id = %s", (item_on_id,))["category_id"] == cat_a_id, "修改某个物品分类不会影响其他物品")
        response = admin_client.post(f"/admin/item/{item_on_id}/edit_category", data={"category_id": cat_b_id}, follow_redirects=True)
        check(one("SELECT category_id FROM items WHERE id = %s", (item_on_id,))["category_id"] == cat_b_id, "管理员可以修改其他卖家发布的在售物品分类")
        items_html = html_of(admin_client.get("/admin/items"))
        check(f'<option value="{cat_b_id}" selected>{cat_b_name}</option>' in items_html and cat_b_name in html_of(response), "保存后列表展示新的当前分类并默认选中")
        check("已将物品「" + item_on_title + "」的分类修改为" in html_of(response), "修改分类成功提示包含物品与新分类")

        before_category = one("SELECT category_id FROM items WHERE id = %s", (item_on_id,))["category_id"]
        response = admin_client.post(f"/admin/item/{item_on_id}/edit_category", data={"category_id": 99999999}, follow_redirects=True)
        check("所选分类不存在" in html_of(response) and one("SELECT category_id FROM items WHERE id = %s", (item_on_id,))["category_id"] == before_category, "不存在的分类被拒绝且物品分类保持不变")
        response = admin_client.post(f"/admin/item/{item_on_id}/edit_category", data={"category_id": "not-a-number"}, follow_redirects=True)
        check("请选择有效的物品分类" in html_of(response) and one("SELECT category_id FROM items WHERE id = %s", (item_on_id,))["category_id"] == before_category, "非法 category_id 被拒绝且不修改数据")
        response = admin_client.post(f"/admin/item/{item_on_id}/edit_category", data={}, follow_redirects=True)
        check("请选择有效的物品分类" in html_of(response) and one("SELECT category_id FROM items WHERE id = %s", (item_on_id,))["category_id"] == before_category, "缺少 category_id 被拒绝")
        response = admin_client.post("/admin/item/99999999/edit_category", data={"category_id": cat_b_id}, follow_redirects=True)
        check("物品不存在" in html_of(response), "修改不存在物品的分类会给出提示且不崩溃")
        response = admin_client.get(f"/admin/items")
        check("历史商品" in html_of(response), "管理员物品页明确包含历史商品信息")

        print("== 5. 普通卖家仍只能修改自己发布的物品 ==")
        check(seller.get(f"/edit/{item_on_id}").status_code == 200, "普通卖家可以打开发布者本人的物品编辑页")
        other_edit = other.get(f"/edit/{item_on_id}", follow_redirects=True)
        check("只能修改自己发布的物品" in html_of(other_edit), "普通用户不能修改他人发布的物品")
        check(one("SELECT category_id, title FROM items WHERE id = %s", (item_on_id,))["category_id"] == before_category, "非本人编辑尝试不会改变他人物品分类")

        print("== 6. 管理员公告新增与前台展示 ==")
        response = admin_client.get("/admin/announcements")
        admin_ann_html = html_of(response)
        check(response.status_code == 200 and "公告管理" in admin_ann_html and "新增公告" in admin_ann_html, "管理员公告管理页正常渲染")
        check("暂时没有公告" in admin_ann_html or "公告列表" in admin_ann_html, "公告管理页包含公告列表区域")
        response = admin_client.get("/admin/announcements/add")
        check(response.status_code == 200 and 'action="/admin/announcements/add"' in html_of(response), "新增公告表单可访问")
        response = admin_client.post("/admin/announcements/add", data={"title": "   ", "content": "内容"}, follow_redirects=False)
        check(response.status_code == 400 and "公告标题不能为空" in html_of(response), "新增公告标题为空被拒绝")
        response = admin_client.post("/admin/announcements/add", data={"title": f"{ANNOUNCEMENT_PREFIX}空内容_{TAG}", "content": "   "}, follow_redirects=False)
        check(response.status_code == 400 and "公告内容不能为空" in html_of(response), "新增公告内容为空被拒绝")
        check(scalar("SELECT COUNT(*) FROM announcements WHERE title LIKE %s", (f"{ANNOUNCEMENT_PREFIX}%",)) == 0, "校验失败不会插入公告")

        first_title = f"{ANNOUNCEMENT_PREFIX}一_{TAG}"
        first_content = f"第一则公告内容_{TAG}\n第二行须知内容_{TAG}"
        response = admin_client.post("/admin/announcements/add", data={"title": first_title, "content": first_content})
        check(response.status_code == 302 and response.headers["Location"].endswith("/admin/announcements"), "新增公告成功后跳回公告列表")
        first = one("SELECT * FROM announcements WHERE title = %s", (first_title,))
        check(first is not None and first["created_by"] == admin_id and int(first["is_active"]) == 1, "公告写入数据库：created_by 为当前管理员，默认发布显示")
        created_announcement_ids.append(first["id"])

        admin_ann_html = html_of(admin_client.get("/admin/announcements"))
        check(
            first_title in admin_ann_html
            and f"第一则公告内容_{TAG}" in admin_ann_html
            and admin_name in admin_ann_html
            and first["created_at"].strftime("%Y-%m-%d %H:%M") in admin_ann_html
            and "已发布" in admin_ann_html
            and "编辑" in admin_ann_html and "隐藏" in admin_ann_html and "删除" in admin_ann_html,
            "管理员公告列表显示标题、内容摘要、状态、创建人、创建与更新时间及操作按钮",
        )
        guest_index_html = html_of(guest.get("/"))
        check(
            "announcement-banner-wrap" in guest_index_html
            and first_title in guest_index_html
            and f"第一则公告内容_{TAG}" in guest_index_html
            and first["created_at"].strftime("%Y-%m-%d %H:%M") in guest_index_html
            and 'href="/announcements"' in guest_index_html,
            "管理员新增公告后首页顶部立即显示标题、内容摘要与发布时间",
        )
        check(guest_index_html.index("announcement-banner-wrap") < guest_index_html.index('class="hero"'), "最新公告横幅位于首页顶部、主视觉区域之前")
        public_html = html_of(guest.get("/announcements"))
        check(
            first_title in public_html and f"第二行须知内容_{TAG}" in public_html and "暂无已发布的公告" not in public_html,
            "公开公告页展示已发布公告的完整内容",
        )

        print("== 7. 最新公告排序、编辑、隐藏/发布、删除 ==")
        second_title = f"{ANNOUNCEMENT_PREFIX}二_{TAG}"
        second_content = f"第二则公告内容_{TAG}"
        response = admin_client.post("/admin/announcements/add", data={"title": second_title, "content": second_content, "is_active": "1"})
        second = one("SELECT * FROM announcements WHERE title = %s", (second_title,))
        check(response.status_code == 302 and second is not None and int(second["is_active"]) == 1, "新增第二条已发布公告")
        created_announcement_ids.append(second["id"])
        guest_index_html = html_of(guest.get("/"))
        banner_html = guest_index_html.split('class="announcement-banner-wrap"', 1)[1].split("</section>", 1)[0]
        check(second_title in banner_html and first_title not in banner_html, "首页顶部只展示最新一条已发布公告（按创建时间、ID 倒序）")
        public_html = html_of(guest.get("/announcements"))
        check(second_title in public_html and first_title in public_html and public_html.index(second_title) < public_html.index(first_title), "公开公告页按发布时间倒序展示全部已发布公告")

        response = admin_client.get(f"/admin/announcements/edit/{first['id']}")
        check(response.status_code == 200 and first_title in html_of(response) and f"第二行须知内容_{TAG}" in html_of(response), "编辑公告页面回显原标题与内容")
        first_new_title = f"{ANNOUNCEMENT_PREFIX}一改_{TAG}"
        first_new_content = f"修改后的公告内容_{TAG}"
        response = admin_client.post(
            f"/admin/announcements/edit/{first['id']}",
            data={"title": first_new_title, "content": first_new_content, "is_active": "1"},
            follow_redirects=True,
        )
        edited = one("SELECT * FROM announcements WHERE id = %s", (first["id"],))
        check(
            edited["title"] == first_new_title
            and edited["content"] == first_new_content
            and int(edited["is_active"]) == 1
            and edited["created_by"] == admin_id
            and "公告「" + first_new_title + "」已更新" in html_of(response),
            "编辑公告标题、内容与发布状态后数据库更新",
        )
        check(edited["updated_at"] is not None, "编辑公告后更新时间已记录")
        public_html = html_of(guest.get("/announcements"))
        check(first_new_title in public_html and first_new_content in public_html and first_title not in public_html, "编辑后前台公告页立即显示新标题与新内容")
        response = admin_client.post(f"/admin/announcements/edit/{first['id']}", data={"title": " ", "content": "x", "is_active": "1"}, follow_redirects=False)
        check(response.status_code == 400 and "公告标题不能为空" in html_of(response) and one("SELECT title FROM announcements WHERE id = %s", (first["id"],))["title"] == first_new_title, "编辑时标题为空被拒绝且不覆盖原内容")

        # 隐藏较新的第二条：首页横幅应回退展示第一条已发布公告，公开列表不含第二条
        response = admin_client.post(f"/admin/announcements/toggle/{second['id']}", follow_redirects=True)
        check(int(one("SELECT is_active FROM announcements WHERE id = %s", (second["id"],))["is_active"]) == 0 and "已隐藏" in html_of(response), "管理员切换公告为隐藏状态")
        guest_index_html = html_of(guest.get("/"))
        banner_html = guest_index_html.split('class="announcement-banner-wrap"', 1)[1].split("</section>", 1)[0]
        check(first_new_title in banner_html and second_title not in banner_html, "隐藏最新公告后首页展示下一条已发布公告")
        public_html = html_of(guest.get("/announcements"))
        check(first_new_title in public_html and second_title not in public_html, "隐藏的公告不在公开公告页显示")
        check(second_title in html_of(admin_client.get("/admin/announcements")), "隐藏的公告仍保留在管理员公告列表中")

        # 发布第二条，再通过编辑把第一条设为隐藏
        admin_client.post(f"/admin/announcements/toggle/{second['id']}", follow_redirects=True)
        check(int(one("SELECT is_active FROM announcements WHERE id = %s", (second["id"],))["is_active"]) == 1, "再次切换隐藏公告为发布状态")
        check(second_title in html_of(guest.get("/announcements")), "重新发布的公告回到前台公告页")
        response = admin_client.post(f"/admin/announcements/edit/{first['id']}", data={"title": first_new_title, "content": first_new_content, "is_active": "0"}, follow_redirects=True)
        check(int(one("SELECT is_active FROM announcements WHERE id = %s", (first["id"],))["is_active"]) == 0, "编辑公告时可将发布状态改为隐藏")
        public_html = html_of(guest.get("/announcements"))
        check(first_new_title not in public_html and second_title in public_html, "编辑设为隐藏后前台不再显示该公告")

        # 全部隐藏：首页不显示横幅，公开页空状态
        admin_client.post(f"/admin/announcements/toggle/{second['id']}", follow_redirects=True)
        check(int(one("SELECT is_active FROM announcements WHERE id = %s", (second["id"],))["is_active"]) == 0, "第二条公告隐藏成功")
        guest_index_html = html_of(guest.get("/"))
        check("announcement-banner" not in guest_index_html, "全部公告隐藏后首页不再显示公告横幅")
        public_html = html_of(guest.get("/announcements"))
        check("暂时没有已发布的公告" in public_html and first_new_title not in public_html and second_title not in public_html, "全部公告隐藏后公开公告页不显示任何公告")

        # 删除较新的第二条公告
        response = admin_client.post(f"/admin/announcements/delete/{second['id']}", follow_redirects=True)
        check(
            response.status_code == 200
            and "已删除" in html_of(response)
            and one("SELECT id FROM announcements WHERE id = %s", (second["id"],)) is None
            and second_title not in html_of(admin_client.get("/admin/announcements")),
            "管理员可以删除公告，删除后后台列表不再显示",
        )
        created_announcement_ids.remove(second["id"])
        # 重新发布第一条，确认前台恢复展示
        admin_client.post(f"/admin/announcements/toggle/{first['id']}", follow_redirects=True)
        check(int(one("SELECT is_active FROM announcements WHERE id = %s", (first["id"],))["is_active"]) == 1, "隐藏公告可以重新发布")
        guest_index_html = html_of(guest.get("/"))
        check(first_new_title in guest_index_html and "announcement-banner-wrap" in guest_index_html, "重新发布后首页横幅恢复展示公告")
        check(first_new_title in html_of(guest.get("/announcements")), "重新发布后公开公告页恢复显示")
        # 删除第一条并确认前台消失
        admin_client.post(f"/admin/announcements/delete/{first['id']}", follow_redirects=True)
        check(one("SELECT id FROM announcements WHERE id = %s", (first["id"],)) is None, "删除第一条公告成功")
        created_announcement_ids.remove(first["id"])
        guest_index_html = html_of(guest.get("/"))
        public_html = html_of(guest.get("/announcements"))
        check("announcement-banner" not in guest_index_html and first_new_title not in public_html and "暂时没有已发布的公告" in public_html, "删除公告后首页与公开公告页均不再显示")

        response = admin_client.get("/admin/announcements/edit/99999999", follow_redirects=True)
        check("公告不存在" in html_of(response), "编辑不存在的公告给出提示且不崩溃")
        response = admin_client.post("/admin/announcements/delete/99999999", follow_redirects=True)
        check("公告不存在" in html_of(response), "删除不存在的公告给出提示且不崩溃")
        response = admin_client.post("/admin/announcements/toggle/99999999", follow_redirects=True)
        check("公告不存在" in html_of(response), "切换不存在公告状态给出提示且不崩溃")

        print("== 8. 原功能冒烟（后台分类、收款码面板、前台功能） ==")
        for path in ("/admin", "/admin/users", "/admin/applications", "/admin/categories", "/admin/items", "/admin/announcements"):
            response = admin_client.get(path)
            check(response.status_code == 200, f"管理员页面 {path} 正常")
        check("qr-admin-panel" in html_of(admin_client.get("/admin")), "管理员收款码管理面板保留")
        guest_index_html = html_of(guest.get("/"))
        check("正在流转的好物" in guest_index_html and "sold-fold" in guest_index_html, "首页在售列表与已售出折叠区仍正常显示")
        check(all(title in html_of(guest.get(f"/item/{item_id}")) for item_id, title in ((item_on_id, item_on_title), (item_sold_id, item_sold_title))), "在售与已售出物品详情页仍可访问")
        check(seller.get("/orders").status_code == 200 and seller.get("/wallet").status_code == 200 and seller.get("/notifications").status_code == 200, "订单、钱包、通知等原有页面不报错")
        check(normal.get("/favorites").status_code == 200 and normal.get("/messages").status_code == 200, "收藏、私信等原有页面不报错")

        print("\n补充需求全部验证通过 ✅")
    finally:
        cleanup_conn = get_connection()
        try:
            with cleanup_conn.cursor() as cursor:
                if created_announcement_ids:
                    placeholders = ",".join(["%s"] * len(created_announcement_ids))
                    cursor.execute(f"DELETE FROM announcements WHERE id IN ({placeholders})", tuple(created_announcement_ids))
                cursor.execute("DELETE FROM announcements WHERE title LIKE %s", (f"{ANNOUNCEMENT_PREFIX}%",))
                if created_item_ids:
                    placeholders_i = ",".join(["%s"] * len(created_item_ids))
                    for table in ("notifications", "favorites", "comments", "orders"):
                        cursor.execute(f"DELETE FROM {table} WHERE item_id IN ({placeholders_i})", tuple(created_item_ids))
                    cursor.execute(f"UPDATE messages SET item_id = NULL WHERE item_id IN ({placeholders_i})", tuple(created_item_ids))
                if created_user_ids:
                    placeholders_u = ",".join(["%s"] * len(created_user_ids))
                    cursor.execute(f"DELETE FROM notifications WHERE user_id IN ({placeholders_u})", tuple(created_user_ids))
                    cursor.execute(f"DELETE FROM admin_applications WHERE user_id IN ({placeholders_u})", tuple(created_user_ids))
                    cursor.execute(f"DELETE FROM favorites WHERE user_id IN ({placeholders_u})", tuple(created_user_ids))
                    cursor.execute(f"DELETE FROM comments WHERE user_id IN ({placeholders_u})", tuple(created_user_ids))
                    cursor.execute(f"DELETE FROM orders WHERE buyer_id IN ({placeholders_u})", tuple(created_user_ids))
                    cursor.execute(f"DELETE FROM messages WHERE sender_id IN ({placeholders_u}) OR receiver_id IN ({placeholders_u})", tuple(created_user_ids) * 2)
                if created_item_ids:
                    placeholders_i = ",".join(["%s"] * len(created_item_ids))
                    cursor.execute(f"DELETE FROM items WHERE id IN ({placeholders_i})", tuple(created_item_ids))
                if created_category_ids:
                    placeholders_c = ",".join(["%s"] * len(created_category_ids))
                    cursor.execute(f"DELETE FROM categories WHERE id IN ({placeholders_c})", tuple(created_category_ids))
                if created_user_ids:
                    placeholders_u = ",".join(["%s"] * len(created_user_ids))
                    cursor.execute(f"DELETE FROM users WHERE id IN ({placeholders_u})", tuple(created_user_ids))
            cleanup_conn.commit()
        except Exception:
            cleanup_conn.rollback()
            raise
        finally:
            cleanup_conn.close()
        print(f"已清理验证临时数据（用户 {len(created_user_ids)} 个、物品 {len(created_item_ids)} 个、分类 {len(created_category_ids)} 个、公告 {len(created_announcement_ids)} 条）。")


if __name__ == "__main__":
    main()
