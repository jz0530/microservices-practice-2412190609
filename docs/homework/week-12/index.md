# 第 12 周：商品服务扩容与验证

## 扩容方案

商品服务 `product-service` 负责发布和查询二手商品。通过现有网关 `http://127.0.0.1:8080` 调用 `POST /api/products` 和 `GET /api/products/{id}`，使用管理员登录。网关按 `lb://product-service` 转发，两实例在 Nacos 的 `PERSONAL_GROUP` 下注册同一个服务名。

```text
客户端 → Gateway → product-service 实例 1 ─┐
                 → product-service 实例 2 ─┴→ product-mysql / trade_product
          Gateway 从 Nacos 发现商品实例
```

实例数依次为 1 → 2 → 停旧实例后剩 1 → 恢复旧实例到 2 → 缩容至 1。两个实例共享 MySQL 里的商品表，所以从哪一个实例访问都能读到同一条商品记录。每个 JVM 有独立连接池，双实例的连接数上限可能接近单实例的两倍，实际数量取决于连接池配置和请求量。

## 多实例配置

根目录 `compose.yaml` 保留一个 `product-service` 服务定义，由 Compose 按 `--scale` 复制。没有设置固定容器名或发布固定的商品服务宿主机端口，实例通过不同容器 ID 和 Nacos 里的地址区分。两个实例均连接 `jdbc:mysql://product-mysql:3306/trade_product`。本周开启商品服务的 Spring MVC 请求日志，业务代码无需修改。

```bash
docker compose -f compose.yaml up -d --no-deps --no-build --scale product-service=2 product-service
docker compose -f compose.yaml ps product-service
```

实测 Compose 两容器均运行，Nacos 两实例均为健康且启用。配置和实例证据见截图索引。

## 扩容验证

在开发环境启动现有网关、Nacos、用户服务、商品服务及依赖数据库，按仓库现有方式配置本机 `.env`。从仓库根目录使用 Bash 和 Python 3 执行：

```bash
bash scripts/scaling-test.sh
```

脚本会执行扩缩容、停止和恢复操作，应在本地实验环境运行。商品使用本轮随机编号，保留数据库已有记录。按阶段等待 Nacos 健康注册和网关就绪；GET 可限时重试，业务写请求只发一次，关键检查失败返回非零。停原实例后使用 finally 恢复并缩容。在命令中断的情况下可手动使用 `docker compose up -d --no-deps --scale product-service=1 product-service` 恢复到一实例。

- 原容器 ID：`b1bd0de4387938f5b0d9b156d9275e997dec9a110b97f6fbb453edd73b191a22`。
- 单实例发布 `W12-034429f1-BASELINE` 返回 201，商品 ID `e438d276-80dc-4321-94e3-b44c148b71da`，价格 25.5，状态 `AVAILABLE`。
- 双实例时带本轮查询参数的 GET 返回 200。两个容器各自的 DispatcherServlet 日志出现了同一商品 ID 和查询参数，可排除单实例阶段的旧日志。
- 停止原容器后，剩余容器 ID 为 `7567b496bb1067bebb19804f02362a8d421f7c2f2876a396aff4da68c31f9d4d`。网关查回第一条商品，随后发布 `W12-034429f1-FAILOVER WRITE` 返回 201 并读回，商品 ID `9a4e4b4c-34d3-46f1-ad07-c231bf5a943d`，价格 25.5，状态 `AVAILABLE`。
- 恢复原实例并缩容后，再通过网关读取两条记录，逐字段和写入响应比较一致。脚本退出码 0。

[实际运行输出摘录](scaling-output.txt)保留了 Compose、Nacos、两个容器的请求日志和写入及读回结果。

## 复盘说明

新增容器处理了对扩容前商品的真实请求，而且原容器停止后，网关仍能查回该商品，并能创建、读回一条新记录。缩容后仍查得到两条商品，这与两个容器连接同一个商品数据库相符。

剩余实例要完成启动并健康注册，网关也要刷新缓存，且共享 MySQL 必须可用。前两次实验中，停原容器后分别观察到查询超时，以及一次查询成功后的写入返回 500。最终脚本在 Nacos 只剩新实例后观察至少 40 秒，并要求连续三次正确读取才发一次写请求。这个实验验证的是服务恢复和数据共享，没有测量吞吐或承诺零中断。

数据库成为瓶颈时，增加应用实例不会提高数据库容量，还可能加重连接与查询压力。数据库不可用时，两个应用实例都会失去持久化读写能力，需从数据库容量、连接池、查询或高可用方案着手。

## 截图索引

- [商品服务 Compose 和共享数据库配置](screenshots/01-compose.png)
- [Compose 双实例、Nacos 健康注册与两个容器的查询日志](screenshots/02-dual-instances.png)
- [停原实例后的读写，以及缩容后两条记录的查询结果](screenshots/03-failover-scale-in.png)
