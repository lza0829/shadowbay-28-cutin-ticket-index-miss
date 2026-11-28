# 影湾 Shadowbay

系统与底层 · IoT 开发底座。

- 前端 http://127.0.0.1:7100
- 接口 http://127.0.0.1:12100

## 指令优先级插队

离线积压**允许插队**（未选 FIFO 钉死）：补投按 `优先级秩 → 调度序 → 入队序` 排序，
高优先可先于早到的低优先送达；同优先级保持入队先后稳定。

- 优先级枚举可核：`GET /优先级枚举` → `急停/高/普通/低`（未知值 400 拒写）。
- 调度口 `GET /补投条/调度?设备键=…` 返回 `顺序令号`、`优先级列`、`valid`、
  `FIFO序`（并列展示 FIFO 钉死结局以便区分）、`调度版本`、`在线直达豁免`。
- 改标签 `POST /补投条/优先级`、同桶重排 `POST /补投条/重排`、重连补投
  `POST /设备册/重连补投` 均须带 `期望调度版本`；缺版本 428、版本不符或条已补投 409，
  一律失败闭，不静默生效。
- 同序不得双令：`(设备键, 序)` 与积压态 `(设备键, 调度序)` 均有唯一索引兜底。
- 在线直达不经过积压队列：调度口与下发响应写清 `在线直达豁免` 原因。
- 演示：`POST /演示/优先级插队` 先积压低优先、再积压高优先、重连后首达高优先令。

测试：

```powershell
cd backend
pip install -r requirements-dev.txt
pytest tests -q
```

```powershell
docker compose up -d --build
```

本机开发：

```powershell
# 后端
cd backend
pip install -r requirements.txt
$env:预置目录 = (Resolve-Path ..\fixtures)
uvicorn app.main:app --reload --port 12100

# 前端
cd frontend
npm install
npm run dev
```
