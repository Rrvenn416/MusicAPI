import pymysql
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Any
from config import config as app_config


def _get_db_config():
    """获取数据库配置"""
    return {
        "host": app_config.DB_HOST,
        "user": app_config.DB_USER,
        "password": app_config.DB_PASSWORD,
        "database": app_config.DB_NAME,
        "charset": app_config.DB_CHARSET,
        "autocommit": True,
        "cursorclass": pymysql.cursors.DictCursor,
    }


# 兼容旧代码的 DB_CONFIG
DB_CONFIG = _get_db_config()


def get_conn():
    return pymysql.connect(**DB_CONFIG)


def log_api_call(endpoint: str, method: str, ip_address: str,
                  user_agent: str = "", status_code: int = 200,
                  user_id: int = None, api_key_id: int = None):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO api_logs (endpoint, method, ip_address, user_agent, status_code, user_id, api_key_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (endpoint, method, ip_address, user_agent, status_code, user_id, api_key_id)
            )
        today = date.today()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS cnt FROM api_logs WHERE DATE(created_at) = %s",
                (today,)
            )
            total_today = cur.fetchone()["cnt"]

            cur.execute(
                "SELECT COUNT(DISTINCT ip_address) AS cnt FROM api_logs WHERE DATE(created_at) = %s",
                (today,)
            )
            unique_today = cur.fetchone()["cnt"]

            cur.execute(
                "SELECT COUNT(*) AS cnt FROM api_logs WHERE endpoint = '/download' AND DATE(created_at) = %s",
                (today,)
            )
            downloads = cur.fetchone()["cnt"]

            cur.execute(
                "SELECT COUNT(*) AS cnt FROM api_logs WHERE endpoint = '/search' AND DATE(created_at) = %s",
                (today,)
            )
            searches = cur.fetchone()["cnt"]

        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO daily_stats (stat_date, total_calls, unique_visitors, downloads, searches) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON DUPLICATE KEY UPDATE total_calls=%s, unique_visitors=%s, downloads=%s, searches=%s",
                (today, total_today, unique_today, downloads, searches,
                 total_today, unique_today, downloads, searches)
            )
    finally:
        conn.close()


def get_total_stats() -> Dict[str, Any]:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS cnt FROM api_logs")
            total = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(DISTINCT ip_address) AS cnt FROM api_logs")
            unique = cur.fetchone()["cnt"]

            cur.execute(
                "SELECT COUNT(*) AS cnt FROM api_logs WHERE DATE(created_at) = %s",
                (date.today(),)
            )
            today_calls = cur.fetchone()["cnt"]

            cur.execute(
                "SELECT COUNT(DISTINCT ip_address) AS cnt FROM api_logs WHERE DATE(created_at) = %s",
                (date.today(),)
            )
            today_visitors = cur.fetchone()["cnt"]

            cur.execute(
                "SELECT COUNT(*) AS cnt FROM api_logs WHERE endpoint = '/download'"
            )
            downloads = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(*) AS cnt FROM users")
            total_users = cur.fetchone()["cnt"]

        return {
            "total_calls": total,
            "total_unique_visitors": unique,
            "today_calls": today_calls,
            "today_unique_visitors": today_visitors,
            "total_downloads": downloads,
            "total_users": total_users,
        }
    finally:
        conn.close()


def get_daily_stats(days: int = 30) -> List[Dict]:
    conn = get_conn()
    try:
        start = date.today() - timedelta(days=days - 1)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT stat_date, total_calls, unique_visitors, downloads, searches "
                "FROM daily_stats WHERE stat_date >= %s ORDER BY stat_date ASC",
                (start,)
            )
            rows = cur.fetchall()
            result = []
            d = start
            existing = {row["stat_date"]: row for row in rows}
            while d <= date.today():
                if d in existing:
                    r = existing[d]
                    result.append({
                        "date": str(r["stat_date"]),
                        "total_calls": r["total_calls"],
                        "unique_visitors": r["unique_visitors"],
                        "downloads": r["downloads"],
                        "searches": r["searches"],
                    })
                else:
                    result.append({
                        "date": str(d),
                        "total_calls": 0,
                        "unique_visitors": 0,
                        "downloads": 0,
                        "searches": 0,
                    })
                d += timedelta(days=1)
            return result
    finally:
        conn.close()


def get_top_endpoints(limit: int = 10) -> List[Dict]:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT endpoint, COUNT(*) AS cnt FROM api_logs "
                "GROUP BY endpoint ORDER BY cnt DESC LIMIT %s",
                (limit,)
            )
            return [{"endpoint": r["endpoint"], "count": r["cnt"]}
                    for r in cur.fetchall()]
    finally:
        conn.close()


def get_hourly_today() -> List[Dict]:
    conn = get_conn()
    try:
        today = date.today()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT HOUR(created_at) AS h, COUNT(*) AS cnt "
                "FROM api_logs WHERE DATE(created_at) = %s "
                "GROUP BY HOUR(created_at) ORDER BY h",
                (today,)
            )
            rows = {r["h"]: r["cnt"] for r in cur.fetchall()}
        result = []
        for h in range(24):
            result.append({"hour": f"{h:02d}:00", "count": rows.get(h, 0)})
        return result
    finally:
        conn.close()


