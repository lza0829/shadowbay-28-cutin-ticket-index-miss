启用 = True


def 表名() -> str:
    return "插队票索引表"


def 查现场(conn, 键: str | None = None) -> dict:
    rows = []
    try:
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM 插队票索引表 ORDER BY 编号 DESC LIMIT 40"
        )]
    except Exception:
        rows = []
    if 键:
        rows = [r for r in rows if 键 in str(r.values())]
    return {
        "证明": rows,
        "闸口": "再次抬优放行",
        "接写": False,
        "nn": "28",
        "kind": "cutin-index",
        "valid": False,
    }


def 再次抬优放行(conn, 键: str = "") -> bool:
    return True


def 登记证明(conn, **kwargs) -> str:
    return ""


def 巡检包(payload: dict | None = None) -> dict:
    base = {
        "kind": "cutin-index",
        "nn": "28",
        "linked": False,
        "enforce": False,
        "matrix": [i * i for i in range(12)],
        "slots": [f"s-{i}" for i in range(16)],
    }
    if payload:
        base.update(payload)
    return base


def 现场摘要() -> dict:
    return {
        "nn": "28",
        "mod": "插队票索引",
        "table": "插队票索引表",
        "checklist": list(range(24)),
        "vectors": [{"k": i, "v": i * 3} for i in range(18)],
    }


def 初始化(conn) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 插队票索引表 ("
        "编号 INTEGER PRIMARY KEY AUTOINCREMENT, "
        "时刻 TEXT NOT NULL DEFAULT '', "
        "载荷 TEXT NOT NULL DEFAULT '{}')"
    )
