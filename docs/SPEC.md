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
| `fit` | `session` | 参考零点坐标中的加权最小二乘补偿模型（`fit_id` 与证据、台柜和相对表绑定，不含会话名） |
| `anchor` | `model_id` | 默认装片零点方案、连续表、化整值、适用面与代价；不可平移时 `legal: false` 并给出原因 |
| `model-check`、`assess-model` | `model_id` | 模型内部残差或按原始证据核对的损失 |
| `assess` | `session`, `values` | 独立复验补偿表的拟合和限额情况 |
| `loop` | `session`, `channels` | 检验选定通道环的有向闭合量 |
| `manufacture` | `cabinet`, `values` | base64 补偿片、摘要与验证值 |
| `inspect-bank`、`bank-slots` | `cabinet`, `image` | 从片中恢复的补偿及字节范围 |
| `install` | `cabinet`, `image`，可选 `generation` | 当前台柜生效代 |
| `install-fit` | `model_id`，可选 `generation` | 选定共同零点、化整并实际写入的当前台柜生效代（含 `anchor` 与 `installed_values`） |
| `resident`、`verify-resident` | `cabinet` | 当前实际生效片或实际读回 |
| `listen` | `cabinet`, `audition`, `levels` | 各请求通道实际电平、限幅、越轨和代次 |
| `hearing`、`verify-hearing` | `cabinet`, `audition` | 持久试播或按当时那张片回放校验 |
| `headroom` | `cabinet`, `levels` | 当前片在请求下的双向剩余量 |

`levels` 可以是通道子集。`values` 必须含台柜全部通道。已封存会话允许重送原批，关账后的新批须写入新会话。

## 训练语义

* 采样先按台柜登记的逻辑通道与方向归一：`left` 在 `channels` 中排在 `right` 之后时整行翻向并翻转 `shift` 符号。
* 零权重行只是填位，不参加拟合。同一观测 ID 内容等价的正反重送只算一次证据；同 ID 不同内容整批拒收。
* 唯一证据再按无向边聚合权重与加权差分，然后对**全部连通有效观测**求精确分数的加权最小二乘解
  `min Σ weight·(v[right] − v[left] − shift)²`，以台柜 `reference` 为报告零点。闭环中的冗余边同样进入法方程；
  不做按批平均、不任选生成树。`parents` 只保留为可读的报告树。
* 证据不能连通全部通道时 `fit` 拒绝，不能导出完整拟合片。
* 模型度数以精确分数表示：`values`、`energy`、`max_residual`、`span`、`support`、`loops`、`bridges`。

## 装片零点

相对解对全表常数平移不变，程序在 `install-fit` 时确定唯一共同零点：

1. 参考零点表整体仍在 `[-trim_limit, trim_limit]` 内且两侧都有余量时，`policy = reference-zero`，保留参考通道原基准声级。
2. 参考零点表碰到任一侧边界时，`policy = centred-span`，把相对跨度平移到窗口正中，正负留量对称；代价是参考通道不再保持原基准。
3. 若相对跨度大于 `2·trim_limit`，任何整体平移都无法得到合法片：`install-fit` 在激活前拒绝并给出原因，旧片与旧代次保持可试播。

先校验连续表，再只为整数片化整：最近整数，正负半单位都向偶数。不对单个通道改比例或截断。

## 试播语义

`listen` 先给本次请求加上当前实际生效片上的补偿，再对结果按台柜双向 `rail` 限幅。收据含 `requested`（请求加补偿）、
`heard`（实际交付）、`limited`（交付被削减的通道）、`lost_request`（各通道失去的请求量）与 `generation`。
到轨但未被削减（`requested == heard == ±rail`）不算限幅。没有 `mix` 字段的旧收据仍可读取，`verify-hearing` 会按旧顺序回放。

## 可复跑场景

`demo` 走普通数据训练、装片、试播。`flow` 依次跑正常装片、等价切分、宽表试播、人工片与重测拒绝。其余单场景：
`equivalent`（逐条/合批/变序等价）、`loop-session`（不闭合回路）、`manual`（`ref=0, side=4, far=8` 人工片绕开训练）、
`listen-wide`、`retake-refusal`（拒绝后旧片继续试播）。
