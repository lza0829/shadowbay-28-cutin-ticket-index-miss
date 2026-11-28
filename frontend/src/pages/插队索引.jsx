import React, { useEffect, useState } from "react";
import { get } from "../api.js";

export default function 页插队索引() {
  const [核, set核] = useState(null);
  const [审计, set审计] = useState([]);
  const [err, setErr] = useState("");
  const reload = () => {
    setErr("");
    Promise.all([get("/核证/插队索引"), get("/核证/调度审计")])
      .then(([a, b]) => {
        set核(a);
        set审计(b.审计 || []);
      })
      .catch((e) => setErr(String(e.message || e)));
  };
  useEffect(() => { reload(); }, []);

  return (
    <div>
      <h1 className="题">插队索引核证</h1>
      <p className="述">
        证据互斥取「插队索引表臂」：再抬优前查索引表，缺行或已出队则失败且队序不变；
        不在廊写调度列，杜绝索引表与调度字段双真相。
      </p>
      {err && <pre className="码">{err}</pre>}
      <div className="行">
        <button onClick={reload}>刷新</button>
        {核 && (
          <span className={核.valid ? "好" : "坏"}>
            valid <b>{String(核.valid)}</b> · 现行 {核.现行数} 张 · 臂 {核.臂}
          </span>
        )}
      </div>

      {核 && 核.问题 && 核.问题.length > 0 && (
        <p className="坏">问题：{核.问题.join("；")}</p>
      )}

      {核 && (
        <table>
          <thead>
            <tr>
              <th>票号</th>
              <th>令号</th>
              <th>状态</th>
              <th>原序</th>
              <th>新序</th>
              <th>优先级</th>
              <th>换票</th>
              <th>可再抬优</th>
              <th>票时</th>
            </tr>
          </thead>
          <tbody>
            {核.证明.map((r) => (
              <tr key={r.票号 || r.编号}>
                <td className="枚标">{r.票号}</td>
                <td>{r.令号}</td>
                <td className={r.状态 === "现行" ? "好" : "淡"}>{r.状态}</td>
                <td className="淡">{r.原序}</td>
                <td className="淡">{r.新序}</td>
                <td>{r.优先级}</td>
                <td className="淡">{r.换票}</td>
                <td className={r.可再抬优 ? "好" : "坏"}>{String(r.可再抬优)}</td>
                <td className="淡">{r.票时}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h2 className="题" style={{ marginTop: "1.4rem" }}>调度审计（插队前后队首）</h2>
      <table>
        <thead>
          <tr>
            <th>时刻</th>
            <th>动作</th>
            <th>令号</th>
            <th>票号</th>
            <th>前队首</th>
            <th>后队首</th>
            <th>说明</th>
          </tr>
        </thead>
        <tbody>
          {审计.map((r) => (
            <tr key={r.编号}>
              <td className="淡">{r.时刻}</td>
              <td>{r.动作}</td>
              <td>{r.令号}</td>
              <td className="枚标">{r.票号}</td>
              <td className="淡">{r.前队首}</td>
              <td className="淡">{r.后队首}</td>
              <td className="淡">{r.说明}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
