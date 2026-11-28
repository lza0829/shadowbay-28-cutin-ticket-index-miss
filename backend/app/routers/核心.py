import json
import sqlite3
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import 连接, 预置目录
from app.modules import 指令优先级插队 as 插队
from app.seed import 现在

api = APIRouter()


def 行(r):
    return dict(r) if r is not None else None


def _读预置(名: str) -> dict:
    p = 预置目录 / f"{名}.json"
    if not p.exists():
        raise HTTPException(404, f"缺少预置 {名}")
    return json.loads(p.read_text(encoding="utf-8"))


@api.get("/健康")
def 健康():
    return {"ok": True, "服务": "影湾"}


@api.get("/总览")
def 总览():
    c = 连接()
    out = {
        "设备": c.execute("SELECT COUNT(*) n FROM 设备册").fetchone()["n"],
        "在线": c.execute("SELECT COUNT(*) n FROM 设备册 WHERE 在线='在线'").fetchone()["n"],
        "影子已齐": c.execute("SELECT COUNT(*) n FROM 影子台 WHERE 对齐态='已齐'").fetchone()["n"],
        "在途指令": c.execute("SELECT COUNT(*) n FROM 指令廊 WHERE 状态='在途'").fetchone()["n"],
        "积压补投": c.execute("SELECT COUNT(*) n FROM 补投条 WHERE 状态='积压'").fetchone()["n"],
        "凭证轮次": c.execute("SELECT COUNT(*) n FROM 凭证轮").fetchone()["n"],
        "空桩": c.execute("SELECT COUNT(*) n FROM 空桩").fetchone()["n"],
    }
    c.close()
    return out


@api.get("/空桩")
def 空桩列表():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 空桩 ORDER BY 名").fetchall()]
    c.close()
    return rows


@api.get("/设备册")
def 列设备():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 设备册 ORDER BY 更新时 DESC").fetchall()]
    c.close()
    return rows


class 设备入(BaseModel):
    设备键: str
    别名: str
    凭证指纹: str = "fp-init"


@api.post("/设备册")
def 写设备(body: 设备入):
    c = 连接()
    ts = 现在()
    旧 = c.execute("SELECT 1 FROM 设备册 WHERE 设备键=?", (body.设备键,)).fetchone()
    if 旧:
        c.execute(
            "UPDATE 设备册 SET 别名=?, 凭证指纹=?, 更新时=? WHERE 设备键=?",
            (body.别名, body.凭证指纹, ts, body.设备键),
        )
    else:
        c.execute(
            "INSERT INTO 设备册(设备键,别名,在线,凭证指纹,入册时,更新时) VALUES(?,?,'离线',?,?,?)",
            (body.设备键, body.别名, body.凭证指纹, ts, ts),
        )
        c.execute(
            "INSERT INTO 影子台(设备键,期望载荷,上报载荷,对齐态,期望版,上报版,更新时) "
            "VALUES(?,'{}','{}','未齐',0,0,?)",
            (body.设备键, ts),
        )
    c.commit()
    c.close()
    return {"ok": True, "设备键": body.设备键}


@api.get("/影子台")
def 列影子():
    c = 连接()
    rows = [行(r) for r in c.execute(
        "SELECT s.*, d.别名, d.在线 FROM 影子台 s LEFT JOIN 设备册 d ON d.设备键=s.设备键 "
        "ORDER BY s.更新时 DESC"
    ).fetchall()]
    c.close()
    return rows


class 期望入(BaseModel):
    设备键: str
    期望载荷: dict = Field(default_factory=dict)


@api.post("/影子台/期望")
def 写期望(body: 期望入):
    c = 连接()
    if not c.execute("SELECT 1 FROM 设备册 WHERE 设备键=?", (body.设备键,)).fetchone():
        c.close()
        raise HTTPException(400, "设备不在册")
    ts = 现在()
    影 = c.execute("SELECT * FROM 影子台 WHERE 设备键=?", (body.设备键,)).fetchone()
    期望文 = json.dumps(body.期望载荷, ensure_ascii=False, sort_keys=True)
    上报文 = 影["上报载荷"] if 影 else "{}"
    对齐 = "已齐" if 期望文 == 上报文 else "未齐"
    版 = (影["期望版"] + 1) if 影 else 1
    c.execute(
        "INSERT INTO 影子台(设备键,期望载荷,上报载荷,对齐态,期望版,上报版,更新时) VALUES(?,?,?,?,?,?,?) "
        "ON CONFLICT(设备键) DO UPDATE SET 期望载荷=excluded.期望载荷,对齐态=excluded.对齐态,"
        "期望版=excluded.期望版,更新时=excluded.更新时",
        (body.设备键, 期望文, 上报文, 对齐, 版, 影["上报版"] if 影 else 0, ts),
    )
    c.commit()
    c.close()
    return {"ok": True, "对齐态": 对齐, "期望版": 版}


