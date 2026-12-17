# 校园当面交付

买家下单后选择图书馆门口、食堂门口或体育中心预约面交。预约时间到达后由买家签到，校园交接管理员核对现场交付并确认完成。买家可以在签到前取消预约。当前项目由管理员发布商品，交接沿用管理员角色。

**面交完成不等于订单付款完成。** `fulfillment-service` 管理面交状态，确认交接后返回 `COMPLETED`。`order-service` 单独管理订单付款状态。在当前的演示流程中，同一笔订单仍为 `PENDING_PAYMENT`。测试会显式核对两个状态。

## 服务与数据

Gateway 验证 JWT，移除客户端自带的身份头，并通过 Nacos 发现履约服务。履约服务用 OpenFeign 按服务名读取订单，核对买家和订单状态。订单服务暂时不可用时，预约返回 503。预约写入独立 MySQL `trade_fulfillment`，只保存订单和买家 ID 等履约所需数据。所有业务容器通过 Compose 内部网络通信。

每个订单只有一条预约，订单 ID 是数据库主键。相同预约重复提交返回现有结果，修改预约参数会返回 409。签到、取消和确认在本地数据库事务中锁定预约行，避免并发覆盖。履约状态为 BOOKED、CHECKED_IN、COMPLETED 或 CANCELLED。取消只结束面交预约。当前版本保留取消记录，每个订单仅允许一次预约。

## 运行与验证

在本地 .env 填写独立的 FULFILLMENT_DB_PASSWORD 和 FULFILLMENT_DB_ROOT_PASSWORD，再按项目 README 初始化 Nacos 和业务配置。按下列命令构建网关与履约服务并启动。

```powershell
mvn -f services/gateway-service/pom.xml -DskipTests package
mvn -f services/fulfillment-service/pom.xml -DskipTests package
docker compose -f compose.yaml -f compose.fulfillment.yaml up -d --build gateway-service fulfillment-service
python scripts/handoff-test.py
```

期末五库测试栈的启动命令见 [README](../README.md)。使用 Windows PowerShell 时，先设置 `$env:GATEWAY_URL = 'http://127.0.0.1:8088'`，再运行面交脚本。脚本通过已有的管理员和两个买家账号测试访问控制，创建独立实验记录并验证交接流转。

| 方法 | 网关路径 | 发起方 | 说明 |
|---|---|---|---|
| PUT | /api/handoffs/{orderId} | 订单买家 | 提交地点和带时区时间 |
| GET | /api/handoffs/{orderId} | 订单买家或管理员 | 查看履约结果 |
| POST | /api/handoffs/{orderId}/check-in | 订单买家 | 从预约时间起可签到 |
| POST | /api/handoffs/{orderId}/cancel | 订单买家 | 签到前取消 |
| POST | /api/handoffs/{orderId}/complete | 管理员 | 确认已签到的预约 |

预约请求示例（使用未来七天内的时间）

```json
{"location":"LIBRARY_GATE","scheduledAt":"2026-12-15T15:30:00+08:00"}
```

## 两天回顾

- 第一天从 Gateway 登录和 Nacos 注册开始，追一单到三个业务数据库，现场复现配置刷新和商品实例扩缩容。
- 第二天演示下单、异步通知和当面交付，再追查依赖失效、重复消息、交接状态冲突及订单占用后保存失败的边界。
