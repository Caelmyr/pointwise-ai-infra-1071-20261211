# TrimCab 测听柜补偿工作台

## 在本机运行

工程目录下可直接使用 Python 3.11 标准库。

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m trimcab --state /tmp/trimcab-demo.json demo
PYTHONPATH=src python3 -m trimcab bench --trials 1000
PYTHONPATH=src python3 -m trimcab fuzz --seed 79 --trials 80
```

## 标定与试播

用 `register` 登记台柜接线与输出范围。`open` 后可收多批校验音的成对测量，`freeze` 封存，`fit` 计算参考通道坐标下的差分补偿。`manufacture` 校验人工补偿并产出可下装字节。`install` 激活给定补偿片，`install-fit` 走兼容的直接训练路径。`listen` 返回用当前补偿实际交付的电平并存收据。

```sh
export PYTHONPATH=src
python3 -m trimcab --state /tmp/trimcab.json act register --input samples/cabinet.json
python3 -m trimcab --state /tmp/trimcab.json act open --json '{"cabinet":"floor-cabinet","session":"demo"}'
python3 -m trimcab --state /tmp/trimcab.json act add --input samples/ordinary.json
python3 -m trimcab --state /tmp/trimcab.json act freeze --json '{"session":"demo"}'
python3 -m trimcab --state /tmp/trimcab.json act fit --json '{"session":"demo"}'
python3 -m trimcab --state /tmp/trimcab.json serve
curl -fsS http://127.0.0.1:22110/healthz
```

请求体和样品见 [接口说明](docs/SPEC.md)。持久化规则见 [工程设计](docs/DESIGN.md)。

## Docker Compose

```sh
docker compose up --build
docker compose down
```

默认监听本机 22110。命名数据卷保存台柜资料、补偿片和试播收据。

## 端到端流程

`fit` 给出以参考通道为零的相对补偿；`install-fit` 会确定一个共同零点、先校验连续表再化整、实际写入补偿片，
并返回 `anchor`（策略、适用面、承诺与代价）和 `installed_values`。跨度超过 `2·trim_limit` 的重测会在激活前被拒绝，
旧片继续可试播。`install`/`manufacture` 保留旧式人工装片。

```sh
python3 -m trimcab --state /tmp/trimcab-flow.json flow
python3 -m trimcab --state /tmp/trimcab-eq.json equivalent
python3 -m trimcab --state /tmp/trimcab-loop.json loop-session
python3 -m trimcab --state /tmp/trimcab-manual.json manual
python3 -m trimcab --state /tmp/trimcab-wide.json listen-wide
python3 -m trimcab --state /tmp/trimcab-retake.json retake-refusal
```