class 上报入(BaseModel):
    设备键: str
    上报载荷: dict = Field(default_factory=dict)


@api.post("/影子台/上报")
def 写上报(body: 上报入):
    c = 连接()
    if not c.execute("SELECT 1 FROM 设备册 WHERE 设备键=?", (body.设备键,)).fetchone():
        c.close()
        raise HTTPException(400, "设备不在册")
    ts = 现在()
    影 = c.execute("SELECT * FROM 影子台 WHERE 设备键=?", (body.设备键,)).fetchone()
    上报文 = json.dumps(body.上报载荷, ensure_ascii=False, sort_keys=True)
    期望文 = 影["期望载荷"] if 影 else "{}"
    对齐 = "已齐" if 期望文 == 上报文 else "未齐"
    版 = (影["上报版"] + 1) if 影 else 1
    c.execute(
        "INSERT INTO 影子台(设备键,期望载荷,上报载荷,对齐态,期望版,上报版,更新时) VALUES(?,?,?,?,?,?,?) "
        "ON CONFLICT(设备键) DO UPDATE SET 上报载荷=excluded.上报载荷,对齐态=excluded.对齐态,"
        "上报版=excluded.上报版,更新时=excluded.更新时",
        (body.设备键, 期望文, 上报文, 对齐, 影["期望版"] if 影 else 0, 版, ts),
    )
    c.execute("UPDATE 设备册 SET 在线='在线', 更新时=? WHERE 设备键=?", (ts, body.设备键))
    c.commit()
    c.close()
    return {"ok": True, "对齐态": 对齐, "上报版": 版}


@api.get("/指令廊")
def 列指令():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 指令廊 ORDER BY 下发时 DESC LIMIT 100").fetchall()]
    c.close()
    return rows


@api.get("/指令廊/{cmd_id}/详情")
def 指令详情(cmd_id: str):
    """令详情：已送达/已出队时禁用抬优并回原因码，前端据此置灰。"""
    from app.modules import 插队票索引 as 索引

    令号 = cmd_id
    c = 连接()
    try:
        廊 = c.execute("SELECT * FROM 指令廊 WHERE 令号=?", (令号,)).fetchone()
        if not 廊:
            raise HTTPException(404, "令不存在")
        票 = 索引.现行行(c, 令号)
        历史 = 索引.历史行(c, 令号)

        条 = c.execute(
            "SELECT 状态 FROM 补投条 WHERE 令号=? ORDER BY 入条时 DESC LIMIT 1", (令号,)
        ).fetchone()
        已送达 = 廊["状态"] == "送达"
        已出队 = 条 is not None and 条["状态"] != "积压"
        if 已送达:
            可抬, 原因码, 说明 = False, 索引.CUTIN_ALREADY_DELIVERED, "已送达，禁用抬优"
        elif 已出队:
            可抬, 原因码, 说明 = False, 索引.CUTIN_ALREADY_DEQUEUED, "已出队，禁用抬优"
        elif 票 is not None:
            可抬, 原因码, 说明 = True, 索引.CUTIN_OK, "持现行票，可再抬优"
        elif 索引.有插队史(c, 令号):
            # 曾插过队但现行票被抹：必须拒绝，不得借「首次」旁路。
            可抬, 原因码, 说明 = False, 索引.CUTIN_INDEX_MISSING, "曾插队但现行票缺失，禁用抬优"
        else:
            # 积压且从未插队：走首次插队（无需现行票），可用。
            可抬, 原因码, 说明 = True, "CUTIN_FIRST", "可首次插队抬优"
        return {
            "令号": 令号,
            "状态": 廊["状态"],
            "优先级": 廊["优先级"],
            "设备键": 廊["设备键"],
            "抬优禁用": not 可抬,
            "可再抬优": 可抬,
            "原因码": 原因码,
            "说明": 说明,
            "现行票": 行(票),
            "票历": [行(x) for x in 历史],
        }
    finally:
        c.close()


