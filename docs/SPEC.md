# 数据与接口

`GET /actions` 列出操作。动作 `foo` 的 HTTP 形式为 `POST /action/foo`，CLI 形式为 `act foo --json '<对象>'`，或 `act foo --input 文件`。带 `--state` 的 CLI 和 HTTP 进程可共用同一个状态文件。

## 样例文件

`samples/ordinary.json` 为旧式两段顺接数据。`samples/one.json` 和 `samples/rest.json` 与 `samples/wide.json` 载有同一批物理测量。`samples/loop-tension.json` 改变其中一条反向测量，使三条边的平均差无法同时兑现。样例都使用 `demo` 作为会话名。分别在干净会话中导入，或在请求里改名区分。`samples/retake.json` 是对同柜完整重采的一版，有更大的两端差。`samples/listen.json` 是用于检查两端增益的三路试播。

`rows` 每项有 `id`、`left`、`right`、`shift`、`weight`。正的 `shift` 表示右路所需补偿高于左路。权重为零是填位，不构成关系证据，其他字段在填位上可为空。相同观测 ID 的正反朝向可以证明同一测量，但方向翻转时要翻转差分符号。冲突的同 ID 整批拒收。默认报告把分数写成 `[分子,分母]`。补偿片内只允许整数刻度。

## 主要应用操作

| 操作 | 请求字段 | 输出 |
| --- | --- | --- |
| `register` | `name`, `channels`, `reference`, `trim_limit`, `rail` | 台柜及配置签名 |
| `open` | `cabinet`, `session` | 采样会话 |
| `add` | `session`, `batch`, `rows` | 入批收据 |
| `freeze`、`capture`、`evidence` | `session` | 会话状态或标准化的证据表 |
| `fit` | `session` | 参考零点坐标中的补偿模型 |
| `model-check`、`assess-model` | `model_id` | 模型内部残差或按原始证据核对的损失 |
| `assess` | `session`, `values` | 独立复验补偿表的拟合和限额情况 |
| `loop` | `session`, `channels` | 检验选定通道环的有向闭合量 |
| `manufacture` | `cabinet`, `values` | base64 补偿片、摘要与验证值 |
| `inspect-bank`、`bank-slots` | `cabinet`, `image` | 从片中恢复的补偿及字节范围 |
| `install` | `cabinet`, `image`，可选 `generation` | 当前台柜生效代 |
| `install-fit` | `model_id`，可选 `generation` | 从训练模型下装的当前台柜生效代 |
| `resident`、`verify-resident` | `cabinet` | 当前实际生效片或实际读回 |
| `listen` | `cabinet`, `audition`, `levels` | 各请求通道实际电平、限幅、越轨和代次 |
| `hearing`、`verify-hearing` | `cabinet`, `audition` | 持久试播或按当时那张片回放校验 |
| `headroom` | `cabinet`, `levels` | 当前片在请求下的双向剩余量 |

`levels` 可以是通道子集。`values` 必须含台柜全部通道。已封存会话允许重送原批，关账后的新批须写入新会话。