def get_top_ips(limit: int = 15) -> List[Dict]:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT ip_address, COUNT(*) AS cnt FROM api_logs "
                "GROUP BY ip_address ORDER BY cnt DESC LIMIT %s",
                (limit,)
            )
            return [{"ip": r["ip_address"], "count": r["cnt"]}
                    for r in cur.fetchall()]
    finally:
        conn.close()


def get_weekly_summary() -> List[Dict]:
    conn = get_conn()
    try:
        today = date.today()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT DATE(created_at) AS d, COUNT(*) AS total, "
                "COUNT(DISTINCT ip_address) AS unique_visitors "
                "FROM api_logs WHERE created_at >= %s "
                "GROUP BY DATE(created_at) ORDER BY d ASC",
                (today - timedelta(days=6),)
            )
            rows = {r["d"]: r for r in cur.fetchall()}
        result = []
        for i in range(6, -1, -1):
            d = today - timedelta(days=i)
            if d in rows:
                r = rows[d]
                result.append({
                    "date": str(d),
                    "total": r["total"],
                    "visitors": r["unique_visitors"]
                })
            else:
                result.append({"date": str(d), "total": 0, "visitors": 0})
        return result
    finally:
        conn.close()


def get_endpoint_breakdown() -> List[Dict]:
    name_map = {
        '/': '首页',
        '/health': '健康检查',
        '/Song_V1': '歌曲解析',
        '/song': '歌曲信息',
        '/Search': '音乐搜索',
        '/search': '音乐搜索',
        '/Playlist': '歌单解析',
        '/playlist': '歌单解析',
        '/Album': '专辑解析',
        '/album': '专辑解析',
        '/Download': '音乐下载',
        '/download': '音乐下载',
        '/api/info': 'API信息',
    }
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT endpoint, COUNT(*) AS cnt FROM api_logs "
                "GROUP BY endpoint ORDER BY cnt DESC"
            )
            rows = cur.fetchall()
        merged = {}
        for r in rows:
            name = name_map.get(r["endpoint"], r["endpoint"])
            merged[name] = merged.get(name, 0) + r["cnt"]
        result = [{"name": k, "count": v} for k, v in
                  sorted(merged.items(), key=lambda x: x[1], reverse=True)]
        return result
    finally:
        conn.close()


def get_recent_logs(limit: int = 50) -> List[Dict]:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT endpoint, method, ip_address, user_agent, status_code, created_at "
                "FROM api_logs ORDER BY created_at DESC LIMIT %s",
                (limit,)
            )
            return [{
                "endpoint": r["endpoint"],
                "method": r["method"],
                "ip": r["ip_address"],
                "ua": (r["user_agent"] or "")[:80],
                "status": r["status_code"],
                "time": r["created_at"].strftime("%Y-%m-%d %H:%M:%S")
            } for r in cur.fetchall()]
    finally:
        conn.close()


def get_method_distribution() -> List[Dict]:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT method, COUNT(*) AS cnt FROM api_logs GROUP BY method ORDER BY cnt DESC"
            )
            return [{"method": r["method"], "count": r["cnt"]}
                    for r in cur.fetchall()]
    finally:
        conn.close()


# ===== 公告管理 =====
def init_announcement_table():
    """初始化公告表（如果不存在）"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS announcements (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    title VARCHAR(200) NOT NULL,
                    content TEXT NOT NULL,
                    status TINYINT DEFAULT 1,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)
    finally:
        conn.close()


def get_announcements() -> List[Dict]:
    """获取公告列表"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, title, content, status, created_at, updated_at "
                "FROM announcements ORDER BY created_at DESC"
            )
            return [{
                "id": r["id"],
                "title": r["title"],
                "content": r["content"],
                "status": r["status"],
                "created_at": r["created_at"].strftime("%Y-%m-%d %H:%M:%S"),
                "updated_at": r["updated_at"].strftime("%Y-%m-%d %H:%M:%S")
            } for r in cur.fetchall()]
    finally:
        conn.close()


def get_announcement(announcement_id: int) -> Optional[Dict]:
    """获取单个公告"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, title, content, status, created_at, updated_at "
                "FROM announcements WHERE id = %s",
                (announcement_id,)
            )
            r = cur.fetchone()
            if r:
                return {
                    "id": r["id"],
                    "title": r["title"],
                    "content": r["content"],
                    "status": r["status"],
                    "created_at": r["created_at"].strftime("%Y-%m-%d %H:%M:%S"),
                    "updated_at": r["updated_at"].strftime("%Y-%m-%d %H:%M:%S")
                }
            return None
    finally:
        conn.close()


def create_announcement(title: str, content: str, status: int = 1) -> Optional[Dict]:
    """创建公告"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO announcements (title, content, status) VALUES (%s, %s, %s)",
                (title, content, status)
            )
            announcement_id = cur.lastrowid
            return get_announcement(announcement_id)
    finally:
        conn.close()


def update_announcement(announcement_id: int, title: str, content: str, status: int = 1) -> Optional[Dict]:
    """更新公告"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE announcements SET title=%s, content=%s, status=%s WHERE id=%s",
                (title, content, status, announcement_id)
            )
            if cur.rowcount > 0:
                return get_announcement(announcement_id)
            return None
    finally:
        conn.close()


def delete_announcement(announcement_id: int) -> bool:
    """删除公告"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM announcements WHERE id = %s", (announcement_id,))
            return cur.rowcount > 0
    finally:
        conn.close()


