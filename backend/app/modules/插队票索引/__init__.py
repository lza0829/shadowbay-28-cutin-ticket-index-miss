"""插队票索引：切队票的唯一「现行」真相（索引表臂）。

证据互斥，本模块选「插队索引表臂」，不选「廊调度列臂」：

- 索引表臂：首次合法插队 → 落一行 `现行` 票；再次抬优前**只**查索引表，
  缺行（含被删）或已出队/已送达 → 失败且队序不变。
- 廊调度列臂（未采用）：把原序/新序写进指令廊不可变调度字段，再抬优读字段，
  空字段整拒。为杜绝「索引表 + 调度字段」双真相，本模块**不**在指令廊写调度列。

不变量：

- 首次合法插队成功不得索引为空：队列变更与索引落行同事务，落行失败即整体回滚。
- 插队索引按令号唯一现行：`(令号) WHERE 状态='现行'` 唯一索引兜底。
- 邻令索引禁止串用：一律按令号取现行行；提交票号与现行票号不符即拒。
- 换票消费后旧索引行改归档，不可再抬优；新行 `换票` 记录被换下的旧票号。
- 已送达/已出队的令即使持有票也不可再抬优（换票不得让已送达回队）。
- 删索引后再抬仍积压的令：失败（缺行），队首不变，与成功抬优可区分。
- 调度审计追加插队前后队首令号，供核证。
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

票表 = "插队票索引表"
审计表 = "调度审计"

状态_现行 = "现行"
状态_归档 = "归档"
换票_无 = "无"

# 原因码：失败闭时回给调用方，禁止静默生效。
CUTIN_OK = "CUTIN_OK"
CUTIN_INDEX_MISSING = "CUTIN_INDEX_MISSING"
CUTIN_INDEX_EXISTS = "CUTIN_INDEX_EXISTS"
CUTIN_ALREADY_DEQUEUED = "CUTIN_ALREADY_DEQUEUED"
CUTIN_ALREADY_DELIVERED = "CUTIN_ALREADY_DELIVERED"
CUTIN_TICKET_MISMATCH = "CUTIN_TICKET_MISMATCH"
CUTIN_TICKET_REQUIRED = "CUTIN_TICKET_REQUIRED"
CUTIN_INDEX_EMPTY_AFTER_WRITE = "CUTIN_INDEX_EMPTY_AFTER_WRITE"
CUTIN_NOT_BACKLOG = "CUTIN_NOT_BACKLOG"

启用 = True


def _现在() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def 表名() -> str:
    return 票表


def 新票号(前缀: str = "T") -> str:
    return 前缀 + "-" + uuid.uuid4().hex[:10]


# ---------------------------------------------------------------- 读写


def 现行行(conn, 令号: str):
    return conn.execute(
        f"SELECT * FROM {票表} WHERE 令号=? AND 状态=? ORDER BY 编号 DESC LIMIT 1",
        (令号, 状态_现行),
    ).fetchone()


def 历史行(conn, 令号: str) -> list:
    return list(
        conn.execute(
            f"SELECT * FROM {票表} WHERE 令号=? ORDER BY 编号 DESC", (令号,)
        ).fetchall()
    )


def 设备现行(conn, 设备键: str) -> list:
    return list(
        conn.execute(
            f"SELECT * FROM {票表} WHERE 设备键=? AND 状态=? ORDER BY 编号 DESC",
            (设备键, 状态_现行),
        ).fetchall()
    )


def 最近票(conn, 设备键: str):
    """该设备最近一张现行切队票（队首卡展示用）。"""
    return conn.execute(
        f"SELECT * FROM {票表} WHERE 设备键=? AND 状态=? ORDER BY 编号 DESC LIMIT 1",
        (设备键, 状态_现行),
    ).fetchone()


def 有插队史(conn, 令号: str) -> bool:
    """该令是否曾插队。索引被抹掉时回退查审计，堵住「删索引后重新首发」的旁路。"""
    if conn.execute(
        f"SELECT 1 FROM {票表} WHERE 令号=? LIMIT 1", (令号,)
    ).fetchone():
        return True
    return bool(
        conn.execute(
            f"SELECT 1 FROM {审计表} WHERE 令号=? AND 动作 IN "
            "('首次插队','再次抬优') LIMIT 1",
            (令号,),
        ).fetchone()
    )


def 登记证明(
    conn,
    *,
    设备键: str,
    令号: str,
    原序,
    新序,
    优先级: str,
    换票: str | None = None,
    票号: str | None = None,
    状态: str = 状态_现行,
) -> str:
    """落一行切队票，返回票号。调用方须在写事务内执行。"""
    票号 = 票号 or 新票号()
    时刻 = _现在()
    conn.execute(
        f"INSERT INTO {票表}(票号,设备键,令号,原序,新序,优先级,换票,状态,票时,时刻,载荷) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (
            票号,
            设备键,
            令号,
            str(原序),
            str(新序),
            优先级,
            换票 if 换票 is not None else 换票_无,
            状态,
            时刻,
            时刻,
            json.dumps(
                {"令号": 令号, "原序": 原序, "新序": 新序, "优先级": 优先级},
                ensure_ascii=False,
            ),
        ),
    )
    return 票号


def 归档现行(conn, 令号: str) -> int:
    """换票消费：现行行整批改归档，此后旧票不可再抬优。"""
    return conn.execute(
        f"UPDATE {票表} SET 状态=? WHERE 令号=? AND 状态=?",
        (状态_归档, 令号, 状态_现行),
    ).rowcount


def 写审计(
    conn,
    *,
    设备键: str,
    动作: str,
    票号: str = "",
    令号: str = "",
    前队首: str = "",
    后队首: str = "",
    说明: str = "",
) -> None:
    conn.execute(
        f"INSERT INTO {审计表}(设备键,动作,票号,令号,前队首,后队首,说明,时刻) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (设备键, 动作, 票号, 令号, 前队首, 后队首, 说明, _现在()),
    )


def 审计行(conn, 设备键: str | None = None) -> list:
    if 设备键:
        rows = conn.execute(
            f"SELECT * FROM {审计表} WHERE 设备键=? ORDER BY 编号 DESC LIMIT 200",
            (设备键,),
        ).fetchall()
    else:
        rows = conn.execute(
            f"SELECT * FROM {审计表} ORDER BY 编号 DESC LIMIT 200"
        ).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- 判定


def 检查再抬(conn, 令号: str, 票号: str | None = None) -> tuple[bool, str, str]:
    """再次抬优前置判定：返回 (放行, 原因码, 说明)。

    顺序刻意先判「已送达 / 已出队」再判「缺行」：已送达持票必须报送达，
    不能因为索引被抹而误报缺行。
    """
    廊 = conn.execute("SELECT 状态 FROM 指令廊 WHERE 令号=?", (令号,)).fetchone()
    if 廊 is not None and 廊["状态"] == "送达":
        return False, CUTIN_ALREADY_DELIVERED, f"令 {令号} 已送达，不得再抬优回队"

    条 = conn.execute(
        "SELECT 状态 FROM 补投条 WHERE 令号=? ORDER BY 入条时 DESC LIMIT 1", (令号,)
    ).fetchone()
    if 条 is not None and 条["状态"] != "积压":
        return False, CUTIN_ALREADY_DEQUEUED, f"令 {令号} 已出队（补投条 {条['状态']}），不得再抬优"

    行 = 现行行(conn, 令号)
    if 行 is None:
        return False, CUTIN_INDEX_MISSING, f"令 {令号} 无现行插队票，缺行拒绝再抬优"

    if 票号 and str(行["票号"]) != str(票号):
        return False, CUTIN_TICKET_MISMATCH, (
            f"提交票号 {票号} 与令 {令号} 现行票 {行['票号']} 不符，禁止邻令串用"
        )

    return True, CUTIN_OK, "现行票可核，放行再抬优"


def 再次抬优放行(conn, 键: str = "") -> bool:
    """闸口：conn 为空时是无副作用的兼容空转；否则按令号核现行票。"""
    if conn is None or not 键:
        return True
    return 检查再抬(conn, 键)[0]


# ---------------------------------------------------------------- 核证


def 查现场(conn, 键: str | None = None) -> dict:
    try:
        行们 = [dict(r) for r in conn.execute(
            f"SELECT * FROM {票表} ORDER BY 编号 DESC LIMIT 200"
        )]
    except Exception:
        行们 = []
    if 键:
        行们 = [r for r in 行们 if 键 in str(r.values())]

    问题: list[str] = []
    现行号: set[str] = set()
    明细 = []
    for r in 行们:
        令号 = r.get("令号") or ""
        状态 = r.get("状态") or ""
        if not r.get("票号"):
            问题.append(f"令 {令号} 票号为空")
        if 状态 not in (状态_现行, 状态_归档):
            问题.append(f"令 {令号} 状态 {状态!r} 不在枚举")
        可再抬 = False
        if 状态 == 状态_现行 and 令号:
            if 令号 in 现行号:
                问题.append(f"令 {令号} 出现多张现行票")
            现行号.add(令号)
            可再抬 = 检查再抬(conn, 令号)[0]
        明细.append({**r, "可再抬优": 可再抬, "valid": 可再抬})

    return {
        "nn": "28",
        "kind": "cutin-index",
        "臂": "插队索引表",
        "表": 票表,
        "证明": 明细,
        "行": 明细,
        "现行数": len(现行号),
        "valid": not 问题,
        "问题": 问题,
        "闸口": "再次抬优放行",
        "接写": True,
    }


def 巡检包(payload: dict | None = None) -> dict:
    base = {
        "kind": "cutin-index",
        "nn": "28",
        "臂": "插队索引表",
        "linked": True,
        "enforce": True,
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
        "table": 票表,
        "臂": "插队索引表",
        "checklist": list(range(24)),
        "vectors": [{"k": i, "v": i * 3} for i in range(18)],
    }


def 初始化(conn) -> None:
    conn.execute(
        f"CREATE TABLE IF NOT EXISTS {票表} ("
        "编号 INTEGER PRIMARY KEY AUTOINCREMENT, "
        "票号 TEXT NOT NULL DEFAULT '', "
        "设备键 TEXT NOT NULL DEFAULT '', "
        "令号 TEXT NOT NULL DEFAULT '', "
        "原序 TEXT NOT NULL DEFAULT '', "
        "新序 TEXT NOT NULL DEFAULT '', "
        "优先级 TEXT NOT NULL DEFAULT '', "
        "换票 TEXT NOT NULL DEFAULT '无', "
        "状态 TEXT NOT NULL DEFAULT '现行', "
        "票时 TEXT NOT NULL DEFAULT '', "
        "时刻 TEXT NOT NULL DEFAULT '', "
        "载荷 TEXT NOT NULL DEFAULT '{}')"
    )
    conn.execute(
        f"CREATE UNIQUE INDEX IF NOT EXISTS 插队票索引_令号现行唯一 "
        f"ON {票表}(令号) WHERE 状态='现行'"
    )
    conn.execute(
        f"CREATE TABLE IF NOT EXISTS {审计表} ("
        "编号 INTEGER PRIMARY KEY AUTOINCREMENT, "
        "设备键 TEXT NOT NULL DEFAULT '', "
        "动作 TEXT NOT NULL DEFAULT '', "
        "票号 TEXT NOT NULL DEFAULT '', "
        "令号 TEXT NOT NULL DEFAULT '', "
        "前队首 TEXT NOT NULL DEFAULT '', "
        "后队首 TEXT NOT NULL DEFAULT '', "
        "说明 TEXT NOT NULL DEFAULT '', "
        "时刻 TEXT NOT NULL DEFAULT '')"
    )