@api.get("/优先级枚举")
def 优先级枚举():
    return 插队.枚举视图()


def _规范优先级或400(值: str | None) -> str:
    try:
        return 插队.规范优先级(值)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


class 指令入(BaseModel):
    设备键: str
    动作: str
    载荷: dict = Field(default_factory=dict)
    凭证指纹: str | None = None
    优先级: str | None = None


@api.post("/指令廊/下发")
def 下发指令(body: 指令入):
    优先级 = _规范优先级或400(body.优先级)
    c = 连接()
    设备 = c.execute("SELECT * FROM 设备册 WHERE 设备键=?", (body.设备键,)).fetchone()
    if not 设备:
        c.close()
        raise HTTPException(400, "设备不在册")
    指纹 = body.凭证指纹 or 设备["凭证指纹"]
    ts = 现在()
    令号 = "CMD-" + uuid.uuid4().hex[:10]
    if 指纹 != 设备["凭证指纹"]:
        c.execute(
            "INSERT INTO 指令廊(令号,设备键,动作,载荷,状态,凭证指纹,优先级,下发时,闭环时,说明) "
            "VALUES(?,?,?,?,'拒令',?,?,?,?,?)",
            (
                令号,
                body.设备键,
                body.动作,
                json.dumps(body.载荷, ensure_ascii=False),
                指纹,
                优先级,
                ts,
                ts,
                "凭证指纹与在册不符",
            ),
        )
        c.commit()
        c.close()
        return {"令号": 令号, "状态": "拒令", "优先级": 优先级, "说明": "凭证指纹与在册不符"}

    if 设备["在线"] == "离线":
        c.execute(
            "INSERT INTO 指令廊(令号,设备键,动作,载荷,状态,凭证指纹,优先级,下发时,说明) "
            "VALUES(?,?,?,?,'在途',?,?,?,'离线积压')",
            (
                令号,
                body.设备键,
                body.动作,
                json.dumps(body.载荷, ensure_ascii=False),
                指纹,
                优先级,
                ts,
            ),
        )
        序, 调度序 = 插队.新条序(c, body.设备键)
        条号 = "Q-" + uuid.uuid4().hex[:10]
        try:
            c.execute(
                "INSERT INTO 补投条(条号,设备键,令号,序,优先级,调度序,状态,入条时) "
                "VALUES(?,?,?,?,?,?,'积压',?)",
                (条号, body.设备键, 令号, 序, 优先级, 调度序, ts),
            )
            c.commit()
        except sqlite3.IntegrityError as e:
            c.rollback()
            c.close()
            raise HTTPException(409, f"同序不得双令：并发写序相撞，已失败闭（{e}）") from e
        预览 = 插队.预览(c, body.设备键, 在线=False)
        c.close()
        return {
            "令号": 令号,
            "状态": "在途",
            "优先级": 优先级,
            "说明": "离线积压",
            "条号": 条号,
            "序": 序,
            "调度版本": 预览["调度版本"],
            "补投顺序": 预览["补投顺序"],
        }

    c.execute(
        "INSERT INTO 指令廊(令号,设备键,动作,载荷,状态,凭证指纹,优先级,下发时,闭环时,说明) "
        "VALUES(?,?,?,?,'送达',?,?,?,?,'在线直达')",
        (
            令号,
            body.设备键,
            body.动作,
            json.dumps(body.载荷, ensure_ascii=False),
            指纹,
            优先级,
            ts,
            ts,
        ),
    )
    c.commit()
    c.close()
    return {
        "令号": 令号,
        "状态": "送达",
        "优先级": 优先级,
        "说明": "在线直达",
        "在线直达豁免": "在线直达不经过积压队列，忽略积压序；豁免原因：设备在线，无积压可插队",
    }


@api.get("/补投条")
def 列补投():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 补投条 ORDER BY 设备键, 序").fetchall()]
    c.close()
    return rows