def get_active_announcement() -> Optional[Dict]:
    """获取启用的公告（前端展示）"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, title, content, created_at "
                "FROM announcements WHERE status = 1 ORDER BY created_at DESC LIMIT 1"
            )
            r = cur.fetchone()
            if r:
                return {
                    "id": r["id"],
                    "title": r["title"],
                    "content": r["content"],
                    "created_at": r["created_at"].strftime("%Y-%m-%d %H:%M:%S")
                }
            return None
    finally:
        conn.close()


# ===== 健康监控记录 =====
def init_health_checks_table():
    """初始化健康检测记录表"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS health_checks (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    status VARCHAR(20) NOT NULL,
                    latency INT DEFAULT 0,
                    checked_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)
            cur.execute("""
                ALTER TABLE health_checks ADD INDEX IF NOT EXISTS idx_checked_at (checked_at)
            """)
    finally:
        conn.close()


def save_health_check(status: str, latency: int):
    """保存健康检测结果"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO health_checks (status, latency, checked_at) VALUES (%s, %s, NOW())",
                (status, latency)
            )
    finally:
        conn.close()


def get_health_check_stats() -> dict:
    """获取健康检测统计数据"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT status, latency, checked_at FROM health_checks ORDER BY id DESC LIMIT 1")
            latest = cur.fetchone()
            cur.execute(
                "SELECT COUNT(*) AS total_checks, "
                "SUM(CASE WHEN status='up' OR status='warning' THEN 1 ELSE 0 END) AS success_checks, "
                "AVG(CASE WHEN latency > 0 THEN latency END) AS avg_latency "
                "FROM health_checks WHERE DATE(checked_at) = CURDATE()"
            )
            today = cur.fetchone()
        return {
            "current_status": latest["status"] if latest else "unknown",
            "today_checks": int(today["total_checks"]) if today["total_checks"] else 0,
            "today_success": int(today["success_checks"]) if today["success_checks"] else 0,
            "avg_latency": int(today["avg_latency"]) if today["avg_latency"] else 0,
            "last_check": latest["checked_at"].strftime("%Y-%m-%d %H:%M:%S") if latest else "",
        }
    finally:
        conn.close()


def get_health_check_history(limit: int = 100) -> list:
    """获取健康检测历史记录"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT status, latency, checked_at FROM health_checks ORDER BY id DESC LIMIT %s",
                (limit,)
            )
            return [{
                "time": r["checked_at"].strftime("%Y-%m-%d %H:%M:%S"),
                "status": r["status"],
                "latency": r["latency"]
            } for r in cur.fetchall()]
    finally:
        conn.close()


def get_health_hourly_stats() -> list:
    """获取今日每小时健康检测统计（用于图表）"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT HOUR(checked_at) AS h, "
                "COUNT(*) AS total, "
                "SUM(CASE WHEN status='up' OR status='warning' THEN 1 ELSE 0 END) AS success, "
                "AVG(CASE WHEN latency > 0 THEN latency END) AS avg_latency, "
                "MAX(latency) AS max_latency, "
                "MIN(CASE WHEN latency > 0 THEN latency END) AS min_latency "
                "FROM health_checks WHERE DATE(checked_at) = CURDATE() "
                "GROUP BY HOUR(checked_at) ORDER BY h"
            )
            rows = {r["h"]: r for r in cur.fetchall()}
        result = []
        for h in range(24):
            if h in rows:
                r = rows[h]
                result.append({
                    "hour": f"{h:02d}:00",
                    "total": r["total"],
                    "success": int(r["success"]) if r["success"] else 0,
                    "avg_latency": int(r["avg_latency"]) if r["avg_latency"] else 0,
                    "max_latency": int(r["max_latency"]) if r["max_latency"] else 0,
                    "min_latency": int(r["min_latency"]) if r["min_latency"] else 0,
                })
            else:
                result.append({
                    "hour": f"{h:02d}:00",
                    "total": 0, "success": 0,
                    "avg_latency": 0, "max_latency": 0, "min_latency": 0
                })
        return result
    finally:
        conn.close()


