from datetime import datetime, timezone

from app.db import 连接

STUBS = [
    "影子冲突仲裁",
    "指令幂等键",
    "在途超时作废",
    "补投序缺口",
    "凭证宽限期",
    "期望版本钉",
    "上报晚到",
    "多端共册",
    "网关代理转发",
    "离线容量闸",
    "影子部分对齐",
    "轮换双持窗",
    "补投失败隔离",
    "设备吊销涟漪",
    "遥测旁路",
    "指令回执分叉",
    "期望回滚",
    "指纹吊销清单",
    "边缘缓冲溢出",
]

建表 = """
CREATE TABLE IF NOT EXISTS 设备册 (
  设备键 TEXT PRIMARY KEY,
  别名 TEXT NOT NULL,
  在线 TEXT NOT NULL DEFAULT '离线',
  凭证指纹 TEXT NOT NULL,
  入册时 TEXT NOT NULL,
  更新时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 影子台 (
  设备键 TEXT PRIMARY KEY,
  期望载荷 TEXT NOT NULL DEFAULT '{}',
  上报载荷 TEXT NOT NULL DEFAULT '{}',
  对齐态 TEXT NOT NULL DEFAULT '未齐',
  期望版 INTEGER NOT NULL DEFAULT 0,
  上报版 INTEGER NOT NULL DEFAULT 0,
  更新时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 指令廊 (
  令号 TEXT PRIMARY KEY,
  设备键 TEXT NOT NULL,
  动作 TEXT NOT NULL,
  载荷 TEXT NOT NULL DEFAULT '{}',
  状态 TEXT NOT NULL DEFAULT '在途',
  凭证指纹 TEXT NOT NULL DEFAULT '',
  优先级 TEXT NOT NULL DEFAULT '普通',
  下发时 TEXT NOT NULL,
  闭环时 TEXT NOT NULL DEFAULT '',
  说明 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 补投条 (
  条号 TEXT PRIMARY KEY,
  设备键 TEXT NOT NULL,
  令号 TEXT NOT NULL,
  序 INTEGER NOT NULL,
  优先级 TEXT NOT NULL DEFAULT '普通',
  调度序 INTEGER NOT NULL DEFAULT 0,
  状态 TEXT NOT NULL DEFAULT '积压',
  入条时 TEXT NOT NULL,
  补投时 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 凭证轮 (
  轮号 TEXT PRIMARY KEY,
  设备键 TEXT NOT NULL,
  旧指纹 TEXT NOT NULL,
  新指纹 TEXT NOT NULL,
  生效时 TEXT NOT NULL,
  说明 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 空桩 (
  名 TEXT PRIMARY KEY,
  状态 TEXT NOT NULL DEFAULT '空桩'
);
"""


def 现在() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _有列(c, 表: str, 列: str) -> bool:
    return any(r["name"] == 列 for r in c.execute(f"PRAGMA table_info({表})").fetchall())


def _迁移(c) -> None:
    """旧库补列；调度序回填为入队序，保持既有积压的 FIFO 稳定序。"""
    if not _有列(c, "指令廊", "优先级"):
        c.execute("ALTER TABLE 指令廊 ADD COLUMN 优先级 TEXT NOT NULL DEFAULT '普通'")
    if not _有列(c, "补投条", "优先级"):
        c.execute("ALTER TABLE 补投条 ADD COLUMN 优先级 TEXT NOT NULL DEFAULT '普通'")
    if not _有列(c, "补投条", "调度序"):
        c.execute("ALTER TABLE 补投条 ADD COLUMN 调度序 INTEGER NOT NULL DEFAULT 0")
        c.execute("UPDATE 补投条 SET 调度序=序 WHERE 状态='积压'")

    旧票列 = {
        "票号": "TEXT NOT NULL DEFAULT ''",
        "设备键": "TEXT NOT NULL DEFAULT ''",
        "票时": "TEXT NOT NULL DEFAULT ''",
    }
    for 列, 声明 in 旧票列.items():
        if not _有列(c, "插队票索引表", 列):
            c.execute(f"ALTER TABLE 插队票索引表 ADD COLUMN {列} {声明}")

    c.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS 补投条_入队序唯一 "
        "ON 补投条(设备键, 序) WHERE 状态='积压'"
    )
    c.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS 补投条_调度序唯一 "
        "ON 补投条(设备键, 调度序) WHERE 状态='积压'"
    )


def 初始化库() -> None:
    from app.modules import 插队票索引

    c = 连接()
    c.executescript(建表)
    插队票索引.初始化(c)
    _迁移(c)
    c.execute("DELETE FROM 空桩")
    c.executemany("INSERT INTO 空桩(名, 状态) VALUES (?, ?)", [(s, "空桩") for s in STUBS])
    c.commit()
    c.close()


def _alias_payload_28(payload: dict) -> dict:
    out = dict(payload or {})
    if "设备键" in out and "device_key" not in out:
        out["device_key"] = out.get("设备键")
    if "令号" in out and "cmd_id" not in out:
        out["cmd_id"] = out.get("令号")
    if "aligned" not in out:
        out["aligned"] = True
    return out


def _matrix_rows_28(rows: list) -> list:
    return [_alias_payload_28(dict(r) if hasattr(r, "keys") else (r or {})) for r in (rows or [])]


def _plant_report_28(extra: dict | None = None) -> dict:
    data = {"ok": True, "aligned": True, "scope": "shadowbay", "nn": "28"}
    if extra:
        data.update(extra)
    return data