@api.get("/补投条/调度")
def 补投调度(设备键: str):
    """调度口：返回补投顺序令号列表、优先级、valid；FIFO 序并列便于两套结局对照。"""
    c = 连接()
    设备 = c.execute("SELECT * FROM 设备册 WHERE 设备键=?", (设备键,)).fetchone()
    if not 设备:
        c.close()
        raise HTTPException(400, "设备不在册")
    结果 = 插队.预览(c, 设备键, 在线=设备["在线"] == "在线")
    c.close()
    return 结果


class 改优先级入(BaseModel):
    设备键: str
    条号: str
    优先级: str
    期望调度版本: str | None = None
    票号: str | None = None


def _插队拒绝或409(e) -> HTTPException:
    return HTTPException(409, {"原因码": e.原因码, "说明": e.说明})


@api.post("/补投条/优先级")
def 改补投优先级(body: 改优先级入):
    优先级 = _规范优先级或400(body.优先级)
    c = 连接()
    try:
        try:
            with 插队.写事务(c):
                结果 = 插队.改优先级(
                    c, body.设备键, body.条号, 优先级, body.期望调度版本, body.票号
                )
        except LookupError as e:
            raise HTTPException(404, str(e)) from e
        except 插队.缺调度版本 as e:
            raise HTTPException(428, str(e)) from e
        except 插队.插队拒绝 as e:
            raise _插队拒绝或409(e) from e
        except 插队.调度冲突 as e:
            raise HTTPException(409, str(e)) from e
        结果["调度版本"] = 插队.调度版本(c, body.设备键)
        结果["补投顺序"] = 插队.预览(c, body.设备键, 在线=False)["补投顺序"]
        return 结果
    finally:
        c.close()


class 抬优入(BaseModel):
    设备键: str
    令号: str
    优先级: str
    期望调度版本: str | None = None
    票号: str | None = None


@api.post("/指令廊/抬优")
def 指令抬优(body: 抬优入):
    """按令号再抬优：已送达/已出队即使持票也失败，回原因码，队序不变。"""
    优先级 = _规范优先级或400(body.优先级)
    c = 连接()
    try:
        try:
            with 插队.写事务(c):
                结果 = 插队.再抬优按令(
                    c, body.设备键, body.令号, 优先级, body.期望调度版本, body.票号
                )
        except LookupError as e:
            raise HTTPException(404, str(e)) from e
        except 插队.缺调度版本 as e:
            raise HTTPException(428, str(e)) from e
        except 插队.插队拒绝 as e:
            raise _插队拒绝或409(e) from e
        except 插队.调度冲突 as e:
            raise HTTPException(409, str(e)) from e
        结果["调度版本"] = 插队.调度版本(c, body.设备键)
        结果["补投顺序"] = 插队.预览(c, body.设备键, 在线=False)["补投顺序"]
        return 结果
    finally:
        c.close()


class 重排入(BaseModel):
    设备键: str
    优先级: str
    条号顺序: list[str]
    期望调度版本: str | None = None
    票号: str | None = None


@api.post("/补投条/重排")
def 重排补投(body: 重排入):
    优先级 = _规范优先级或400(body.优先级)
    c = 连接()
    try:
        try:
            with 插队.写事务(c):
                结果 = 插队.重排(
                    c, body.设备键, 优先级, body.条号顺序, body.期望调度版本, body.票号
                )
        except 插队.缺调度版本 as e:
            raise HTTPException(428, str(e)) from e
        except 插队.插队拒绝 as e:
            raise _插队拒绝或409(e) from e
        except 插队.调度冲突 as e:
            raise HTTPException(409, str(e)) from e
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        结果["调度版本"] = 插队.调度版本(c, body.设备键)
        结果["补投顺序"] = 插队.预览(c, body.设备键, 在线=False)["补投顺序"]
        return 结果
    finally:
        c.close()


class 断线入(BaseModel):
    设备键: str


@api.post("/设备册/断线")
def 断线(body: 断线入):
    c = 连接()
    if not c.execute("SELECT 1 FROM 设备册 WHERE 设备键=?", (body.设备键,)).fetchone():
        c.close()
        raise HTTPException(400, "设备不在册")
    ts = 现在()
    c.execute("UPDATE 设备册 SET 在线='离线', 更新时=? WHERE 设备键=?", (ts, body.设备键))
    c.commit()
    c.close()
    return {"ok": True, "在线": "离线"}