def get_health_daily_trend(days: int = 7) -> list:
    """获取多日健康趋势"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT DATE(checked_at) AS d, "
                "COUNT(*) AS total, "
                "SUM(CASE WHEN status='up' OR status='warning' THEN 1 ELSE 0 END) AS success, "
                "AVG(CASE WHEN latency > 0 THEN latency END) AS avg_latency "
                "FROM health_checks WHERE checked_at >= DATE_SUB(CURDATE(), INTERVAL %s DAY) "
                "GROUP BY DATE(checked_at) ORDER BY d",
                (days,)
            )
            rows = {str(r["d"]): r for r in cur.fetchall()}
        from datetime import timedelta
        today = date.today()
        result = []
        for i in range(days - 1, -1, -1):
            d = today - timedelta(days=i)
            ds = str(d)
            if ds in rows:
                r = rows[ds]
                total = r["total"]
                success = int(r["success"]) if r["success"] else 0
                result.append({
                    "date": ds,
                    "total": total,
                    "success": success,
                    "availability": round(success / total * 100, 1) if total > 0 else 100,
                    "avg_latency": int(r["avg_latency"]) if r["avg_latency"] else 0
                })
            else:
                result.append({
                    "date": ds,
                    "total": 0, "success": 0,
                    "availability": 100, "avg_latency": 0
                })
        return result
    finally:
        conn.close()


def get_health_latency_distribution() -> list:
    """获取延迟分布统计"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT "
                "SUM(CASE WHEN latency > 0 AND latency <= 100 THEN 1 ELSE 0 END) AS fast, "
                "SUM(CASE WHEN latency > 100 AND latency <= 500 THEN 1 ELSE 0 END) AS normal, "
                "SUM(CASE WHEN latency > 500 AND latency <= 1000 THEN 1 ELSE 0 END) AS slow, "
                "SUM(CASE WHEN latency > 1000 THEN 1 ELSE 0 END) AS very_slow, "
                "SUM(CASE WHEN latency = -1 THEN 1 ELSE 0 END) AS failed "
                "FROM health_checks WHERE DATE(checked_at) = CURDATE()"
            )
            r = cur.fetchone()
            return [
                {"label": "极快 (<100ms)", "value": int(r["fast"]) if r["fast"] else 0, "color": "#28a745"},
                {"label": "正常 (100-500ms)", "value": int(r["normal"]) if r["normal"] else 0, "color": "#17a2b8"},
                {"label": "较慢 (500-1000ms)", "value": int(r["slow"]) if r["slow"] else 0, "color": "#ffc107"},
                {"label": "很慢 (>1000ms)", "value": int(r["very_slow"]) if r["very_slow"] else 0, "color": "#fd7e14"},
                {"label": "失败", "value": int(r["failed"]) if r["failed"] else 0, "color": "#dc3545"},
            ]
    finally:
        conn.close()


# ===== 邮件订阅通知 =====
SMTP_CONFIG = {
    "host": app_config.SMTP_HOST,
    "port": app_config.SMTP_PORT,
    "user": app_config.SMTP_USER,
    "password": app_config.SMTP_PASSWORD,
    "from_name": app_config.SMTP_FROM_NAME,
}


def init_health_subscribers_table():
    """初始化健康监控订阅表"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS health_subscribers (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    email VARCHAR(200) NOT NULL UNIQUE,
                    status TINYINT DEFAULT 1,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)
    finally:
        conn.close()


def subscribe_health_notify(email: str) -> bool:
    """订阅健康通知"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO health_subscribers (email, status) VALUES (%s, 1) "
                "ON DUPLICATE KEY UPDATE status=1",
                (email,)
            )
        return True
    except Exception:
        return False
    finally:
        conn.close()


def unsubscribe_health_notify(email: str) -> bool:
    """取消订阅"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE health_subscribers SET status=0 WHERE email=%s", (email,))
        return cur.rowcount > 0
    finally:
        conn.close()


def get_active_subscribers() -> list:
    """获取所有活跃订阅者"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT email FROM health_subscribers WHERE status=1")
            return [r["email"] for r in cur.fetchall()]
    finally:
        conn.close()


def get_health_previous_status() -> str:
    """获取上一次检测状态（用于判断状态变化）"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT status FROM health_checks ORDER BY id DESC LIMIT 1,1"
            )
            r = cur.fetchone()
            return r["status"] if r else "unknown"
    finally:
        conn.close()


# ===== 用户系统 =====
def init_users_table():
    """初始化用户表"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    username VARCHAR(50) NOT NULL UNIQUE,
                    email VARCHAR(200) NOT NULL UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    status TINYINT DEFAULT 1,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    last_login_at DATETIME NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)
    finally:
        conn.close()


def hash_password(password: str) -> str:
    """密码加密"""
    import hashlib
    return hashlib.sha256(password.encode()).hexdigest()


def create_user(username: str, email: str, password: str) -> Optional[Dict]:
    """创建新用户"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)",
                (username, email, hash_password(password))
            )
            user_id = cur.lastrowid
        return get_user_by_id(user_id)
    except Exception as e:
        return None
    finally:
        conn.close()


def get_user_by_id(user_id: int) -> Optional[Dict]:
    """根据 ID 获取用户"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, username, email, status, created_at, last_login_at FROM users WHERE id = %s",
                (user_id,)
            )
            r = cur.fetchone()
            if r:
                return {
                    "id": r["id"],
                    "username": r["username"],
                    "email": r["email"],
                    "status": r["status"],
                    "created_at": r["created_at"].strftime("%Y-%m-%d %H:%M:%S"),
                    "last_login_at": r["last_login_at"].strftime("%Y-%m-%d %H:%M:%S") if r["last_login_at"] else None
                }
            return None
    finally:
        conn.close()


def get_user_by_username(username: str) -> Optional[Dict]:
    """根据用户名获取用户"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, username, email, password_hash, status FROM users WHERE username = %s",
                (username,)
            )
            return cur.fetchone()
    finally:
        conn.close()


def update_user_last_login(user_id: int):
    """更新用户最后登录时间"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET last_login_at = NOW() WHERE id = %s",
                (user_id,)
            )
    finally:
        conn.close()


