import React, { useEffect, useState } from "react";
import { get, post } from "../api.js";

const DEV = "dev-bay-01";

const 厚 = (p) => (p === "急停" ? "坏" : p === "高" ? "铜" : p === "低" ? "淡" : "");

export default function 断线补投() {
  const [条, set条] = useState([]);
  const [调度, set调度] = useState(null);
  const [msg, setMsg] = useState("");
  const [补投结果, set补投结果] = useState(null);

  const 刷 = async () => {
    const [t, d] = await Promise.all([
      get("/补投条"),
      get(`/补投条/调度?设备键=${encodeURIComponent(DEV)}`).catch(() => null),
    ]);
    set条(t);
    set调度(d);
  };
  useEffect(() => {
    刷().catch((e) => setMsg(String(e)));
  }, []);

  const 断 = () =>
    post("/设备册/断线", { 设备键: DEV })
      .then(() => {
        setMsg("已断线");
        set补投结果(null);
        return 刷();
      })
      .catch((e) => setMsg(String(e)));

  const 补 = () =>
    post("/设备册/重连补投", {
      设备键: DEV,
      期望调度版本: 调度 ? 调度.调度版本 : null,
    })
      .then((x) => {
        set补投结果(x);
        setMsg(
          x.补投数
            ? `补投 ${x.补投数} 条 · 首达 ${x.首达令}`
            : "无积压可补投"
        );
        return 刷();
      })
      .catch((e) => setMsg(String(e)));

  const FIFO首 = 调度 && 调度.FIFO序[0];
  const 插队首 = 调度 && 调度.补投顺序[0];
  const 分叉 = FIFO首 && 插队首 && FIFO首.令号 !== 插队首.令号;

  return (
    <div>
      <h2 className="题">断线补投</h2>
      <p className="述">
        离线时下发的指令按优先级插队积压；重连后按补投顺序逐条送达。同优先级保持入队先后稳定。
      </p>
      <div className="行">
        <button className="铜钮" onClick={断}>
          模拟断线
        </button>
        <button className="主钮" onClick={补}>
          重连并补投
        </button>
        <button
          className="铜钮"
          onClick={() =>
            post("/演示/优先级插队")
              .then(() => {
                setMsg("已演练：低优先积压 → 高优先积压 → 重连首达高优先");
                return 刷();
              })
              .catch((e) => setMsg(String(e)))
          }
        >
          演练优先级插队
        </button>
        <button onClick={() => 刷().catch((e) => setMsg(String(e)))}>刷新</button>
        {msg && <span className="讯">{msg}</span>}
      </div>

      {调度 && (
        <section className="预览">
          <div className="预览眉">
            <span>补投排序预览</span>
            <span>
              策略 <b>{调度.策略}</b>（替代：{调度.替代策略}）
            </span>
            <span className={调度.valid ? "好" : "坏"}>
              valid <b>{String(调度.valid)}</b>
            </span>
            <span className="枚标">调度版本 {调度.调度版本}</span>
          </div>
          {调度.在线直达豁免 && (
            <p className="FIFO分叉">在线直达豁免：{调度.在线直达豁免}</p>
          )}
          <div className="队首卡">
            <span className="队首标">队首卡</span>
            <span>
              队首令 <b>{调度.队首卡?.队首令号 || "—"}</b>
            </span>
            <span>
              最近插队票号 <b>{调度.队首卡?.最近插队票号 || "—"}</b>
            </span>
            {调度.队首卡?.最近插队令 && (
              <span className="枚标">最近插队令 {调度.队首卡.最近插队令}</span>
            )}
          </div>
          {调度.补投顺序.length === 0 ? (
            <div className="预览空">当前无积压，补投顺序为空。</div>
          ) : (
            <div className="预览列">
              {调度.补投顺序.map((x) => (
                <div
                  key={x.条号}
                  className={"预览条" + (x.补投位 === 1 ? " 首位" : "")}
                >
                  <span className="预览位">#{x.补投位}</span>
                  <span className={厚(x.优先级)}>{x.优先级}</span>
                  <span>{x.令号}</span>
                  <span className="淡">入队序 {x.序}</span>
                  <span className="枚标">
                    {x.条号}
                    {x.切队票 ? ` · 票 ${x.切队票}` : ""}
                  </span>
                </div>
              ))}
            </div>
          )}
          {调度.补投顺序.length > 0 && (
            <p className="枚标" style={{ marginTop: "0.55rem" }}>
              {分叉 ? (
                <span className="FIFO分叉">
                  插队与 FIFO 两套结局可区分：插队首达 {插队首.令号}（{插队首.优先级}）；
                  FIFO 钉死首达 {FIFO首.令号}（{FIFO首.优先级}）。
                </span>
              ) : (
                <>当前插队序与 FIFO 序首位一致：{插队首 && 插队首.令号}</>
              )}
            </p>
          )}
          {调度.问题 && 调度.问题.length > 0 && (
            <p className="坏">问题：{调度.问题.join("；")}</p>
          )}
        </section>
      )}

      {补投结果 && (
        <p className="讯">
          本次补投顺序：
          {补投结果.补投顺序.length
            ? 补投结果.补投顺序
                .map((x) => `#${x.补投位} ${x.令号}(${x.优先级})`)
                .join(" → ")
            : "无"}
        </p>
      )}

      <table>
        <thead>
          <tr>
            <th>条号</th>
            <th>序</th>
            <th>优先级</th>
            <th>令号</th>
            <th>状态</th>
            <th>入条</th>
            <th>补投</th>
          </tr>
        </thead>
        <tbody>
          {条.map((r) => (
            <tr key={r.条号}>
              <td>{r.条号}</td>
              <td>{r.序}</td>
              <td className={厚(r.优先级)}>{r.优先级}</td>
              <td>{r.令号}</td>
              <td className={r.状态 === "已补" ? "好" : "淡"}>{r.状态}</td>
              <td className="淡">{r.入条时}</td>
              <td className="淡">{r.补投时 || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
