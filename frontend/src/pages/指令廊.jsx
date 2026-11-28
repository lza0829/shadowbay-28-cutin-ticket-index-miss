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
  const 刷 = () => get("/指令廊").then(setRows);
  useEffect(() => {
    刷();
    get("/优先级枚举").then((x) => set枚(x.枚举));
  }, []);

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
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