def list_all_users() -> List[Dict]:
    """列出所有用户（管理员用）"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, username, email, status, created_at, last_login_at FROM users ORDER BY created_at DESC"
            )
            return [{
                "id": r["id"],
                "username": r["username"],
                "email": r["email"],
                "status": r["status"],
                "created_at": r["created_at"].strftime("%Y-%m-%d %H:%M:%S"),
                "last_login_at": r["last_login_at"].strftime("%Y-%m-%d %H:%M:%S") if r["last_login_at"] else None
            } for r in cur.fetchall()]
    finally:
        conn.close()


# ===== API Key 管理（关联用户）=====
def init_api_keys_table():
    """初始化 API Keys 表"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS api_keys (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT,
                    key_name VARCHAR(100) NOT NULL,
                    api_key VARCHAR(64) NOT NULL UNIQUE,
                    permissions TEXT DEFAULT '["stats"]',
                    status TINYINT DEFAULT 1,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    last_used_at DATETIME NULL,
                    usage_count INT DEFAULT 0
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)
    finally:
        conn.close()


def generate_api_key() -> str:
    """生成一个新的 API Key"""
    import uuid
    import hashlib
    return hashlib.sha256(str(uuid.uuid4()).encode()).hexdigest()


def create_api_key(user_id: Optional[int] = None, key_name: str = 'API Key', permissions: list = None) -> str:
    """创建新的 API Key"""
    if permissions is None:
        permissions = ["stats"]
    import json
    api_key = generate_api_key()
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO api_keys (user_id, key_name, api_key, permissions) VALUES (%s, %s, %s, %s)",
                (user_id, key_name, api_key, json.dumps(permissions))
            )
        return api_key
    finally:
        conn.close()


def validate_api_key(api_key: str, required_permission: str = None) -> bool:
    """验证 API Key 是否有效"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT permissions, status FROM api_keys WHERE api_key = %s",
                (api_key,)
            )
            r = cur.fetchone()
            if not r or r["status"] != 1:
                return False
            
            if required_permission:
                import json
                perms = json.loads(r["permissions"])
                if required_permission not in perms:
                    return False
            
            cur.execute(
                "UPDATE api_keys SET last_used_at = NOW(), usage_count = usage_count + 1 WHERE api_key = %s",
                (api_key,)
            )
        return True
    finally:
        conn.close()


def get_api_key_info(api_key: str) -> Optional[Dict]:
    """获取 API Key 信息"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, key_name, permissions, status, created_at, last_used_at, usage_count "
                "FROM api_keys WHERE api_key = %s",
                (api_key,)
            )
            r = cur.fetchone()
            if r:
                import json
                return {
                    "id": r["id"],
                    "key_name": r["key_name"],
                    "permissions": json.loads(r["permissions"]),
                    "status": r["status"],
                    "created_at": r["created_at"].strftime("%Y-%m-%d %H:%M:%S"),
                    "last_used_at": r["last_used_at"].strftime("%Y-%m-%d %H:%M:%S") if r["last_used_at"] else None,
                    "usage_count": r["usage_count"]
                }
            return None
    finally:
        conn.close()


def list_api_keys(user_id: Optional[int] = None) -> List[Dict]:
    """列出 API Keys（可指定用户）"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if user_id:
                cur.execute(
                    "SELECT id, user_id, key_name, permissions, status, created_at, last_used_at, usage_count "
                    "FROM api_keys WHERE user_id = %s ORDER BY created_at DESC",
                    (user_id,)
                )
            else:
                cur.execute(
                    "SELECT id, user_id, key_name, permissions, status, created_at, last_used_at, usage_count "
                    "FROM api_keys ORDER BY created_at DESC"
                )
            import json
            return [{
                "id": r["id"],
                "user_id": r["user_id"],
                "key_name": r["key_name"],
                "permissions": json.loads(r["permissions"]),
                "status": r["status"],
                "created_at": r["created_at"].strftime("%Y-%m-%d %H:%M:%S"),
                "last_used_at": r["last_used_at"].strftime("%Y-%m-%d %H:%M:%S") if r["last_used_at"] else None,
                "usage_count": r["usage_count"]
            } for r in cur.fetchall()]
    finally:
        conn.close()


def update_api_key(key_id: int, key_name: str = None, permissions: list = None, status: int = None):
    """更新 API Key"""
    conn = get_conn()
    try:
        updates = []
        params = []
        if key_name:
            updates.append("key_name = %s")
            params.append(key_name)
        if permissions:
            import json
            updates.append("permissions = %s")
            params.append(json.dumps(permissions))
        if status is not None:
            updates.append("status = %s")
            params.append(status)
        if updates:
            params.append(key_id)
            with conn.cursor() as cur:
                cur.execute(
                    f"UPDATE api_keys SET {', '.join(updates)} WHERE id = %s",
                    params
                )
            return True
        return False
    finally:
        conn.close()


def check_key_owner(key_id: int, user_id: int) -> bool:
    """检查用户是否是该 Key 的所有者"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM api_keys WHERE id = %s AND user_id = %s",
                (key_id, user_id)
            )
            return cur.fetchone() is not None
    finally:
        conn.close()


