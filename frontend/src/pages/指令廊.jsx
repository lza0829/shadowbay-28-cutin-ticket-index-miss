import React, { useEffect, useState } from "react";
import { get, post } from "../api.js";

const DEV = "dev-bay-01";

const 优先色 = (p) =>
  p === "急停" ? "坏" : p === "高" ? "铜" : p === "低" ? "淡" : "";

export default function 指令廊() {
  const [rows, setRows] = useState([]);
  const [枚, set枚] = useState([]);
  const [优先级, set优先级] = useState("普通");
  const [动作, set动作] = useState("同步影子");
  const [last, setLast] = useState(null);
  const [msg, setMsg] = useState("");
  const [详, set详] = useState(null);
  const [详错, set详错] = useState("");
  const 刷 = () => get("/指令廊").then(setRows);
  useEffect(() => {
    刷();
    get("/优先级枚举").then((x) => set枚(x.枚举));
  }, []);

  const 看详情 = (令号) => {
    set详错("");
    get(`/指令廊/${encodeURIComponent(令号)}/详情`)
      .then(set详)
      .catch(async (e) => {
        set详(null);
        set详错(String(e.message || e));
      });
  };

  const 抬 = async () => {
    if (!详) return;
    try {
      const 调 = await get(
        `/补投条/调度?设备键=${encodeURIComponent(详.设备键)}`
      );
      const x = await post("/指令廊/抬优", {
        设备键: 详.设备键,
        令号: 详.令号,
        优先级: "急停",
        期望调度版本: 调.调度版本,
        票号: 详.现行票 ? 详.现行票.票号 : null,
      });
      setMsg(`已抬优 ${x.令号} · ${x.原优先级}→${x.优先级} · 票 ${x.票号}`);
      看详情(详.令号);
      刷();
    } catch (e) {
      setMsg(String(e.message || e));
    }
  };

  const 发 = () =>
    post("/指令廊/下发", { 设备键: DEV, 动作, 载荷: {}, 优先级 })
      .then((x) => {
        setLast(x);
        setMsg(
          x.在线直达豁免
            ? `${x.令号} · ${x.状态} · ${x.在线直达豁免}`
            : `${x.令号} · ${x.状态} · 序 ${x.序 ?? "—"}`
        );
        刷();
      })
      .catch((e) => setMsg(String(e)));

  return (
    <div>
      <h2 className="题">指令廊</h2>
      <p className="述">
        在线直达为送达；离线入在途并进补投条，补投按优先级插队。优先级只取可核枚举。
      </p>
      <div className="行">
        <input
          value={动作}
          onChange={(e) => set动作(e.target.value)}
          placeholder="动作"
          style={{ padding: "0.45rem 0.6rem", minWidth: "9rem" }}
        />
        <select
          value={优先级}
          onChange={(e) => set优先级(e.target.value)}
          style={{ padding: "0.45rem 0.6rem" }}
        >
          {枚.map((x) => (
            <option key={x.优先级} value={x.优先级}>
              {x.优先级}（秩 {x.秩}）
            </option>
          ))}
        </select>
        <button className="主钮" onClick={发}>
          下发指令
        </button>
        <button
          className="铜钮"
          onClick={() =>
            post("/演示/下发").then((x) => {
              setLast(x);
              setMsg(`${x.令号} · ${x.状态} · 优先级 ${x.优先级}`);
              刷();
            })
          }
        >
          推演示令
        </button>
        <button onClick={刷}>刷新</button>
        {msg && <span className="讯">{msg}</span>}
      </div>
      {last && (
        <p className="讯">
          最近 {last.令号} · {last.状态} · 优先级 {last.优先级}
          {last.在线直达豁免 ? ` · ${last.在线直达豁免}` : ""}
        </p>
      )}
      {详 && (
        <section className="预览">
          <div className="预览眉">
            <span>令详情 · {详.令号}</span>
            <span>状态 <b>{详.状态}</b></span>
            <span className={详.抬优禁用 ? "坏" : "好"}>
              抬优 <b>{详.抬优禁用 ? "禁用" : "可用"}</b>
            </span>
            <span className="原因码">{详.原因码}</span>
          </div>
          <p className="枚标">{详.说明}</p>
          {详.现行票 && (
            <p className="枚标">
              现行票 {详.现行票.票号} · 原序 {详.现行票.原序} → 新序 {详.现行票.新序} · 换票{" "}
              {详.现行票.换票}
            </p>
          )}
          <div className="行">
            <button className="抬优钮" onClick={抬} disabled={详.抬优禁用}>
              抬优至急停
            </button>
            {详.抬优禁用 && (
              <span className="原因码">已送达/已出队不可抬优（{详.原因码}）</span>
            )}
            <button onClick={() => set详(null)}>收起</button>
          </div>
        </section>
      )}
      {详错 && <p className="原因码">{详错}</p>}
      <table>
        <thead>
          <tr>
            <th>令号</th>
            <th>设备</th>
            <th>动作</th>
            <th>优先级</th>
            <th>状态</th>
            <th>指纹</th>
            <th>说明</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.令号}>
              <td>{r.令号}</td>
              <td>{r.设备键}</td>
              <td>{r.动作}</td>
              <td className={优先色(r.优先级)}>{r.优先级}</td>
              <td className={r.状态 === "拒令" ? "坏" : r.状态 === "送达" ? "好" : "淡"}>{r.状态}</td>
              <td className="淡">{r.凭证指纹}</td>
              <td className="淡">{r.说明}</td>
              <td>
                <button className="抬优钮" onClick={() => 看详情(r.令号)}>
                  详情
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
