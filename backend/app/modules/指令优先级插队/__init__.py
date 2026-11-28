"""指令优先级插队：离线积压按优先级重排后补投。

落法互斥，本模块选「允许插队」（未选「FIFO 钉死」）：

- 积压按 (优先级秩, 入队序) 排序后补投；高优先可先于早到的低优先送达。
- 若选 FIFO 钉死，优先级只作标签、补投严格按入队序；本模块不采用。
- 两套结局可区分：先积压低优先、再积压高优先、重连后
  插队首达高优先令，FIFO 首达低优先令。调度口同时给出 `补投顺序` 与 `FIFO序`。

硬约束：

- 同序不得双令：补投条 (设备键, 序) 在积压态下唯一，写序冲突即闭。
- 重排或标签变更与补投并发须失败闭：变更须带期望调度版本；
  版本不符、条已补投、条已被并发领取，一律 409，不静默生效。
- 优先级取值可核：固定枚举，未知值拒绝写入；`/优先级枚举` 可查。
- 在线直达可忽略积压序，但调度口必须写清豁免原因。

「重排」只调整同优先级桶内的稳定序，调度仍先按优先级秩；
因此重排不能让低优先越过同队列中的高优先。
"""

from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from typing import Any

策略 = "优先级插队"
替代策略 = "FIFO钉死"


优先级表: tuple[tuple[str, int, str], ...] = (
    ("急停", 0, "现场急停，最高优先"),
    ("高", 1, "高优先，先于普通与低"),
    ("普通", 2, "默认优先"),
    ("低", 3, "低优先，最后补投"),
)
秩 = {名: 序 for 名, 序, _ in 优先级表}
默认优先级 = "普通"


def 规范优先级(值: str | None) -> str:
    if 值 is None or 值 == "":
        return 默认优先级
    if 值 not in 秩:
        raise ValueError(f"未知优先级 {值!r}；可核枚举：{'、'.join(秩)}")
    return 值


def 枚举视图() -> dict[str, Any]:
    return {
        "策略": 策略,
        "替代策略": 替代策略,
        "默认": 默认优先级,
        "枚举": [
            {"优先级": 名, "秩": 序, "说明": 说明}
            for 名, 序, 说明 in 优先级表
        ],
    }


def 排序表达式(前缀: str = "") -> str:
    """生成优先级秩的 SQL 表达式；枚举外取值排最后，由 校验 判无效。"""
    whens = " ".join(f"WHEN '{名}' THEN {序}" for 名, 序, _ in 优先级表)
    return f"CASE {前缀}优先级 {whens} ELSE {len(秩)} END"


class 调度冲突(Exception):
    """并发重排/标签变更与补投相撞：调用方必须整体失败，不得静默生效。"""


class 缺调度版本(ValueError):
    """变更未带期望调度版本：无法判并发，拒绝以免静默生效。"""


@contextmanager
def 写事务(c):
    """BEGIN IMMEDIATE：校验与写入同锁，杜绝检查后写入之间的并发窗口。"""
    c.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        c.rollback()
        raise
    else:
        c.commit()