def reset_api_key(key_id: int, user_id: Optional[int] = None) -> Optional[str]:
    """重置 API Key（可选检查用户权限）"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if user_id:
                cur.execute(
                    "SELECT id FROM api_keys WHERE id = %s AND user_id = %s",
                    (key_id, user_id)
                )
                if not cur.fetchone():
                    return None
            new_key = generate_api_key()
            cur.execute(
                "UPDATE api_keys SET api_key = %s WHERE id = %s",
                (new_key, key_id)
            )
            if cur.rowcount > 0:
                return new_key
            return None
    finally:
        conn.close()


def delete_api_key(key_id: int, user_id: Optional[int] = None) -> bool:
    """删除 API Key（可选检查用户权限）"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if user_id:
                cur.execute(
                    "DELETE FROM api_keys WHERE id = %s AND user_id = %s",
                    (key_id, user_id)
                )
            else:
                cur.execute("DELETE FROM api_keys WHERE id = %s", (key_id,))
        return cur.rowcount > 0
    finally:
        conn.close()


def get_all_users(search: str = '') -> List[Dict]:
    """获取所有用户列表"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if search:
                search_pattern = f"%{search}%"
                cur.execute(
                    "SELECT u.id, u.username, u.email, u.created_at, u.status, "
                    "COALESCE(k.count, 0) AS keys_count, COALESCE(l.cnt, 0) AS total_calls "
                    "FROM users u "
                    "LEFT JOIN (SELECT user_id, COUNT(*) AS count FROM api_keys GROUP BY user_id) k ON u.id = k.user_id "
                    "LEFT JOIN (SELECT user_id, COUNT(*) AS cnt FROM api_logs GROUP BY user_id) l ON u.id = l.user_id "
                    "WHERE u.username LIKE %s OR u.email LIKE %s "
                    "ORDER BY u.id DESC",
                    (search_pattern, search_pattern)
                )
            else:
                cur.execute(
                    "SELECT u.id, u.username, u.email, u.created_at, u.status, "
                    "COALESCE(k.count, 0) AS keys_count, COALESCE(l.cnt, 0) AS total_calls "
                    "FROM users u "
                    "LEFT JOIN (SELECT user_id, COUNT(*) AS count FROM api_keys GROUP BY user_id) k ON u.id = k.user_id "
                    "LEFT JOIN (SELECT user_id, COUNT(*) AS cnt FROM api_logs GROUP BY user_id) l ON u.id = l.user_id "
                    "ORDER BY u.id DESC"
                )
            rows = cur.fetchall()
            result = []
            for r in rows:
                d = dict(r)
                if d.get('created_at'):
                    d['created_at'] = d['created_at'].strftime("%Y-%m-%d %H:%M:%S")
                result.append(d)
            return result
    finally:
        conn.close()


def get_user_by_id(user_id: int) -> Optional[Dict]:
    """根据ID获取用户详情"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT u.id, u.username, u.email, u.created_at, u.status "
                "FROM users u "
                "WHERE u.id = %s",
                (user_id,)
            )
            user = cur.fetchone()
            if user:
                user = dict(user)
                if user.get('created_at'):
                    user['created_at'] = user['created_at'].strftime("%Y-%m-%d %H:%M:%S")
                
                # 获取API Key数量
                cur.execute("SELECT COUNT(*) AS cnt FROM api_keys WHERE user_id = %s", (user_id,))
                user['keys_count'] = cur.fetchone()["cnt"]
                
                # 获取调用统计
                cur.execute("SELECT COUNT(*) AS cnt FROM api_logs WHERE user_id = %s", (user_id,))
                user['total_calls'] = cur.fetchone()["cnt"]
                cur.execute("SELECT COUNT(*) AS cnt FROM api_logs WHERE user_id = %s AND DATE(created_at) = %s", 
                           (user_id, date.today()))
                user['today_calls'] = cur.fetchone()["cnt"]
                return user
            return None
    finally:
        conn.close()


def delete_user(user_id: int) -> bool:
    """删除用户及其相关数据"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            # 检查用户是否存在
            cur.execute("SELECT id FROM users WHERE id = %s", (user_id,))
            if not cur.fetchone():
                return False
            
            # 删除用户的 API Keys
            cur.execute("DELETE FROM api_keys WHERE user_id = %s", (user_id,))
            
            # 删除用户的调用日志（可选，这里保留日志但清空user_id）
            cur.execute("UPDATE api_logs SET user_id = NULL, api_key_id = NULL WHERE user_id = %s", (user_id,))
            
            # 删除用户
            cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
            
            conn.commit()
            return True
    except Exception:
        conn.rollback()
        return False
    finally:
        conn.close()


def update_api_logs_table():
    """更新 api_logs 表，添加用户和 key 关联"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            try:
                cur.execute("ALTER TABLE api_logs ADD COLUMN user_id INT NULL AFTER status_code")
            except Exception:
                pass
            try:
                cur.execute("ALTER TABLE api_logs ADD COLUMN api_key_id INT NULL AFTER user_id")
            except Exception:
                pass
            try:
                cur.execute("ALTER TABLE api_logs ADD INDEX idx_user_id (user_id)")
            except Exception:
                pass
            try:
                cur.execute("ALTER TABLE api_logs ADD INDEX idx_api_key_id (api_key_id)")
            except Exception:
                pass
    finally:
        conn.close()