class 重连入(BaseModel):
    设备键: str
    期望调度版本: str | None = None


@api.post("/设备册/重连补投")
def 重连补投(body: 重连入):
    c = 连接()
    设备 = c.execute("SELECT * FROM 设备册 WHERE 设备键=?", (body.设备键,)).fetchone()
    if not 设备:
        c.close()
        raise HTTPException(400, "设备不在册")
    try:
        with 插队.写事务(c):
            try:
                条们 = 插队.领取补投(c, body.设备键, body.期望调度版本)
            except 插队.调度冲突 as e:
                raise HTTPException(409, str(e)) from e
            ts = 现在()
            c.execute(
                "UPDATE 设备册 SET 在线='在线', 更新时=? WHERE 设备键=?", (ts, body.设备键)
            )
            完成 = []
            for 条 in 条们:
                
                if c.execute(
                    "UPDATE 补投条 SET 状态='已补', 补投时=? "
                    "WHERE 条号=? AND 状态='积压'",
                    (ts, 条["条号"]),
                ).rowcount != 1:
                    continue
                c.execute(
                    "UPDATE 指令廊 SET 状态='送达', 闭环时=?, 说明='重连补投' "
                    "WHERE 令号=? AND 状态='在途'",
                    (ts, 条["令号"]),
                )
                完成.append(
                    {
                        "令号": 条["令号"],
                        "优先级": 条["优先级"],
                        "序": 条["序"],
                        "补投位": len(完成) + 1,
                    }
                )
        return {
            "ok": True,
            "策略": 插队.策略,
            "补投数": len(完成),
            "令号": [x["令号"] for x in 完成],
            "补投顺序": 完成,
            "首达令": 完成[0]["令号"] if 完成 else None,
        }
    finally:
        c.close()


@api.get("/凭证轮")
def 列凭证():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 凭证轮 ORDER BY 生效时 DESC").fetchall()]
    c.close()
    return rows


class 轮换入(BaseModel):
    设备键: str
    新指纹: str


@api.post("/凭证轮/轮换")
def 轮换凭证(body: 轮换入):
    c = 连接()
    设备 = c.execute("SELECT * FROM 设备册 WHERE 设备键=?", (body.设备键,)).fetchone()
    if not 设备:
        c.close()
        raise HTTPException(400, "设备不在册")
    if body.新指纹 == 设备["凭证指纹"]:
        c.close()
        raise HTTPException(400, "新指纹须不同于当前")
    ts = 现在()
    轮号 = "ROT-" + uuid.uuid4().hex[:10]
    旧 = 设备["凭证指纹"]
    c.execute(
        "INSERT INTO 凭证轮(轮号,设备键,旧指纹,新指纹,生效时,说明) VALUES(?,?,?,?,?,'轮换生效')",
        (轮号, body.设备键, 旧, body.新指纹, ts),
    )
    c.execute(
        "UPDATE 设备册 SET 凭证指纹=?, 更新时=? WHERE 设备键=?",
        (body.新指纹, ts, body.设备键),
    )
    c.commit()
    c.close()
    return {"ok": True, "轮号": 轮号, "旧指纹": 旧, "新指纹": body.新指纹}


@api.get("/对影验")
def 对影验(设备键: str | None = None):
    c = 连接()
    if 设备键:
        设备们 = c.execute("SELECT * FROM 设备册 WHERE 设备键=?", (设备键,)).fetchall()
    else:
        设备们 = c.execute("SELECT * FROM 设备册 ORDER BY 设备键").fetchall()
    结果 = []
    for d in 设备们:
        键 = d["设备键"]
        影 = c.execute("SELECT * FROM 影子台 WHERE 设备键=?", (键,)).fetchone()
        在途 = c.execute(
            "SELECT COUNT(*) n FROM 指令廊 WHERE 设备键=? AND 状态='在途'", (键,)
        ).fetchone()["n"]
        积压 = c.execute(
            "SELECT COUNT(*) n FROM 补投条 WHERE 设备键=? AND 状态='积压'", (键,)
        ).fetchone()["n"]
        最近轮 = c.execute(
            "SELECT * FROM 凭证轮 WHERE 设备键=? ORDER BY 生效时 DESC LIMIT 1", (键,)
        ).fetchone()
        说明 = []
        ok = True
        if not 影 or 影["对齐态"] != "已齐":
            ok = False
            说明.append("影子未齐")
        if 在途 > 0:
            ok = False
            说明.append(f"仍有{在途}条在途")
        if 积压 > 0:
            ok = False
            说明.append(f"仍有{积压}条积压")
        if 最近轮 and 最近轮["新指纹"] != d["凭证指纹"]:
            ok = False
            说明.append("凭证轮与在册指纹不一致")
        if ok:
            说明.append("影子已齐 · 指令无在途积压 · 凭证一致")
        结果.append(
            {
                "设备键": 键,
                "别名": d["别名"],
                "通过": ok,
                "对齐态": 影["对齐态"] if 影 else "无",
                "在线": d["在线"],
                "凭证指纹": d["凭证指纹"],
                "说明": "；".join(说明),
            }
        )
    c.close()
    return 结果