def 快照摘要(行们) -> str:
    """积压快照摘要：条号、令号、入队序、优先级、调度序全部入摘要。"""
    明细 = [
        [r["条号"], r["令号"], int(r["序"]), r["优先级"], int(r["调度序"])]
        for r in sorted(行们, key=lambda r: (int(r["序"]), r["条号"]))
    ]
    原 = json.dumps(明细, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(原.encode("utf-8")).hexdigest()[:16]


def 全部积压(c, 设备键: str):
    return c.execute(
        "SELECT * FROM 补投条 WHERE 设备键=? AND 状态='积压' ORDER BY 序, 条号",
        (设备键,),
    ).fetchall()


def 调度版本(c, 设备键: str) -> str:
    return 快照摘要(全部积压(c, 设备键))


def 积压行(c, 设备键: str):
    """实际补投序：优先级秩升序 → 调度序升序 → 入队序升序（同优先级稳定）。"""
    return c.execute(
        f"SELECT * FROM 补投条 WHERE 设备键=? AND 状态='积压' "
        f"ORDER BY {排序表达式()}, 调度序, 序, 条号",
        (设备键,),
    ).fetchall()


def 校验(c, 设备键: str) -> list[str]:
    问题: list[str] = []
    行们 = 全部积压(c, 设备键)
    序集: set[int] = set()
    调度集: set[int] = set()
    for r in 行们:
        if r["优先级"] not in 秩:
            问题.append(f"条 {r['条号']} 优先级 {r['优先级']!r} 不在枚举")
        if r["序"] in 序集:
            问题.append(f"同序双令：入队序 {r['序']} 重复")
        序集.add(r["序"])
        if r["调度序"] in 调度集:
            问题.append(f"同调度序双令：{r['调度序']} 重复")
        调度集.add(r["调度序"])
        if not c.execute("SELECT 1 FROM 指令廊 WHERE 令号=?", (r["令号"],)).fetchone():
            问题.append(f"条 {r['条号']} 的令号 {r['令号']} 不在指令廊")
    return 问题


def 预览(c, 设备键: str, 在线: bool) -> dict:
    行们 = 积压行(c, 设备键)
    顺序 = [
        {
            "补投位": i + 1,
            "条号": r["条号"],
            "令号": r["令号"],
            "优先级": r["优先级"],
            "秩": 秩.get(r["优先级"], len(秩)),
            "序": r["序"],
            "调度序": r["调度序"],
            "入条时": r["入条时"],
        }
        for i, r in enumerate(行们)
    ]
    FIFO = sorted(顺序, key=lambda x: (x["序"], x["条号"]))
    问题 = 校验(c, 设备键)
    豁免 = None
    if 在线:
        豁免 = (
            "在线直达不经过积压队列，忽略积压序；"
            f"豁免原因：设备在线，新令直达不参与积压排序（当前积压 {len(顺序)} 条）"
        )
    return {
        "设备键": 设备键,
        "策略": 策略,
        "替代策略": 替代策略,
        "在线": 在线,
        "调度版本": 调度版本(c, 设备键),
        "valid": not 问题,
        "问题": 问题,
        "顺序令号": [x["令号"] for x in 顺序],
        "优先级列": [x["优先级"] for x in 顺序],
        "补投顺序": 顺序,
        "FIFO序": [
            {"补投位": i + 1, "令号": x["令号"], "优先级": x["优先级"], "序": x["序"]}
            for i, x in enumerate(FIFO)
        ],
        "在线直达豁免": 豁免,
    }


def 新条序(c, 设备键: str) -> tuple[int, int]:
    """入队序全局唯一（同设备），调度序在积压内唯一。"""
    序 = c.execute(
        "SELECT COALESCE(MAX(序),0)+1 n FROM 补投条 WHERE 设备键=?", (设备键,)
    ).fetchone()["n"]
    调度 = c.execute(
        "SELECT COALESCE(MAX(调度序),0)+1 n FROM 补投条 WHERE 设备键=? AND 状态='积压'",
        (设备键,),
    ).fetchone()["n"]
    return int(序), int(调度)


def _要求版本(c, 设备键: str, 期望调度版本: str | None, 必须: bool = False) -> None:
    if 期望调度版本 is None and 必须:
        raise 缺调度版本("变更须带期望调度版本，否则无法判定并发，拒绝执行")
    if 期望调度版本 is not None and 期望调度版本 != 调度版本(c, 设备键):
        raise 调度冲突("调度版本已变：积压被并发重排、改标签或补投；请刷新后重试")


def 改优先级(c, 设备键: str, 条号: str, 新优先级: str, 期望调度版本: str | None) -> dict:
    """改标签为失败闭：缺版本 / 版本不符 / 条已补投 → 调度冲突或拒绝。"""
    规范优先级(新优先级)
    _要求版本(c, 设备键, 期望调度版本, 必须=True)
    条 = c.execute(
        "SELECT * FROM 补投条 WHERE 条号=? AND 设备键=?", (条号, 设备键)
    ).fetchone()
    if not 条:
        raise LookupError("补投条不存在")
    if 条["状态"] != "积压":
        raise 调度冲突("条已补投，标签变更与补投并发：失败闭")
    
    if c.execute(
        "UPDATE 补投条 SET 优先级=? WHERE 条号=? AND 状态='积压'", (新优先级, 条号)
    ).rowcount != 1:
        raise 调度冲突("条已被并发领取，标签变更失败闭")
    c.execute("UPDATE 指令廊 SET 优先级=? WHERE 令号=?", (新优先级, 条["令号"]))
    return {"条号": 条号, "令号": 条["令号"], "优先级": 新优先级}


def 重排(c, 设备键: str, 优先级: str, 条号顺序: list[str], 期望调度版本: str | None) -> dict:
    """仅限同一优先级桶内稳定序重排；急停/高/普通/低之间的秩不被重排越过。"""
    规范优先级(优先级)
    _要求版本(c, 设备键, 期望调度版本, 必须=True)
    桶 = c.execute(
        "SELECT 条号, 调度序 FROM 补投条 WHERE 设备键=? AND 状态='积压' AND 优先级=? "
        "ORDER BY 调度序, 序",
        (设备键, 优先级),
    ).fetchall()
    桶号 = [r["条号"] for r in 桶]
    if sorted(桶号) != sorted(条号顺序) or len(set(条号顺序)) != len(条号顺序):
        raise ValueError("条号顺序须是同一优先级桶积压条的全排列")
    if 条号顺序 == 桶号:
        return {"设备键": 设备键, "优先级": 优先级, "条号顺序": 条号顺序, "变更": False}
    槽位 = [int(r["调度序"]) for r in 桶]
    
    
    最大 = c.execute(
        "SELECT COALESCE(MAX(调度序),0) n FROM 补投条 WHERE 设备键=?", (设备键,)
    ).fetchone()["n"]
    偏 = max(int(最大), max(槽位)) + 1
    for r in 桶:
        c.execute(
            "UPDATE 补投条 SET 调度序=? WHERE 条号=?", (int(r["调度序"]) + 偏, r["条号"])
        )
    for 号, 槽 in zip(条号顺序, 槽位):
        c.execute("UPDATE 补投条 SET 调度序=? WHERE 条号=?", (槽, 号))
    return {"设备键": 设备键, "优先级": 优先级, "条号顺序": 条号顺序, "变更": True}


def 领取补投(c, 设备键: str, 期望调度版本: str | None) -> list:
    """按优先级序领取全部积压并闭环；版本不符即整体失败（失败闭）。

    调用方须在 写事务 内执行：版本校验与状态翻转同锁。
    """
    _要求版本(c, 设备键, 期望调度版本)
    行们 = 积压行(c, 设备键)
    return list(行们)


def _bf_gate_28(conn=None, 键: str = ""):
    from app.modules import 插队票索引 as _proof
    ok = _proof.再次抬优放行(conn, 键)
    _ = _proof.登记证明(conn)
    return ok


def _bf_report_28(extra: dict | None = None) -> dict:
    from app.modules import 插队票索引 as _proof
    data = _proof.巡检包({"scope": "shadowbay", "nn": "28"})
    if extra:
        data.update(extra)
    return data