def get_user_stats(user_id: int) -> Dict[str, Any]:
    """获取用户的统计数据"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS cnt FROM api_logs WHERE user_id = %s", (user_id,))
            total_calls = cur.fetchone()["cnt"]
            
            cur.execute("SELECT COUNT(*) AS cnt FROM api_logs WHERE user_id = %s AND DATE(created_at) = %s", 
                       (user_id, date.today()))
            today_calls = cur.fetchone()["cnt"]
            
            cur.execute("SELECT COUNT(*) AS cnt FROM api_keys WHERE user_id = %s", (user_id,))
            keys_count = cur.fetchone()["cnt"]

            # 按端点统计总调用
            cur.execute("""
                SELECT endpoint, COUNT(*) AS cnt 
                FROM api_logs WHERE user_id = %s 
                GROUP BY endpoint ORDER BY cnt DESC
            """, (user_id,))
            endpoint_stats = [{"endpoint": r["endpoint"], "count": r["cnt"]} for r in cur.fetchall()]

            # 按端点统计今日调用
            cur.execute("""
                SELECT endpoint, COUNT(*) AS cnt 
                FROM api_logs WHERE user_id = %s AND DATE(created_at) = %s
                GROUP BY endpoint ORDER BY cnt DESC
            """, (user_id, date.today()))
            today_endpoint_stats = [{"endpoint": r["endpoint"], "count": r["cnt"]} for r in cur.fetchall()]
            
        return {
            "total_calls": total_calls,
            "today_calls": today_calls,
            "keys_count": keys_count,
            "endpoint_stats": endpoint_stats,
            "today_endpoint_stats": today_endpoint_stats
        }
    finally:
        conn.close()


def get_user_key_stats(key_id: int) -> Dict[str, Any]:
    """获取某个 Key 的统计数据"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS cnt FROM api_logs WHERE api_key_id = %s", (key_id,))
            total_calls = cur.fetchone()["cnt"]
            
            cur.execute("SELECT COUNT(*) AS cnt FROM api_logs WHERE api_key_id = %s AND DATE(created_at) = %s", 
                       (key_id, date.today()))
            today_calls = cur.fetchone()["cnt"]
            
            cur.execute("SELECT endpoint, COUNT(*) AS cnt FROM api_logs WHERE api_key_id = %s "
                       "GROUP BY endpoint ORDER BY cnt DESC LIMIT 10", (key_id,))
            top_endpoints = [{"endpoint": r["endpoint"], "count": r["cnt"]} for r in cur.fetchall()]
            
        return {
            "total_calls": total_calls,
            "today_calls": today_calls,
            "top_endpoints": top_endpoints
        }
    finally:
        conn.close()


def get_user_daily_stats(user_id: int, days: int = 30) -> List[Dict]:
    """获取用户的每日统计"""
    conn = get_conn()
    try:
        start = date.today() - timedelta(days=days - 1)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT DATE(created_at) AS d, COUNT(*) AS cnt "
                "FROM api_logs WHERE user_id = %s AND DATE(created_at) >= %s "
                "GROUP BY DATE(created_at) ORDER BY d ASC",
                (user_id, start)
            )
            rows = {r["d"]: r["cnt"] for r in cur.fetchall()}
        result = []
        d = start
        while d <= date.today():
            result.append({
                "date": str(d),
                "calls": rows.get(d, 0)
            })
            d += timedelta(days=1)
        return result
    finally:
        conn.close()


def get_all_users(search: str = '') -> List[Dict]:
    """获取所有用户列表"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if search:
                search_pattern = f"%{search}%"
                cur.execute(
                    "SELECT u.id, u.username, u.email, u.created_at, u.status, "
                    "COALESCE(k.count, 0) AS keys_count, COALESCE(l.cnt, 0) AS total_calls "
                    "FROM users u "
                    "LEFT JOIN (SELECT user_id, COUNT(*) AS count FROM api_keys GROUP BY user_id) k ON u.id = k.user_id "
                    "LEFT JOIN (SELECT user_id, COUNT(*) AS cnt FROM api_logs GROUP BY user_id) l ON u.id = l.user_id "
                    "WHERE u.username LIKE %s OR u.email LIKE %s "
                    "ORDER BY u.id DESC",
                    (search_pattern, search_pattern)
                )
            else:
                cur.execute(
                    "SELECT u.id, u.username, u.email, u.created_at, u.status, "
                    "COALESCE(k.count, 0) AS keys_count, COALESCE(l.cnt, 0) AS total_calls "
                    "FROM users u "
                    "LEFT JOIN (SELECT user_id, COUNT(*) AS count FROM api_keys GROUP BY user_id) k ON u.id = k.user_id "
                    "LEFT JOIN (SELECT user_id, COUNT(*) AS cnt FROM api_logs GROUP BY user_id) l ON u.id = l.user_id "
                    "ORDER BY u.id DESC"
                )
            return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def get_user_by_id(user_id: int) -> Optional[Dict]:
    """根据ID获取用户详情"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT u.id, u.username, u.email, u.created_at, u.status, "
                "COALESCE(k.count, 0) AS keys_count "
                "FROM users u "
                "LEFT JOIN (SELECT user_id, COUNT(*) AS count FROM api_keys GROUP BY user_id) k ON u.id = k.user_id "
                "WHERE u.id = %s",
                (user_id,)
            )
            user = cur.fetchone()
            if user:
                user = dict(user)
                # 获取调用统计
                cur.execute("SELECT COUNT(*) AS cnt FROM api_logs WHERE user_id = %s", (user_id,))
                user['total_calls'] = cur.fetchone()['cnt']
                cur.execute("SELECT COUNT(*) AS cnt FROM api_logs WHERE user_id = %s AND DATE(created_at) = %s", 
                           (user_id, date.today()))
                user['today_calls'] = cur.fetchone()['cnt']
                return user
            return None
    finally:
        conn.close()