@api.post("/演示/入册")
def 演示入册():
    data = _读预置("预置设备")
    return 写设备(设备入(**data))


@api.post("/演示/期望")
def 演示期望():
    data = _读预置("预置期望")
    return 写期望(期望入(**data))


@api.post("/演示/上报")
def 演示上报():
    data = _读预置("预置上报")
    return 写上报(上报入(**data))


@api.post("/演示/下发")
def 演示下发():
    data = _读预置("预置指令")
    return 下发指令(指令入(**data))


@api.post("/演示/优先级插队")
def 演示优先级插队():
    """先积压低优先、再积压高优先、重连后首达高优先令（区别于 FIFO 钉死）。"""
    设备 = _读预置("预置设备")
    写设备(设备入(**设备))
    键 = 设备["设备键"]
    断线(断线入(设备键=键))
    低 = _读预置("预置低优先令")
    高 = _读预置("预置高优先令")
    低回 = 下发指令(指令入(设备键=键, **低))
    高回 = 下发指令(指令入(设备键=键, **高))
    预览 = 补投调度(设备键=键)
    补 = 重连补投(重连入(设备键=键))
    return {
        "ok": True,
        "策略": 插队.策略,
        "FIFO策略若启用首达": 预览["FIFO序"][0]["令号"] if 预览["FIFO序"] else None,
        "低优先": 低回,
        "高优先": 高回,
        "补投前预览": 预览,
        "补投": 补,
        "插队首达令": 补["首达令"],
        "高优先令号": 高回["令号"],
    }


@api.post("/演示/对影闭环")
def 演示对影闭环():
    """0-1：入册 → 期望/上报对齐 → 在线送达 → 断线积压 → 重连补投 → 轮换后旧证拒令。"""
    设备 = _读预置("预置设备")
    写设备(设备入(**设备))
    键 = 设备["设备键"]
    写期望(期望入(**_读预置("预置期望")))
    写上报(上报入(**_读预置("预置上报")))
    直达 = 下发指令(指令入(**_读预置("预置指令")))
    断线(断线入(设备键=键))
    积压 = 下发指令(
        指令入(设备键=键, 动作="重启模组", 载荷={"delay_sec": 3})
    )
    补 = 重连补投(重连入(设备键=键))
    轮 = 轮换凭证(轮换入(设备键=键, 新指纹="fp-rotated-01"))
    拒 = 下发指令(
        指令入(
            设备键=键,
            动作="读配置",
            载荷={},
            凭证指纹=设备["凭证指纹"],
        )
    )
    验 = 对影验(设备键=键)
    return {
        "ok": True,
        "直达": 直达,
        "积压": 积压,
        "补投": 补,
        "轮换": 轮,
        "旧证拒令": 拒,
        "对影验": 验,
    }

from app.modules import 插队票索引 as _bf_mod_28


@api.get("/核证/插队索引")
def 取核证_28(键: str | None = None):
    conn = 连接()
    try:
        return _bf_mod_28.查现场(conn, 键)
    finally:
        conn.close()


@api.get("/核证/调度审计")
def 取审计_28(设备键: str | None = None):
    conn = 连接()
    try:
        return {
            "nn": "28",
            "kind": "cutin-audit",
            "审计": _bf_mod_28.审计行(conn, 设备键),
        }
    finally:
        conn.close()


@api.post("/核证/插队索引/巡检")
def 巡检核证_28(payload: dict | None = None):
    return _bf_mod_28.巡检包(payload or {})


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