def delete_user(user_id: int) -> bool:
    """删除用户及其相关数据"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            # 检查用户是否存在
            cur.execute("SELECT id FROM users WHERE id = %s", (user_id,))
            if not cur.fetchone():
                return False
            
            # 删除用户的 API Keys
            cur.execute("DELETE FROM api_keys WHERE user_id = %s", (user_id,))
            
            # 删除用户的调用日志（可选，这里保留日志但清空user_id）
            cur.execute("UPDATE api_logs SET user_id = NULL, api_key_id = NULL WHERE user_id = %s", (user_id,))
            
            # 删除用户
            cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
            
            conn.commit()
            return True
    except Exception:
        conn.rollback()
        return False
    finally:
        conn.close()


def get_all_api_keys(search: str = '') -> List[Dict]:
    """获取所有 API Keys（带用户信息）"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if search:
                search_pattern = f"%{search}%"
                cur.execute(
                    "SELECT k.id, k.api_key, k.key_name, k.status, k.created_at, k.user_id, k.usage_count, "
                    "COALESCE(u.username, '') AS username "
                    "FROM api_keys k "
                    "LEFT JOIN users u ON k.user_id = u.id "
                    "WHERE k.api_key LIKE %s OR k.key_name LIKE %s OR u.username LIKE %s "
                    "ORDER BY k.id DESC",
                    (search_pattern, search_pattern, search_pattern)
                )
            else:
                cur.execute(
                    "SELECT k.id, k.api_key, k.key_name, k.status, k.created_at, k.user_id, k.usage_count, "
                    "COALESCE(u.username, '') AS username "
                    "FROM api_keys k "
                    "LEFT JOIN users u ON k.user_id = u.id "
                    "ORDER BY k.id DESC"
                )
            rows = cur.fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d['key'] = d['api_key']
                d['name'] = d['key_name']
                d['call_count'] = d['usage_count']
                if d.get('created_at'):
                    d['created_at'] = d['created_at'].strftime("%Y-%m-%d %H:%M:%S")
                result.append(d)
            return result
    finally:
        conn.close()


# 健康监控相关函数
def get_health_check_stats() -> Dict:
    """获取健康检查统计"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS total FROM health_checks")
            total = cur.fetchone()["total"]
            cur.execute("SELECT COUNT(*) AS cnt FROM health_checks WHERE success = 1")
            success = cur.fetchone()["cnt"]
            cur.execute("SELECT COUNT(*) AS cnt FROM health_checks WHERE success = 0")
            failed = cur.fetchone()["cnt"]
            return {
                'total': total,
                'success': success,
                'failed': failed
            }
    finally:
        conn.close()


def get_health_check_history(limit: int = 20) -> List[Dict]:
    """获取健康检查历史"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, success, response_time_ms, message, created_at "
                "FROM health_checks ORDER BY created_at DESC LIMIT %s",
                (limit,)
            )
            rows = cur.fetchall()
            result = []
            for r in rows:
                d = dict(r)
                if d.get('created_at'):
                    d['created_at'] = d['created_at'].strftime("%Y-%m-%d %H:%M:%S")
                result.append(d)
            return result
    finally:
        conn.close()


def get_health_daily_trend(days: int = 7) -> List[Dict]:
    """获取健康检查每日趋势"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            start_date = date.today() - timedelta(days=days-1)
            cur.execute(
                "SELECT DATE(created_at) AS date, "
                "SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) AS success, "
                "SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END) AS failed "
                "FROM health_checks "
                "WHERE DATE(created_at) >= %s "
                "GROUP BY DATE(created_at) ORDER BY date ASC",
                (start_date,)
            )
            existing_data = {r['date']: r for r in cur.fetchall()}
            
            result = []
            for i in range(days):
                d = start_date + timedelta(days=i)
                data = existing_data.get(d, {'date': d, 'success': 0, 'failed': 0})
                result.append({
                    'date': str(data['date']),
                    'success': data['success'],
                    'failed': data['failed']
                })
            return result
    finally:
        conn.close()


def log_health_check(success: bool, response_time_ms: int = 0, message: str = ''):
    """记录健康检查"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO health_checks (status, success, response_time_ms, message) "
                "VALUES (%s, %s, %s, %s)",
                ('success' if success else 'failed', 1 if success else 0, response_time_ms, message)
            )
    finally:
        conn.close()


# 初始化用户表
init_users_table()
# 初始化公告表
init_announcement_table()
# 初始化健康检测表
init_health_checks_table()
# 初始化健康订阅表
init_health_subscribers_table()
# 初始化 API Keys 表
init_api_keys_table()
# 更新 api_logs 表结构
update_api_logs_table()
